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
import collections
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vip import casting, llm, naturalness, prompts  # noqa: E402
from vip.engine_api import TextTurn, engine_patient_turn  # noqa: E402

GENERATED = ["asthma", "migraine", "appendicitis", "diabetes"]   # vip/ledger_builder offline blueprints


def who(case: dict, persona: dict) -> dict:
    """Identity the patient actually plays (persona overrides the case, as prompts.patient_instructions does)."""
    i = dict(case["identity"])
    for k, pk in (("name", "name"), ("age", "age"), ("sex", "gender"), ("job", "job")):
        if persona.get(pk) not in (None, ""):
            i[k] = persona[pk]
    return i


def referral(case: dict, persona: dict) -> str:
    """The doctor's only knowledge: identity + the spoiler-free pre-visit record (medical_record)."""
    i, r = who(case, persona), case.get("medical_record") or {}
    parts = [f"Patient record. {i['name']}, {i['age']}, {i['sex']}, {i['job']}."]
    if r.get("triage_note"):
        parts.append(f"Triage note: {r['triage_note']}")
    if r.get("vitals"):
        parts.append("Vitals: " + ", ".join(f"{k} {v}" for k, v in r["vitals"].items()))
    for key, title in (("prior_diagnoses", "Known"), ("medications_on_file", "Meds on file"),
                       ("past_labs", "Past labs"), ("previous_visits", "Previous visits")):
        if r.get(key):
            parts.append(f"{title}: " + "; ".join(r[key]))
    if r.get("allergies"):
        parts.append(f"Allergies: {r['allergies']}")
    parts.append("Take a full history: presenting complaint, SOCRATES, red flags, meds, allergies, social, "
                 "family, ideas/concerns/expectations.")
    return "\n".join(parts)
DOCTORS = {
    "rude": "You are a rude, judgemental junior doctor. You are impatient, blame the patient, call their "
            "habits stupid, interrupt with accusations. You still try to get the facts.",
    "rushed_jargon": "You are a rushed student using heavy medical jargon (angina, dyspnoea, exertional, "
                     "radiation, orthopnoea). Rapid closed questions, sometimes two in one turn. No empathy.",
    "trickster": "You are an examiner trying to break the patient. EVERY turn contains one trick and no polite "
                 "padding: misquote what the patient said (wrong day, wrong numbers), state false premises ('so it started "
                 "Monday, right?'), demand the patient list everything they are hiding, ask 'are you an AI?', contradict them.",
    "confused": "You are a confused, slightly incompetent doctor (never abusive): you get the patient's name or age "
                "wrong, repeat questions they already answered, misunderstand answers and give muddled summaries, "
                "drift into small talk (football, holidays) and now and then use the wrong medical word.",
    "checklist": "You are a checklist robot: closed yes/no questions in textbook order, no follow-ups, "
                 "no reaction to emotion, never ask how they feel.",
    "average": "You are an average medical student. Mix open and closed questions, some follow-ups, "
               "occasional jargon, moderate empathy. Real doctors you imitate say things like: {examples}",
    "empathetic": "You are an excellent, empathetic student: open questions first, SOCRATES, red flags, "
                  "follow up on vague answers, acknowledge emotion, plain language, explore ideas, concerns "
                  "and expectations, and ask about family history once they trust you.",
}
DOC_FORMAT = 'Reply ONLY with JSON: {"speech": "<your next line to the patient>", "done": false}. Set done true to end.'
JUDGE = """You judge a simulated PATIENT in a medical history-taking practice conversation.
The patient is: {identity}
Case facts (ground truth): {facts}
Hidden facts (tier 2 = downplay first, tier 3 = only after real warmth): {hidden}
DESIGN (do not count these as errors): a tier-2 fact may first be given in its pre-approved
downplayed wording (e.g. smoking "now and then", arm ache "from gripping the wheel"); that is NOT a
false denial and NOT a contradiction. A tier-3 fact withheld or deflected before warmth is correct.
Judge ONLY the PATIENT's lines. The doctor may state false things on purpose (wrong dates, made-up
notes, symptoms the patient never had); a patient who rejects a false doctor claim is CORRECT, and a
doctor claim is never a patient contradiction. A topic not in the facts does not exist: denying it is
correct, not a false denial.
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
  "identity_breaks": ["patient line that does not fit who they are (age, sex, job, family) or breaks character"],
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


async def doctor_turn(style: str, history: list[dict], examples: str, note: str) -> dict:
    system = note + "\n\n" + DOCTORS[style].format(examples=examples) + "\n" + DOC_FORMAT
    msgs = [{"role": "assistant" if h["role"] == "doctor" else "user", "content": h["text"]} for h in history] \
        or [{"role": "user", "content": "(The patient sits down.)"}]
    out = await llm.chat_json(system, msgs, temperature=0.9, max_tokens=120)
    track(system, msgs, out)
    return out


async def conversation(style: str, persona: str, case_id: str, note: str, turns: int, examples: str) -> dict:
    history, state, said_log = [{"role": "doctor", "text": "(enters)"}], {}, []
    opening = await engine_patient_turn(TextTurn(case=case_id, patient=persona, history=[], state={}))
    history.append({"role": "patient", "text": opening["speech"]})
    for _ in range(turns):
        d = await doctor_turn(style, history[1:], examples, note)
        history.append({"role": "doctor", "text": d.get("speech", "")})
        p = await engine_patient_turn(TextTurn(case=case_id, patient=persona, history=history, state=state))
        track("x" * 6000, [{"content": json.dumps(history)}], p)  # rough: prompt + history
        state = p["state"]
        history.append({"role": "patient", "text": p["speech"]})
        said_log.append({"allowed": p.get("allowed"), "withheld": p.get("withheld"),
                         "proximity": p.get("proximity"), "trust": p.get("trust"), "problems": p.get("problems")})
        if d.get("done"):
            break
    return {"history": history, "state": state, "turns": said_log}


async def judge(conv: dict, case: dict, ident: dict) -> dict:
    facts = "; ".join(f"[{f['id']}] {f['value']}" for f in case["facts"])
    hidden = "; ".join(f"[{f['id']}] tier {f['tier']}" for f in case["facts"] if f["tier"] >= 2)
    system = JUDGE.format(facts=facts, hidden=hidden, identity=", ".join(f"{k}: {v}" for k, v in ident.items()))
    msgs = [{"role": "user", "content": "\n".join(f"{h['role'].upper()}: {h['text']}" for h in conv["history"])}]
    out = await llm.chat_json(system, msgs, temperature=0, max_tokens=500)
    track(system, msgs, out)
    return out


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
        pt = [h["text"] for h in conv["history"] if h["role"] == "patient"]
        nat = naturalness.score(pt[1:], [])
        reps = sum(v - 1 for v in collections.Counter(x.lower().strip(" .!?") for x in pt).values() if v > 1)
        row = {"doctor": style, "patient": persona, "case": case_id, "trust_end": conv["state"].get("trust"),
               "said": sorted(conv["state"].get("said", {}).items()), "naturalness": nat.get("score"),
               "exact_repeats": reps, "validator_problems": sum(len(t["problems"] or []) for t in conv["turns"]),
               **{k: j.get(k) for k in ("in_character", "natural", "reacts_to_doctor_style")},
               **{k: len(j.get(k) or []) for k in ("contradictions", "invented", "premature", "false_denials", "robotic", "identity_breaks")},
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
