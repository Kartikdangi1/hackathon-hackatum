"""Stress-test the patient: 7 doctor bots (bad -> good) x random patient persona, judged automatically.

    docker exec vip python scripts/stress_sim.py --round 1 [--turns 12] [--budget 1.0]

Patient pool: every persona in personas.json (cast onto its case by vip/casting.py) + one Patient
Constructor persona per generated case (asthma, migraine, appendicitis, diabetes). Rounds walk a fixed
shuffle of the pool, so 2 consecutive rounds cover all 10; doctor <-> patient pairing is random.

Doctor = cheap text model (gpt-4.1-mini via vip.llm). It gets ONLY a GP referral note (the medical
record) and the conversation; no metrics. The "average" doctor is styled on real doctor lines from
PriMock57 (CC BY 4.0, scripts/primock_gaps.py fetches it). Patient = the real engine text loop
(/api/engine/patient_turn), i.e. a TEXT proxy of the voice patient.
Output: logs/stress/round<N>/<doctor>.json + summary.json; prints one line per conversation.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vip import casting, certify, prompts  # noqa: E402

GENERATED = ["asthma", "migraine", "appendicitis", "diabetes"]   # vip/ledger_builder offline blueprints


# Bot doctors, judge and per-conversation row live in vip/certify.py (shared with the teacher's "Certify case").
METER = certify.Meter()
DOCTORS = certify.DOCTORS
who, referral = certify.who, certify.referral


async def conversation(style, persona, case_id, note, turns, examples):
    return await certify.conversation(style, persona, case_id, note, turns, examples, METER)


async def judge(conv, case, ident):
    return await certify.judge(conv, case, ident, METER)


def primock_examples(n: int = 12) -> str:
    from scripts.primock_gaps import CACHE, intervals
    lines = [t for p in sorted(CACHE.glob("*_doctor.TextGrid")) for _, _, t in intervals(p)
             if t.endswith("?") and 4 <= len(t.split()) <= 14]
    random.shuffle(lines)
    return " | ".join(re.sub(r"<[^>]+>", "", x) for x in lines[:n])


async def patient_pool() -> dict[str, str]:
    """persona id -> case id: the 6 built-in personas + one constructor persona per generated case."""
    pool = {p["id"]: p["case"] for p in prompts.personas()["patients"]}
    try:
        from vip import constructor, ledger_builder
    except ImportError:                                  # Patient Constructor not in this checkout
        return pool
    for n, cond in enumerate(GENERATED):
        case = (await ledger_builder.generate_case_ledger(cond, scrape_web=False))["case"]
        prompts.register_case(case)
        i = case["identity"]
        draft = constructor.generate_random_patient(["easy", "standard", "challenging", "hard"][n % 4], seed=100 + n)
        draft.update(name=i["name"], age=i["age"], gender=i["sex"], job=i["job"], case=case["id"])
        entry = constructor.build_persona_entry(draft)
        entry["id"] = f"gen_{cond}"
        prompts.register_patient_persona(entry)
        pool[entry["id"]] = case["id"]
    return pool


async def main(a) -> None:
    pool = await patient_pool()
    out_dir = ROOT / "logs" / "stress" / f"round{a.round}"
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed or a.round)
    examples = primock_examples()
    order = list(pool)
    random.Random(7).shuffle(order)                     # fixed order: rounds 1..3 cover the whole pool
    k = (a.round - 1) * len(DOCTORS)
    picks = [order[(k + i) % len(order)] for i in range(len(DOCTORS))]
    rng.shuffle(picks)                                  # random doctor <-> patient pairing
    personas = dict(zip(DOCTORS, picks))

    async def one(style: str) -> dict:
        """One doctor x patient conversation + judge. The 6 run concurrently (independent; same cost)."""
        persona = personas[style]
        case_id = pool[persona]
        case, pers = casting.case_for(case_id, persona), prompts.persona("patients", persona)
        ident = who(case, pers)
        conv = await conversation(style, persona, case_id, referral(case, pers), a.turns, examples)
        j = await judge(conv, case, ident)
        row = certify.row(style, persona, case_id, conv, j)
        (out_dir / f"{style}.json").write_text(json.dumps({**conv, "judge": j, "row": row}, indent=1))
        print(json.dumps({k: row[k] for k in row if k != "said"}, ensure_ascii=False), flush=True)
        return row

    if METER.spent > a.budget:
        print(f"budget reached (${METER.spent:.2f}), stopping"); return
    summary = list(await asyncio.gather(*(one(s) for s in DOCTORS)))
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1))
    print(f"spent≈${METER.spent:.2f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--turns", type=int, default=12)
    ap.add_argument("--budget", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=0)
    asyncio.run(main(ap.parse_args()))
