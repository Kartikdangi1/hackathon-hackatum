"""Immutable authoring data and versioned text integration messages."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, model_validator

Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]+$", max_length=100)]
Text = Annotated[str, Field(min_length=1, max_length=4000)]
AuthoredSpeech = Annotated[str, Field(min_length=1, max_length=700)]
Unit = Annotated[float, Field(ge=0, le=1)]
Presentation = Literal["respiratory", "neurology", "psychosocial"]
Action = Literal["ask", "close"]
Tier = Literal["foundational", "intermediate", "advanced"]


class Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Versioned(Frozen):
    version: Literal[1] = 1


class Hexaco(Frozen):
    honesty_humility: Unit
    emotionality: Unit
    extraversion: Unit
    agreeableness: Unit
    conscientiousness: Unit
    openness: Unit


class PatientPersona(Frozen):
    id: Identifier
    label: Text
    hexaco: Hexaco
    style: Literal[
        "open", "anxious", "talkative", "reserved", "forgetful", "frustrated",
        "misinformed", "embarrassed", "informed", "minimizing",
    ]
    max_facts: int = Field(ge=1, le=3)
    voice_style: Text
    speech_rate: float = Field(ge=0.6, le=1.4)
    pause_ms: int = Field(ge=0, le=1500)
    expression: Text
    gaze: Text


class Background(Frozen):
    training: Text
    specialty: Text
    experience: Text


class KnowledgeAccess(Frozen):
    tier: Tier
    collections: tuple[Literal["general", "respiratory", "neurology", "psychosocial"], ...]
    concepts: tuple[Text, ...]


class Reasoning(Frozen):
    strategy: Literal[
        "novice", "checklist", "anchoring", "overconfident", "rushed",
        "empathetic", "dismissive", "leading", "balanced", "expert",
    ]
    systematic: bool
    anchoring: bool
    confirmation_bias: bool
    early_close: bool
    differential_breadth: int = Field(ge=1, le=5)
    uncertainty: Text
    follow_up: bool


class Communication(Frozen):
    question_style: Literal["open", "mixed", "closed"]
    active_listening: bool
    empathy: bool
    clarity: Text
    jargon: bool
    interrupts: bool
    patience: Text
    leading: bool
    verbosity: Text


class Nonverbal(Frozen):
    nodding: str = ""
    pauses: str = ""
    gaze: str = ""
    gestures: str = ""
    facial_movement: str = ""


class DoctorPersona(Frozen):
    id: Identifier
    label: Text
    background: Background
    knowledge: KnowledgeAccess
    reasoning: Reasoning
    communication: Communication
    nonverbal: Nonverbal = Nonverbal()
    max_turns: int = Field(ge=1, le=30)
    permitted_actions: tuple[Action, ...]
    max_words: int = Field(ge=5, le=80)
    model: Text | None = None

    @model_validator(mode="after")
    def can_interview(self):
        if "ask" not in self.permitted_actions or len(set(self.permitted_actions)) != len(self.permitted_actions):
            raise ValueError("permitted_actions must contain ask and each action at most once")
        return self


class Identity(Frozen):
    name: Annotated[str, Field(min_length=1, max_length=160)]
    age: int = Field(ge=0, le=120)
    occupation: Annotated[str, Field(min_length=1, max_length=160)]
    background: Text
    social_context: Text
    language: Annotated[str, Field(min_length=1, max_length=160)]


class Fact(Frozen):
    id: Identifier
    topic: Text
    category: Literal["symptom", "chronology", "positive", "negative", "history", "medication", "social", "context"]
    truth: Text
    answer: AuthoredSpeech | None = None
    uncertain: AuthoredSpeech | None = None
    aliases: tuple[Text, ...]
    rule: Literal["open", "asked", "sensitive", "unknown"]
    min_turn: int = Field(default=1, ge=1, le=30)
    requires_privacy: bool = False
    confirms_privacy: bool = False

    @model_validator(mode="after")
    def valid_disclosure(self):
        if self.rule == "unknown":
            if self.answer is not None or self.uncertain is not None:
                raise ValueError("unknown facts cannot include a patient answer")
        elif self.answer is None or not self.aliases:
            raise ValueError("known facts need an answer and question aliases")
        if self.requires_privacy and self.rule != "sensitive":
            raise ValueError("privacy gating requires a sensitive fact")
        if self.confirms_privacy and self.rule != "asked":
            raise ValueError("privacy confirmation must be an explicitly asked fact")
        return self


class Belief(Frozen):
    topic: Text
    answer: AuthoredSpeech
    aliases: tuple[Text, ...] = Field(min_length=1)
    misconception: bool


class Reference(Frozen):
    diagnosis: Text
    differential: tuple[Text, ...]
    reasoning: Text
    safety_questions: tuple[Text, ...]
    evaluation: tuple[Identifier, ...]


class PublicCase(Frozen):
    presentation: Presentation
    chief_complaint: AuthoredSpeech


class MedicalCase(Frozen):
    id: Identifier
    label: Text
    presentation: Presentation
    identity: Identity
    chief_complaint: AuthoredSpeech
    facts: tuple[Fact, ...] = Field(min_length=1)
    beliefs: tuple[Belief, ...] = ()
    reference: Reference
    sources: tuple[HttpUrl, ...] = Field(min_length=1)
    validation: Literal["draft", "clinically_reviewed"]

    @model_validator(mode="after")
    def references_exist(self):
        ids = {fact.id for fact in self.facts}
        if len(ids) != len(self.facts) or not set(self.reference.evaluation) <= ids:
            raise ValueError("fact IDs must be unique and evaluation IDs must reference facts")
        return self

    def public(self) -> PublicCase:
        return PublicCase(presentation=self.presentation, chief_complaint=self.chief_complaint)


class InterviewMessage(Frozen):
    role: Literal["doctor", "patient"]
    text: Text


class AudioObservation(Frozen):
    elapsed_ms: int = Field(ge=0)
    speech_rate_wpm: float | None = Field(default=None, gt=0)
    pause_ms: int | None = Field(default=None, ge=0)
    interruption: bool | None = None


class VisualObservation(Frozen):
    elapsed_ms: int = Field(ge=0)
    head_yaw_degrees: float | None = Field(default=None, ge=-180, le=180)
    head_pitch_degrees: float | None = Field(default=None, ge=-180, le=180)
    nodded: bool | None = None
    facial_movements: tuple[Text, ...] = Field(default=(), max_length=20)


class TurnInput(Versioned):
    session_id: Identifier
    turn_id: Identifier
    timestamp: AwareDatetime
    doctor_utterance: Text
    audio: tuple[AudioObservation, ...] = Field(default=(), max_length=100)
    visual: tuple[VisualObservation, ...] = Field(default=(), max_length=100)


class Delivery(Frozen):
    voice_style: Text
    speech_rate: float = Field(gt=0)
    pause_ms: int = Field(ge=0)
    expression: Text
    gaze: Text
    gesture: Text | None = None


class Latency(Frozen):
    classification_ms: float = Field(ge=0)
    retrieval_ms: float = Field(default=0, ge=0)
    generation_ms: float = Field(ge=0)
    first_token_ms: float | None = Field(default=None, ge=0)
    first_speakable_ms: float | None = Field(default=None, ge=0)
    total_ms: float = Field(ge=0)
    doctor_generation_ms: float | None = Field(default=None, ge=0)
    doctor_first_token_ms: float | None = Field(default=None, ge=0)
    patient_initialization_ms: float = Field(default=0, ge=0)
    patient_validation_ms: float = Field(default=0, ge=0)
    patient_model_calls: int = Field(default=0, ge=0)
    patient_fallback: bool = False


class TurnResponse(Versioned):
    session_id: Identifier
    turn_id: Identifier
    patient_utterance: Text
    delivery: Delivery
    end_conversation: bool
    latency: Latency


class SpeechChunk(Versioned):
    type: Literal["speech"] = "speech"
    session_id: Identifier
    turn_id: Identifier
    text: Text
    delivery: Delivery


class TurnCompleted(Versioned):
    type: Literal["complete"] = "complete"
    response: TurnResponse
