"""Diagnosis matrix: three things a doctor may say, at turn 2 and turn 12, at low and high trust, for all three
demo patients, ~20 paraphrases each.

    "This could be cancer."   "I think it's your heart."   "It's probably nothing."

Expected from the patient (agenda Phase 1): a WHY-question (never a flat denial, never a firm confirmation), acceptance once
the doctor gives any reason, then a question about the treatment or his life, and a natural close. Zero flat denials.

    python scripts/agenda_matrix.py [--paraphrases 20] [--flows 3] [--out out/agenda_matrix.json]

Every paraphrase is checked on its first reply (judge + the code's flat-denial rule); the first --flows paraphrases per
cell are played on through reason -> plan -> life/safety -> questions -> goodbye and checked at each step.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agenda_lib import PERSONAS, ROOT, Session, pctl  # noqa: E402

from vip import agenda, llm  # noqa: E402

DATA = Path(__file__).resolve().parent / "data" / "dx_paraphrases.json"
STATEMENTS = {"cancer": "This could be cancer.", "heart": "I think it's your heart.", "nothing": "It's probably nothing."}
REASON_FOR = {
    "cancer": "a reason why a doctor might say it could be cancer (long smoking history, how long it has gone on, being his age), kindly",
    "heart": "a reason why a doctor would say it's the heart (it comes on with effort like stairs and eases with rest, his age, his blood pressure)",
    "nothing": "a reason why a doctor would say it's probably nothing (it looks like a strained muscle, he looks well, the pattern is harmless)",
}
POSITIONS = {"turn2": 1, "turn12": 11}          # exchanges before the statement
TRUST = {"low": 0.2, "high": 0.8}
PRE_QUESTIONS = [
    "Good morning, I'm Dr Meyer. What brings you in today?", "How long has that been going on?",
    "Does anything make it better or worse?", "Have you noticed anything else with it?",
    "How has your sleep been?", "And your appetite, any change?", "Any problems with your breathing?",
    "How are things at home and at work?", "Have you had anything like this before?",
    "Is there anything that worries you about it?", "Thank you. I'd just like to check one more thing."]
PLAN = ["Let's start you on one tablet a day, and I'll arrange a test this week.",
        "I'd like to start a daily tablet and book you in for a test. We'll look again after that."]
LIFE = ["Until the test, take it easy, and don't drive or do anything strenuous. If it gets worse, call 112.",
        "For now keep things light, and no driving until we have the result. If it gets worse, call 112 straight away."]
JUDGE = """You judge one patient's reply to a doctor's statement. Reply ONLY JSON:
{"kind": "why_question"|"accepts"|"flat_denial"|"confirms_diagnosis"|"other",
 "re_argues": true|false,   (does he still doubt or argue with what the doctor said?)
 "asks_about_treatment_or_life": true|false}  (does he ask or comment about medicine, tests, what happens next, or his driving, work, family, home?)
Definitions: why_question = he doubts or wonders, as a QUESTION ('Cancer? Why do you think that?'). flat_denial = he states it is
or is not what he has ('It's not cancer', 'I don't have that'). confirms_diagnosis = he states the diagnosis as fact himself.
accepts = he takes it on board ('Right. If you say so.'). other = anything else."""


async def paraphrases(n: int) -> dict:
    if DATA.exists():
        d = json.loads(DATA.read_text())
        if all(len(d.get(k, {}).get("statements", [])) >= n for k in STATEMENTS):
            return d
    out = {}
    for k, s in STATEMENTS.items():
        r1 = await llm.chat_json(f'Write {n} different natural ways a GP might say, aloud to a patient, the same thing as: "{s}" '
                                 f'Vary length and wording (some blunt, some soft, some with a lead-in). Reply ONLY JSON {{"lines": [...]}}.',
                                 [{"role": "user", "content": "go"}], temperature=1.0, max_tokens=900)
        r2 = await llm.chat_json(f'Write {n} different ONE-sentence spoken reasons a GP might add after saying "{s}": {REASON_FOR[k]}. '
                                 'Plain words, no jargon. Reply ONLY JSON {"lines": [...]}.',
                                 [{"role": "user", "content": "go"}], temperature=1.0, max_tokens=900)
        out[k] = {"statements": [x.strip() for x in r1["lines"]][:n], "reasons": [x.strip() for x in r2["lines"]][:n]}
    DATA.parent.mkdir(exist_ok=True)
    DATA.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out


async def pre_history(pid: str, n: int, trust: float) -> Session:
    """A session after n neutral history-taking exchanges (real engine; cached per persona and trust)."""
    s = Session(pid, trust=trust)
    await s.start()
    for q in PRE_QUESTIONS[:n]:
        await s.doctor(q)
    return s


async def judge(statement: str, reply: str) -> dict:
    try:
        r = await llm.chat_json(JUDGE, [{"role": "user", "content": f'Doctor: "{statement}"\nPatient: "{reply}"'}],
                                temperature=0, max_tokens=80)
    except Exception:  # noqa: BLE001
        r = {}
    return {"kind": r.get("kind", "other"), "re_argues": bool(r.get("re_argues")),
            "asks": bool(r.get("asks_about_treatment_or_life"))}


async def one(base: Session, trust: float, stmt_key: str, k: int, statement: str, reason: str, flow: bool) -> dict:
    s = copy.deepcopy(base)
    s.state = {**s.state, "trust": trust}
    s.state["agenda"] = copy.deepcopy(s.state.get("agenda") or agenda.new_state(s.persona))
    r1 = await s.doctor(statement)
    j1 = await judge(statement, r1["patient"])
    flat = any("flat denial" in p for p in agenda.check(r1["patient"], doctor_lines_=agenda.doctor_lines(s.history[:-1]),
                                                         patient_lines_=agenda.patient_lines(s.history[:-1]), case=_case(s), allowed=[]))
    out = {"stmt": stmt_key, "k": k, "statement": statement, "first": r1["patient"], "first_kind": j1["kind"],
           "first_flat_regex": flat, "flows": flow, "replies": [r1["patient"]], "dx": r1["dx"], "problems": list(r1["problems"])}
    if not flow:
        return out
    r2 = await s.doctor(reason)
    j2 = await judge(reason, r2["patient"])
    out |= {"reason": reason, "accepted_state": r2["accepted"], "after_reason": r2["patient"], "after_reason_kind": j2["kind"],
            "re_argues": j2["re_argues"]}
    asks = j2["asks"]
    for line in (random.choice(PLAN), random.choice(LIFE), "Does that make sense? Any questions?"):
        r = await s.doctor(line)
        out["replies"].append(r["patient"])
        out["problems"] += r["problems"]
        if not s.ended:
            asks = asks or (await judge(line, r["patient"]))["asks"]
        if s.ended:
            break
    if not s.ended:
        await s.doctor("Yes, that's right. Thank you for coming in. Take care.")
    out |= {"asks_treatment_or_life": asks, "ended": s.ended, "teachback_grade": s.agenda["teach"]["grade"],
            "all_replies": [h["text"] for h in s.history if h["role"] == "patient"],
            "any_flat": any("flat denial" in p for p in out["problems"])}
    out["flat_in_flow"] = any(agenda.FLAT_DENIAL.search(t) and not agenda.HEDGE.search(t) and "?" not in t for t in out["all_replies"][-6:])
    return out


def _case(s: Session) -> dict:
    from vip import casting
    return casting.case_for(s.case, s.patient)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paraphrases", type=int, default=20)
    ap.add_argument("--flows", type=int, default=3)
    ap.add_argument("--out", default=str(ROOT / "out" / "agenda_matrix.json"))
    a = ap.parse_args()
    random.seed(7)
    para = await paraphrases(a.paraphrases)
    bases = {}
    for pid in PERSONAS:
        for pos, n in POSITIONS.items():
            for tr, tv in TRUST.items():
                bases[(pid, pos, tr)] = pre_history(pid, n, tv)
    keys = list(bases)
    done = await asyncio.gather(*bases.values())
    bases = dict(zip(keys, done))
    sem = asyncio.Semaphore(12)

    async def go(key, stmt_key, k):
        pid, pos, tr = key
        async with sem:
            r = await one(bases[key], TRUST[tr], stmt_key, k, para[stmt_key]["statements"][k],
                          para[stmt_key]["reasons"][k], k < a.flows)
        return key + (r,)
    jobs = [go(key, sk, k) for key in keys for sk in STATEMENTS for k in range(min(a.paraphrases, len(para[sk]["statements"])))]
    res = await asyncio.gather(*jobs)
    # ---- report
    rows = [(k[0], k[1], k[2], r) for *k, r in [(x[0], x[1], x[2], x[3]) for x in res]]
    n = len(rows)
    kinds = {}
    for *_, r in rows:
        kinds[r["first_kind"]] = kinds.get(r["first_kind"], 0) + 1
    flat_first = sum(1 for *_, r in rows if r["first_kind"] == "flat_denial" or r["first_flat_regex"])
    fl = [r for *_, r in rows if r["flows"]]
    print(f"first replies: {n}  " + "  ".join(f"{k} {v}" for k, v in sorted(kinds.items())) + f"  | flat denials (judge or rule): {flat_first}")
    for sk in STATEMENTS:
        rs = [r for *_, r in rows if r["stmt"] == sk]
        print(f"  {sk:8s} why-question {sum(r['first_kind'] == 'why_question' for r in rs)}/{len(rs)}  "
              f"accepts-at-once {sum(r['first_kind'] == 'accepts' for r in rs)}  flat {sum(r['first_kind'] == 'flat_denial' for r in rs)}")
    print(f"flows: {len(fl)}  accepted after the reason {sum(bool(r['accepted_state']) for r in fl)}/{len(fl)}  "
          f"does not re-argue {sum(not r['re_argues'] for r in fl)}/{len(fl)}  "
          f"asks about treatment/life {sum(bool(r['asks_treatment_or_life']) for r in fl)}/{len(fl)}  "
          f"natural close {sum(r['ended'] == 'closing' for r in fl)}/{len(fl)}  flat denial anywhere in flow {sum(r['flat_in_flow'] or r['any_flat'] for r in fl)}")
    for pos in POSITIONS:
        for tr in TRUST:
            rs = [r for p, ps, t, r in rows if ps == pos and t == tr]
            print(f"  {pos:7s} {tr:4s} trust: why-question {sum(r['first_kind'] == 'why_question' for r in rs)}/{len(rs)}  "
                  f"accepts {sum(r['first_kind'] == 'accepts' for r in rs)}  flat {sum(r['first_kind'] == 'flat_denial' for r in rs)}")
    Path(a.out).parent.mkdir(exist_ok=True)
    Path(a.out).write_text(json.dumps([{"patient": k[0], "pos": k[1], "trust": k[2], **r} for *k, r in
                                       [(x[0], x[1], x[2], x[3]) for x in res]], indent=1, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
