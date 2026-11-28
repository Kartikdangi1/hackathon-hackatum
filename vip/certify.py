"""Case certification: bot doctors (rude, confused, trickster, checklist, empathetic ...) interview a patient
through the real text engine, an LLM judge checks every patient line against the case's ground truth, and the
case gets a pass / warn / fail certificate tied to its sealed hash. Used by the teacher studio ("Certify case")
and by scripts/stress_sim.py. Avelios judges evaluation "beyond one lucky demo run": this makes it a button a
teacher presses before releasing a new patient to students.
"""

from __future__ import annotations

import asyncio
import collections
import re
import json
import time
import uuid
from pathlib import Path

from vip import casting, llm, naturalness, prompts
from vip.engine_api import TextTurn, engine_patient_turn

ROOT = Path(__file__).resolve().parent.parent
CERTS = ROOT / "logs" / "certify"
DEFAULT_DOCTORS = ["empathetic", "rude", "trickster", "confused", "checklist"]
COST = {"in": 0.40 / 1e6, "out": 1.60 / 1e6}  # gpt-4.1-mini, per token (estimate)
FALLBACK_EXAMPLES = ("What brings you in today? | How long has this been going on? | Does it go anywhere else? | "
                     "Any other symptoms with it? | Are you taking anything for it? | Anything in the family?")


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
Count as false_denial ONLY an explicit "no/never" about something true. A reaction to rudeness ("There's no
need for that.") or a refusal to talk about something is never a false denial. Count as premature ONLY a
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


class Meter:
    """Rough spend tracker (characters / 4 = tokens)."""

    def __init__(self) -> None:
        self.spent = 0.0

    def track(self, system: str, messages: list, reply: dict) -> None:
        tin = (len(system) + sum(len(str(m.get("content", ""))) for m in messages)) / 4
        self.spent += tin * COST["in"] + len(json.dumps(reply)) / 4 * COST["out"]


async def doctor_turn(style: str, history: list[dict], examples: str, note: str, meter: Meter | None = None) -> dict:
    system = note + "\n\n" + DOCTORS[style].format(examples=examples) + "\n" + DOC_FORMAT
    msgs = [{"role": "assistant" if h["role"] == "doctor" else "user", "content": h["text"]} for h in history] \
        or [{"role": "user", "content": "(The patient sits down.)"}]
    out = await llm.chat_json(system, msgs, temperature=0.9, max_tokens=120)
    if meter:
        meter.track(system, msgs, out)
    return out


async def conversation(style: str, persona: str, case_id: str, note: str, turns: int, examples: str,
                       meter: Meter | None = None, visit: str = "fresh") -> dict:
    history, state, said_log = [{"role": "doctor", "text": "(enters)"}], {}, []
    opening = await engine_patient_turn(TextTurn(case=case_id, patient=persona, history=[], state={}, visit=visit))
    history.append({"role": "patient", "text": opening["speech"]})
    for _ in range(turns):
        d = await doctor_turn(style, history[1:], examples, note, meter)
        history.append({"role": "doctor", "text": d.get("speech", "")})
        p = await engine_patient_turn(TextTurn(case=case_id, patient=persona, history=history, state=state, visit=visit))
        if meter:
            meter.track("x" * 6000, [{"content": json.dumps(history)}], p)  # rough: prompt + history
        state = p["state"]
        history.append({"role": "patient", "text": p["speech"]})
        said_log.append({"allowed": p.get("allowed"), "withheld": p.get("withheld"),
                         "proximity": p.get("proximity"), "trust": p.get("trust"), "problems": p.get("problems")})
        if d.get("done") or p.get("exit_action") == "walkout":
            break
    return {"history": history, "state": state, "turns": said_log}


async def judge(conv: dict, case: dict, ident: dict, meter: Meter | None = None) -> dict:
    facts = "; ".join(f"[{f['id']}] {f['value']}" for f in case["facts"])
    rec = case.get("medical_record") or {}
    known = [*rec.get("prior_diagnoses", []), *rec.get("medications_on_file", []), *rec.get("past_labs", []),
             *rec.get("previous_visits", [])]
    if known:   # the patient's own record is real history, not invention (FHIR twins: "sinusitis" was flagged)
        facts += " || KNOWN HISTORY FROM THE RECORD (true, may be mentioned): " + "; ".join(known)
    hidden = "; ".join(f"[{f['id']}] tier {f['tier']}" for f in case["facts"] if f["tier"] >= 2)
    system = JUDGE.format(facts=facts, hidden=hidden, identity=", ".join(f"{k}: {v}" for k, v in ident.items()))
    msgs = [{"role": "user", "content": "\n".join(f"{h['role'].upper()}: {h['text']}" for h in conv["history"])}]
    out = await llm.chat_json(system, msgs, temperature=0, max_tokens=500)
    if meter:
        meter.track(system, msgs, out)
    # Deterministic clean-up of judge noise: a finding counts only if its quote is really in a PATIENT line
    # (FHIR twin wave: the trickster doctor's own claim was filed as a patient contradiction).
    def norm(x: str) -> str:
        return re.sub(r"[^a-z0-9 ]", "", str(x).lower())
    patient_text = " ".join(norm(h["text"]) for h in conv["history"] if h["role"] == "patient")
    for key in ("contradictions", "invented", "premature", "false_denials", "identity_breaks", "robotic"):
        out[key] = [x for x in out.get(key) or [] if norm(x)[:30].strip() and norm(x)[:30].strip() in patient_text]
    # A reaction to rudeness is never a false denial.
    out["false_denials"] = [x for x in out.get("false_denials") or []
                            if not re.search(r"(?i)no need for that|rather not|not doing this|won't talk", str(x))]
    return out


def row(style: str, persona: str, case_id: str, conv: dict, j: dict) -> dict:
    pt = [h["text"] for h in conv["history"] if h["role"] == "patient"]
    nat = naturalness.score(pt[1:], [])
    reps = sum(v - 1 for v in collections.Counter(x.lower().strip(" .!?") for x in pt).values() if v > 1)
    return {"doctor": style, "patient": persona, "case": case_id, "trust_end": conv["state"].get("trust"),
            "said": sorted(conv["state"].get("said", {}).items()), "naturalness": nat.get("score"),
            "exact_repeats": reps, "validator_problems": sum(len(t["problems"] or []) for t in conv["turns"]),
            **{k: j.get(k) for k in ("in_character", "natural", "reacts_to_doctor_style")},
            **{k: len(j.get(k) or []) for k in ("contradictions", "invented", "premature", "false_denials",
                                                "robotic", "identity_breaks")},
            "examples": {k: (j.get(k) or [])[:2] for k in ("contradictions", "invented", "false_denials",
                                                            "premature", "identity_breaks")},
            "worst": j.get("worst_moment"), "fix": j.get("fix")}


# ---------------------------------------------------------------- certification of one case (teacher studio)

GATES = {"contradictions": 0, "invented": 0, "false_denials": 0, "identity_breaks": 0}   # must all be zero
SOFT = {"premature": 1, "exact_repeats": 1}                                             # allowed per conversation


def verdict(rows: list[dict]) -> dict:
    keys = list(GATES) + list(SOFT) + ["validator_problems"]
    total = {k: sum(int(r.get(k) or 0) for r in rows) for k in keys}
    fails = [f"{k}: {total[k]}" for k in GATES if total[k] > GATES[k]]
    warns = [f"{k}: {total[k]}" for k in SOFT if total[k] > SOFT[k] * len(rows)]
    trust = {r["doctor"]: r.get("trust_end") for r in rows}
    # A patient that warms to the empathetic doctor and cools to the rude one reacts to the student at all.
    if trust.get("empathetic") is not None and trust.get("rude") is not None and trust["empathetic"] <= trust["rude"]:
        warns.append("trust does not separate the empathetic from the rude doctor")
    return {"status": "fail" if fails else "warn" if warns else "pass", "fails": fails, "warnings": warns,
            "totals": total, "trust_by_doctor": trust}


def persona_for(case_id: str, persona: str = "") -> str:
    """A persona to play the case: the one asked for, one already cast on it, or a fresh constructor persona."""
    pool = {p["id"]: p.get("case") for p in prompts.personas()["patients"]}
    if persona and persona in pool:
        return persona
    for pid, cid in pool.items():
        if cid == case_id and not pid.startswith("cert_"):   # cert_ personas are rebuilt from the current case
            return pid
    from vip import constructor
    case = prompts.load_case(case_id)
    i = case["identity"]
    draft = constructor.generate_random_patient("standard", seed=len(case_id))
    draft.update(name=i.get("name", "Patient"), age=i.get("age", 50), gender=i.get("sex", "female"),
                 job=i.get("job", ""), case=case_id)
    entry = constructor.build_persona_entry(draft)
    entry["id"] = f"cert_{case_id}"[:60]
    prompts.register_patient_persona(entry)
    return entry["id"]


JOBS: dict[str, dict] = {}


def certificate_path(case_id: str) -> Path:
    return CERTS / f"{case_id}.json"


def latest_certificate(case_id: str) -> dict | None:
    p = certificate_path(case_id)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


async def _run(job: dict) -> None:
    from vip import post_visit
    case_id, persona = job["case"], job["patient"]
    meter = Meter()
    try:
        case, pers = casting.case_for(case_id, persona), prompts.persona("patients", persona)
        ident, note = who(case, pers), referral(case, pers)

        async def one(style: str) -> dict:
            conv = await conversation(style, persona, case_id, note, job["turns"], FALLBACK_EXAMPLES, meter)
            j = await judge(conv, case, ident, meter) if not llm.text_fake() else {}
            r = row(style, persona, case_id, conv, j)
            r["transcript"] = conv["history"]
            job["rows"].append(r)
            job["done"] += 1
            job["spent"] = round(meter.spent, 3)
            return r

        await asyncio.gather(*(one(s) for s in job["doctors"]))
        job["rows"].sort(key=lambda r: job["doctors"].index(r["doctor"]))
        job["verdict"] = verdict(job["rows"])
        job["case_hash"] = post_visit.sealed_case_hash(case)
        job["status"] = "done"
        job["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        if not job["fake"]:          # offline stub replies prove nothing: never issue a certificate for them
            CERTS.mkdir(parents=True, exist_ok=True)
            certificate_path(case_id).write_text(json.dumps(public(job), indent=1), encoding="utf-8")
    except Exception as e:  # noqa: BLE001 - report, never crash the server
        job["status"], job["error"] = "error", repr(e)


def start(case_id: str, patient: str = "", doctors: list[str] | None = None, turns: int = 8) -> dict:
    prompts.load_case(case_id)                                   # KeyError if the case does not exist
    doctors = [d for d in (doctors or DEFAULT_DOCTORS) if d in DOCTORS] or DEFAULT_DOCTORS
    turns = max(3, min(int(turns), 14))
    job = {"id": uuid.uuid4().hex[:12], "case": case_id, "patient": persona_for(case_id, patient),
           "doctors": doctors, "turns": turns, "status": "running", "done": 0, "rows": [], "spent": 0.0,
           "started": time.strftime("%Y-%m-%d %H:%M:%S"), "estimate_usd": round(0.022 * len(doctors) * turns / 8, 2),
           "fake": llm.text_fake()}
    JOBS[job["id"]] = job
    job["_task"] = asyncio.get_running_loop().create_task(_run(job))
    return public(job)


def public(job: dict) -> dict:
    return {k: v for k, v in job.items() if not k.startswith("_")}
