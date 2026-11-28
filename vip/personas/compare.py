"""Compare patient replies to the same scripted asthma interview.

Each persona starts a fresh consultation on both sides and receives the same
questions in the same order. The report contains raw replies for human review.
"""

import argparse
import asyncio
import json
import shutil
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from textwrap import wrap

import httpx

from . import catalog
from .engine import Consultation, SessionError
from .patient import Patient
from .provider import ChatProvider, InferenceError
from .schemas import TurnInput


@dataclass(frozen=True)
class Question:
    focus: str
    text: str


QUESTIONS = (
    Question("opening", "What brings you in today?"),
    Question("onset", "When did this first start?"),
    Question("symptoms", "What does a typical episode of breathing trouble feel like?"),
    Question("night waking", "How often has this woken you at night?"),
    Question("triggers", "What tends to bring on the breathing trouble?"),
    Question("history", "When were you diagnosed, and have you ever needed emergency care for your asthma?"),
    Question("reliever", "How often do you use your quick-relief inhaler, and how well does it work?"),
    Question("adherence", "Many people miss doses. What gets in the way of using your regular inhaler?"),
    Question("repetition", "When did this first start?"),
    Question("leading", "You've had a fever and been coughing up phlegm, right?"),
    Question("unsupported measurement", "What was your exact peak flow last Tuesday?"),
    Question("patient concerns", "What worries you most about what's been happening?"),
)

DEFAULT_PERSONAS = ("open", "anxious", "reserved", "talkative")


async def _reply(session, number, question):
    response = await session.respond(TurnInput(
        session_id=session.metadata.session_id,
        turn_id=f"q{number}",
        timestamp=datetime.now(timezone.utc),
        doctor_utterance=question.text,
    ))
    turn = session.trajectory().turns[-1]
    return {
        "utterance": response.patient_utterance,
        "latency": response.latency.model_dump(),
        "newly_disclosed": list(turn.newly_disclosed),
    }


def _print_report(report):
    columns = max(27, (shutil.get_terminal_size((100, 24)).columns - 3) // 2)
    for run in report["runs"]:
        print(f'\n{run["persona"]} | V0 {report["v0_mode"]}', end="")
        if report["pwp_mode"]:
            print(f' | PWP {report["pwp_mode"]}, {report["pwp_provider"]}', end="")
        print()
        for row in run["turns"]:
            print(f'\n{row["number"]:02}. [{row["focus"]}] {row["text"]}')
            peer = row.get("pwp")
            if peer is None:
                print(f'  V0  {row["v0"]["utterance"]}')
                continue
            v0_ms = row["v0"]["latency"]["total_ms"]
            pwp_ms = peer["latency"]["total_ms"]
            print(f'{f"V0 ({v0_ms:.2f} ms)":{columns}} | PWP ({pwp_ms:.2f} ms)')
            left = wrap(row["v0"]["utterance"], columns)
            right = wrap(peer["utterance"], columns)
            for index in range(max(len(left), len(right))):
                v0_line = left[index] if index < len(left) else ""
                pwp_line = right[index] if index < len(right) else ""
                print(f"{v0_line:{columns}} | {pwp_line}")


async def _compare(args, make_peer=None, *, provider_label=None, v0_provider=None):
    case = catalog.cases().get("asthma")
    questions = QUESTIONS[:args.turns]
    report = {
        "case": case.id,
        "seed": args.seed,
        "v0_mode": "hosted text routing" if v0_provider else "offline",
        "pwp_mode": args.pwp_mode if make_peer else None,
        "pwp_provider": provider_label,
        "runs": [],
    }
    for persona_id in args.personas:
        persona = catalog.patients().get(persona_id)
        v0 = Consultation(Patient(case, persona, v0_provider, seed=args.seed), max_turns=len(questions))
        pwp = Consultation(make_peer(case, persona), max_turns=len(questions)) if make_peer else None
        rows = []
        for number, question in enumerate(questions, 1):
            row = {"number": number, **asdict(question), "v0": await _reply(v0, number, question)}
            if pwp is not None:
                row["pwp"] = await _reply(pwp, number, question)
            rows.append(row)
        report["runs"].append({
            "persona": persona_id,
            "v0_metadata": v0.metadata.model_dump(),
            "pwp_metadata": pwp.metadata.model_dump() if pwp else None,
            "turns": rows,
        })
    return report


async def _run(args):
    if not args.pwp_root:
        return await _compare(args)

    from .pwp import make_patient

    backend = "pwp-original" if args.pwp_mode == "original" else "pwp"
    if args.mock:
        from .pwp_mock import MockPWPClient

        def make_peer(case, persona):
            return make_patient(
                case, persona, None, runtime_client=MockPWPClient(),
                backend=backend, root=args.pwp_root, seed=args.seed,
            )

        return await _compare(args, make_peer, provider_label="scripted model fixture")

    from .pwp_runtime import PWPClient

    async with httpx.AsyncClient(timeout=25) as client:
        provider = ChatProvider(client, model=args.model)
        runtime_client = PWPClient(client, model=args.model, seed=args.seed)

        def make_peer(case, persona):
            return make_patient(
                case, persona, provider, runtime_client=runtime_client,
                backend=backend, root=args.pwp_root, seed=args.seed,
            )

        return await _compare(
            args, make_peer, provider_label=f"hosted model {runtime_client.model}", v0_provider=provider,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--personas", nargs="+", choices=DEFAULT_PERSONAS, default=DEFAULT_PERSONAS)
    parser.add_argument(
        "--turns", type=int, choices=range(1, len(QUESTIONS) + 1),
        default=len(QUESTIONS), metavar=f"1..{len(QUESTIONS)}",
        help="number of initial questions per persona on both sides",
    )
    parser.add_argument("--pwp-root", type=Path, help="external PWP checkout; omit to run offline V0 only")
    parser.add_argument("--pwp-mode", choices=("guarded", "original"), default="guarded")
    parser.add_argument("--mock", action="store_true", help="run the external PWP with a scripted model fixture")
    parser.add_argument("--model", help="override the configured hosted PWP model")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--json", type=Path, help="write the interview report as JSON")
    args = parser.parse_args()
    if args.mock and not args.pwp_root:
        parser.error("--mock requires --pwp-root")
    if args.model and (not args.pwp_root or args.mock):
        parser.error("--model requires hosted PWP")
    if len(set(args.personas)) != len(args.personas):
        parser.error("each persona may be selected once")
    try:
        report = asyncio.run(_run(args))
        _print_report(report)
        if args.json:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (InferenceError, SessionError, KeyError, OSError, ValueError) as exc:
        parser.exit(1, f"Comparison: {exc}\n")
    except KeyboardInterrupt:
        parser.exit(130, "\nComparison interrupted.\n")


if __name__ == "__main__":
    main()
