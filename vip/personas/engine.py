"""Own a single consultation. Callers own the lifecycle of each session."""

from asyncio import Lock
from datetime import datetime, timezone
from hashlib import sha256
from time import perf_counter
from typing import AsyncIterator
from uuid import uuid4

from pydantic import Field

from .doctor import Doctor, DoctorDecision
from .patient import Patient, PatientState, normalized
from .schemas import (
    Action, Frozen, Identifier, InterviewMessage, Latency, SpeechChunk, TurnCompleted,
    TurnInput, TurnResponse, Versioned,
)


class SessionError(ValueError):
    """Invalid consultation sequence or session identifier."""


class SessionMetadata(Frozen):
    session_id: Identifier
    case_id: Identifier
    patient_id: Identifier
    doctor_id: Identifier | None
    config_sha256: str
    patient_model: str | None
    doctor_model: str | None
    seed: int | None
    rag: bool
    graph: bool
    max_turns: int
    initialization_ms: float = Field(ge=0)
    patient_backend: str = "v0"


class TurnRecord(Frozen):
    request: TurnInput
    response: TurnResponse
    action: Action | None = None
    question_id: str | None = None
    knowledge_ids: tuple[str, ...] = ()
    newly_disclosed: tuple[Identifier, ...] = ()
    chunks: tuple[str, ...]


class Trajectory(Versioned):
    metadata: SessionMetadata
    turns: tuple[TurnRecord, ...]


CLOSINGS = {"goodbye", "bye", "that s all", "that is all", "we re done", "we are done"}


class Consultation:
    def __init__(self, patient: Patient, doctor: Doctor | None = None, *, max_turns: int | None = None,
                 session_id: str | None = None, initialization_ms: float = 0):
        start = perf_counter()
        limit = doctor.persona.max_turns if doctor else 20
        if max_turns is not None and not 1 <= max_turns <= 30:
            raise ValueError("max_turns must be between 1 and 30")
        if claim := getattr(patient, "claim_session", None):
            claim()
        self.patient = patient
        self.doctor = doctor
        self.public_case = patient.case.public()
        self._state = PatientState()
        self._lock = Lock()
        self._turns: dict[str, TurnRecord] = {}
        configs = [patient.case.model_dump_json(), patient.persona.model_dump_json()]
        if doctor:
            configs.append(doctor.persona.model_dump_json())
        self.metadata = SessionMetadata(
            session_id=session_id or uuid4().hex,
            case_id=patient.case.id,
            patient_id=patient.persona.id,
            doctor_id=doctor.persona.id if doctor else None,
            config_sha256=sha256("\n".join(configs).encode()).hexdigest(),
            patient_model=getattr(patient, "runtime_model", None) or (patient.provider.model if patient.provider else None),
            doctor_model=(doctor.persona.model or doctor.provider.model) if doctor and doctor.provider else None,
            seed=patient.seed,
            rag=bool(doctor and doctor.rag),
            graph=bool(doctor and doctor.graph),
            max_turns=min(limit, max_turns) if max_turns is not None else limit,
            initialization_ms=initialization_ms + (perf_counter() - start) * 1000,
            patient_backend=getattr(patient, "backend", "v0"),
        )

    @property
    def ended(self) -> bool:
        return bool(self._turns and self._turns[next(reversed(self._turns))].response.end_conversation)

    def trajectory(self) -> Trajectory:
        return Trajectory(metadata=self.metadata, turns=tuple(self._turns.values()))

    async def _commit(self, turn: TurnInput, decision: DoctorDecision | None,
                      start: float) -> TurnRecord:
        if turn.session_id != self.metadata.session_id:
            raise SessionError("Turn belongs to a different session.")
        previous = self._turns.get(turn.turn_id)
        if previous:
            if previous.request != turn:
                raise SessionError("Turn ID already exists with different input.")
            return previous
        if self.ended:
            raise SessionError("The consultation has ended.")
        number = len(self._turns) + 1
        closing = decision.action == "close" if decision else normalized(turn.doctor_utterance) in CLOSINGS
        result = await self.patient.reply(turn.doctor_utterance, self._state, number, closing=closing)
        elapsed = (perf_counter() - start) * 1000
        response = TurnResponse(
            session_id=turn.session_id, turn_id=turn.turn_id, patient_utterance=" ".join(result.chunks),
            delivery=result.delivery, end_conversation=closing or number >= self.metadata.max_turns,
            latency=Latency(
                classification_ms=result.classification_ms,
                retrieval_ms=decision.retrieval_ms if decision else 0,
                generation_ms=result.generation_ms,
                first_token_ms=result.first_token_ms,
                first_speakable_ms=elapsed,
                total_ms=elapsed,
                doctor_generation_ms=decision.generation_ms if decision else None,
                doctor_first_token_ms=decision.first_token_ms if decision else None,
                patient_initialization_ms=result.initialization_ms,
                patient_validation_ms=result.validation_ms,
                patient_model_calls=result.model_calls,
                patient_fallback=result.fallback,
            ),
        )
        record = TurnRecord(
            request=turn, response=response, chunks=result.chunks,
            action=decision.action if decision else None,
            question_id=decision.question_id if decision else None,
            knowledge_ids=decision.knowledge_ids if decision else (),
            newly_disclosed=tuple(sorted(result.state.disclosed - self._state.disclosed)),
        )
        self._state = result.state
        self._turns[turn.turn_id] = record
        return record

    async def respond(self, turn: TurnInput) -> TurnResponse:
        """Accept a finalized clinician utterance and return one complete patient turn."""
        start = perf_counter()
        async with self._lock:
            return (await self._commit(turn, None, start)).response

    async def stream(self, turn: TurnInput) -> AsyncIterator[SpeechChunk | TurnCompleted]:
        """Yield speakable approved clauses, then the complete response."""
        start = perf_counter()
        async with self._lock:
            record = await self._commit(turn, None, start)
        for chunk in record.chunks:
            yield SpeechChunk(session_id=turn.session_id, turn_id=turn.turn_id, text=chunk,
                              delivery=record.response.delivery)
        yield TurnCompleted(response=record.response)

    async def autonomous_turn(self) -> TurnRecord:
        """Advance the text-only exchange by one AI-doctor question and patient answer."""
        start = perf_counter()
        async with self._lock:
            if self.doctor is None or self.ended:
                raise SessionError("An active session with a doctor persona is required.")
            history = tuple(
                message
                for turn in self._turns.values()
                for message in (
                    InterviewMessage(role="doctor", text=turn.request.doctor_utterance),
                    InterviewMessage(role="patient", text=turn.response.patient_utterance),
                )
            )
            asked = tuple(turn.question_id for turn in self._turns.values() if turn.question_id)
            decision = await self.doctor.decide(self.public_case, history, asked=asked)
            turn = TurnInput(
                session_id=self.metadata.session_id, turn_id=uuid4().hex,
                timestamp=datetime.now(timezone.utc), doctor_utterance=decision.text,
            )
            return await self._commit(turn, decision, start)
