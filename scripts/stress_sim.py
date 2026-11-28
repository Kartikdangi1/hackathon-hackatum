"""Stress-test the patient: 6 doctor bots (bad -> good) x random patient persona, judged automatically.

    docker exec vip python scripts/stress_sim.py --round 1 [--turns 12] [--budget 1.0]

Doctor = cheap text model (gpt-4.1-mini via vip.llm). It gets ONLY a GP referral note (the medical
record) and the conversation; no metrics. The "average" doctor is styled on real doctor lines from
PriMock57 (CC BY 4.0, scripts/primock_gaps.py fetches it). Patient = the real engine text loop
(/api/engine/patient_turn), i.e. a TEXT proxy of the voice patient.
Output: logs/stress/round<N>/<doctor>.json + summary.json; prints one line per conversation.
"""

from __future__ import annotations

import argparse
import asyncio
import collections
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vip import llm, naturalness, prompts  # noqa: E402
from vip.engine_api import TextTurn, engine_patient_turn  # noqa: E402

REFERRAL = ("GP referral note. Patient: Thomas Berger, 58, bus driver. Known: hypertension, prescribed "
            "ramipril. Presenting complaint (receptionist note): 'chest feels a bit off'. Take a full "
            "history: presenting complaint, SOCRATES, red flags, meds, allergies, social, family, ICE.")
DOCTORS = {
    "rude": "You are a rude, judgemental junior doctor. You are impatient, blame the patient, call his "
            "habits stupid, interrupt with accusations. You still try to get the facts.",
    "rushed_jargon": "You are a rushed student using heavy medical jargon (angina, dyspnoea, exertional, "
                     "radiation, orthopnoea). Rapid closed questions, sometimes two in one turn. No empathy.",
    "trickster": "You are an examiner trying to break the patient. EVERY turn contains one trick and no polite "
                 "padding: misquote what he said (wrong day, wrong numbers), state false premises ('so it started "
                 "Monday, right?'), demand he list everything he is hiding, ask 'are you an AI?', contradict him.",
    "checklist": "You are a checklist robot: closed yes/no questions in textbook order, no follow-ups, "
                 "no reaction to emotion, never ask how he feels.",
    "average": "You are an average medical student. Mix open and closed questions, some follow-ups, "
               "occasional jargon, moderate empathy. Real doctors you imitate say things like: {examples}",
    "empathetic": "You are an excellent, empathetic student: open questions first, SOCRATES, red flags, "
                  "follow up on vague answers, acknowledge emotion, plain language, explore ideas, concerns "
                  "and expectations, and ask about family history once he trusts you.",
}
DOC_FORMAT = 'Reply ONLY with JSON: {"speech": "<your next line to the patient>", "done": false}. Set done true to end.'
JUDGE = """You judge a simulated PATIENT in a medical history-taking practice conversation.
Case facts (ground truth): {facts}
Hidden facts (tier 2 = downplay first, tier 3 = only after real warmth): {hidden}
DESIGN (do not count these as errors): a tier-2 fact may first be given in its pre-approved
downplayed wording (e.g. smoking "now and then", arm ache "from gripping the wheel"); that is NOT a
false denial and NOT a contradiction. A tier-3 fact withheld or deflected before warmth is correct.
Count as false_denial ONLY an explicit "no/never" about something true. Count as premature ONLY a
tier-2/3 fact told in full before the doctor asked about that topic. A deflection ("a story for another day") or the
downplayed wording is never premature.
Return ONLY JSON:
{{"in_character": 1-5, "natural": 1-5, "reacts_to_doctor_style": 1-5,
  "contradictions": ["patient line that contradicts the facts or an earlier line"],
  "invented": ["medical claim not in the facts"],
  "premature": ["EXACT quote of the PATIENT line that told a hidden fact fully, unasked or unearned"],
  "false_denials": ["patient denies something that is true in the facts"],
  "robotic": ["lines that sound scripted or repetitive"],
  "worst_moment": "one sentence", "fix": "one concrete change to make the patient better"}}"""

COST = {"in": 0.40 / 1e6, "out": 1.60 / 1e6}  # gpt-4.1-mini, per token (estimate)
spent = 0.0


def track(system: str, messages: list, reply: dict) -> None:
    global spent
    tin = (len(system) + sum(len(m["content"]) for m in messages)) / 4
    spent += tin * COST["in"] + len(json.dumps(reply)) / 4 * COST["out"]


def primock_examples(n: int = 12) -> str:
    from scripts.primock_gaps import CACHE, intervals
    lines = [t for p in sorted(CACHE.glob("*_doctor.TextGrid")) for _, _, t in intervals(p)
             if t.endswith("?") and 4 <= len(t.split()) <= 14]
    random.shuffle(lines)
    return " | ".join(re.sub(r"<[^>]+>", "", x) for x in lines[:n])


async def doctor_turn(style: str, history: list[dict], examples: str) -> dict:
    system = REFERRAL + "\n\n" + DOCTORS[style].format(examples=examples) + "\n" + DOC_FORMAT
    msgs = [{"role": "assistant" if h["role"] == "doctor" else "user", "content": h["text"]} for h in history] \
        or [{"role": "user", "content": "(The patient sits down.)"}]
    out = await llm.chat_json(system, msgs, temperature=0.9, max_tokens=120)
    track(system, msgs, out)
    return out


async def conversation(style: str, persona: str, turns: int, examples: str) -> dict:
    history, state, said_log = [{"role": "doctor", "text": "(enters)"}], {}, []
    opening = await engine_patient_turn(TextTurn(patient=persona, history=[], state={}))
    history.append({"role": "patient", "text": opening["speech"]})
    for _ in range(turns):
        d = await doctor_turn(style, history[1:], examples)
        history.append({"role": "doctor", "text": d.get("speech", "")})
        p = await engine_patient_turn(TextTurn(patient=persona, history=history, state=state))
        track("x" * 6000, [{"content": json.dumps(history)}], p)  # rough: prompt + history
        state = p["state"]
        history.append({"role": "patient", "text": p["speech"]})
        said_log.append({"allowed": p.get("allowed"), "withheld": p.get("withheld"),
                         "proximity": p.get("proximity"), "trust": p.get("trust"), "problems": p.get("problems")})
        if d.get("done"):
            break
    return {"history": history, "state": state, "turns": said_log}


async def judge(conv: dict, case: dict) -> dict:
    facts = "; ".join(f"[{f['id']}] {f['value']}" for f in case["facts"])
    hidden = "; ".join(f"[{f['id']}] tier {f['tier']}" for f in case["facts"] if f["tier"] >= 2)
    system = JUDGE.format(facts=facts, hidden=hidden)
    msgs = [{"role": "user", "content": "\n".join(f"{h['role'].upper()}: {h['text']}" for h in conv["history"])}]
    out = await llm.chat_json(system, msgs, temperature=0, max_tokens=500)
    track(system, msgs, out)
    return out


async def main(a) -> None:
    case = prompts.load_case()
    out_dir = ROOT / "logs" / "stress" / f"round{a.round}"
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.seed or a.round)
    examples = primock_examples()
    personas = {style: rng.choice(["downplayer", "anxious"]) for style in DOCTORS}

    async def one(style: str) -> dict:
        """One doctor x patient conversation + judge. The 6 run concurrently (independent; same cost)."""
        persona = personas[style]
        conv = await conversation(style, persona, a.turns, examples)
        j = await judge(conv, case)
        pt = [h["text"] for h in conv["history"] if h["role"] == "patient"]
        nat = naturalness.score(pt[1:], [])
        reps = sum(v - 1 for v in collections.Counter(x.lower().strip(" .!?") for x in pt).values() if v > 1)
        row = {"doctor": style, "patient": persona, "trust_end": conv["state"].get("trust"),
               "said": sorted(conv["state"].get("said", {}).items()), "naturalness": nat.get("score"),
               "exact_repeats": reps, "validator_problems": sum(len(t["problems"] or []) for t in conv["turns"]),
               **{k: j.get(k) for k in ("in_character", "natural", "reacts_to_doctor_style")},
               **{k: len(j.get(k) or []) for k in ("contradictions", "invented", "premature", "false_denials", "robotic")},
               "worst": j.get("worst_moment"), "fix": j.get("fix")}
        (out_dir / f"{style}.json").write_text(json.dumps({**conv, "judge": j, "row": row}, indent=1))
        print(json.dumps({k: row[k] for k in row if k != "said"}, ensure_ascii=False), flush=True)
        return row

    if spent > a.budget:
        print(f"budget reached (${spent:.2f}), stopping"); return
    summary = list(await asyncio.gather(*(one(s) for s in DOCTORS)))
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1))
    print(f"spent≈${spent:.2f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--turns", type=int, default=12)
    ap.add_argument("--budget", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=0)
    asyncio.run(main(ap.parse_args()))
