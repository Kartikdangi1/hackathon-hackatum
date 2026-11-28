"""Run the V0 engine as a text consultation, replay, or latency benchmark."""

import argparse
import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from tempfile import NamedTemporaryFile
from time import perf_counter
from uuid import uuid4

import httpx

from . import catalog
from .doctor import Doctor
from .engine import Consultation, SessionError, Trajectory
from .patient import Patient
from .provider import ChatProvider, InferenceError
from .schemas import TurnInput


@asynccontextmanager
async def _provider(args):
    if args.offline:
        yield None
    else:
        async with httpx.AsyncClient(timeout=25) as client:
            yield ChatProvider(client, model=args.model)


def _session(args, provider):
    start = perf_counter()
    case = catalog.cases().get(args.case)
    patient = Patient(case, catalog.patients().get(args.patient), provider, seed=args.seed)
    doctor = None
    if args.command in {"auto", "bench"}:
        doctor = Doctor(catalog.doctors().get(args.doctor), provider, rag=args.rag,
                        graph=args.graph, seed=args.seed)
    return Consultation(patient, doctor, max_turns=args.turns,
                        initialization_ms=(perf_counter() - start) * 1000)


def _save(trajectory, path):
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
            temporary = Path(file.name)
            try:
                file.write(trajectory.model_dump_json(indent=2) + "\n")
                file.close()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)


def _display(turn):
    print(f"Doctor: {turn.request.doctor_utterance}")
    print(f"Patient: {turn.response.patient_utterance}  [{turn.response.latency.total_ms:.2f} ms]", flush=True)


def _distribution(values):
    values = sorted(value for value in values if value is not None)
    if not values:
        return {"samples": 0}
    summary = {"samples": len(values), "median_ms": round(median(values), 4)}
    if len(values) >= 30:
        summary["p95_ms"] = round(values[(95 * len(values) + 99) // 100 - 1], 4)
    return summary


async def _bench(args, provider):
    initializations = []
    first_turns = []
    later_turns = []
    rows = []
    for _ in range(args.runs):
        session = _session(args, provider)
        initializations.append(session.metadata.initialization_ms)
        first = True
        while not session.ended:
            record = await session.autonomous_turn()
            entry = record.response.latency
            (first_turns if first else later_turns).append(entry.total_ms)
            first = False
            rows.append(entry)
    metrics = {name: _distribution(getattr(row, name) for row in rows) for name in (
        "classification_ms", "retrieval_ms", "generation_ms", "first_token_ms",
        "first_speakable_ms", "total_ms", "doctor_generation_ms", "doctor_first_token_ms",
    )}
    print(json.dumps({
        "mode": "offline deterministic" if args.offline else "hosted",
        "initialization": _distribution(initializations),
        "first_turn": _distribution(first_turns),
        "subsequent_turns": _distribution(later_turns),
        **metrics,
    }, indent=2))


async def _execute(args):
    async with _provider(args) as provider:
        if args.command == "bench":
            await _bench(args, provider)
            return
        session = _session(args, provider)
        print(f"Session {session.metadata.session_id} | initialization {session.metadata.initialization_ms:.2f} ms")
        try:
            while not session.ended:
                if args.command == "auto":
                    _display(await session.autonomous_turn())
                    continue
                try:
                    utterance = input("Doctor: ").strip()
                except EOFError:
                    break
                if not utterance:
                    continue
                request = TurnInput(
                    session_id=session.metadata.session_id, turn_id=uuid4().hex,
                    timestamp=datetime.now(timezone.utc), doctor_utterance=utterance,
                )
                print("Patient:", end=" ", flush=True)
                async for event in session.stream(request):
                    if event.type == "speech":
                        print(event.text, end=" ", flush=True)
                    else:
                        print(f"[{event.response.latency.total_ms:.2f} ms]")
        finally:
            _save(session.trajectory(), args.save)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list case and persona identifiers")
    replay = commands.add_parser("replay", help="play back a recorded transcript without inference")
    replay.add_argument("file", type=Path)
    for name in ("auto", "human", "bench"):
        command = commands.add_parser(name)
        command.add_argument("--case", default="asthma")
        command.add_argument("--patient", default="open")
        command.add_argument("--offline", action="store_true")
        command.add_argument("--model")
        command.add_argument("--seed", type=int)
        command.add_argument("--turns", type=int, choices=range(1, 31), metavar="1..30")
        if name != "bench":
            command.add_argument("--save", type=Path)
        if name in {"auto", "bench"}:
            command.add_argument("--doctor", default="balanced")
            command.add_argument("--rag", action="store_true")
            command.add_argument("--graph", action="store_true")
        if name == "bench":
            command.add_argument("--runs", type=int, choices=range(1, 101), default=10, metavar="1..100")
    args = parser.parse_args()
    try:
        if args.command == "list":
            for name, load in (("Cases", catalog.cases), ("Patients", catalog.patients), ("Doctors", catalog.doctors)):
                print(name)
                for item in load().items:
                    print(f"  {item.id:18} {item.label}")
        elif args.command == "replay":
            for turn in Trajectory.model_validate_json(args.file.read_text(encoding="utf-8")).turns:
                _display(turn)
        else:
            asyncio.run(_execute(args))
    except (InferenceError, SessionError, KeyError, OSError, ValueError) as exc:
        parser.exit(1, f"Consultation: {exc}\n")
    except KeyboardInterrupt:
        parser.exit(130, "\nConsultation interrupted.\n")


if __name__ == "__main__":
    main()
