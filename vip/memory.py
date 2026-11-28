"""Memory of the doctor across visits (Person A): the patient remembers how he was treated.

After a live visit the client saves what happened (trust at the end, how the doctor behaved, which
facts were told). On the next visit the patient's trust starts there, his greeting fits, and he does
not re-hide what he already admitted. Nothing medical changes between visits.

The bias is deliberate and controllable: the teacher picks the visit history as a difficulty setting
(fresh / remembered / after a good visit / after a bad visit), and students are graded on trust
*gained* during the visit, not the absolute level. Roadmap: docs/04-plan/patient-realism-roadmap.md §2.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from vip import delivery

ROOT = Path(__file__).resolve().parent.parent
STORE = ROOT / "logs" / "memory"
VISITS = ("fresh", "remembered", "good", "bad")

# Teacher presets: a remembered visit without needing a real one first.
PRESETS = {
    "good": {"trust_end": 0.75, "behaviour": {"empathy": 3, "jargon": 0, "interruptions": 0, "turns": 14},
             "facts": [], "preset": True},
    "bad": {"trust_end": 0.15, "behaviour": {"empathy": 0, "jargon": 3, "interruptions": 3, "turns": 9},
            "facts": [], "preset": True},
}


def doctor_id(name: str) -> str:
    return re.sub(r"[^a-z0-9_-]", "", (name or "").strip().lower().replace(" ", "_"))[:40] or "student"


def _path(case: str, patient: str, doctor: str) -> Path:
    return STORE / f"{doctor_id(case)}__{doctor_id(patient)}__{doctor_id(doctor)}.json"


def summarise(doctor_lines: list[str], interruptions: int, jargon: tuple | list) -> dict:
    """Count what the doctor did, with the same features the delivery engine uses."""
    feats = [delivery.features(t, jargon) for t in doctor_lines]
    return {"empathy": sum(f["empathy"] for f in feats), "jargon": sum(f["jargon"] for f in feats),
            "interruptions": int(interruptions), "turns": len(doctor_lines)}


def save(case: str, patient: str, doctor: str, record: dict) -> Path:
    STORE.mkdir(parents=True, exist_ok=True)
    p = _path(case, patient, doctor)
    p.write_text(json.dumps({**record, "saved": time.strftime("%Y-%m-%d %H:%M")}, indent=1))
    return p


def load(case: str, patient: str, doctor: str) -> dict | None:
    p = _path(case, patient, doctor)
    return json.loads(p.read_text()) if p.exists() else None


def resolve(visit: str, case: str, patient: str, doctor: str) -> dict | None:
    """The memory to use for this visit, or None for a fresh patient."""
    if visit in PRESETS:
        return PRESETS[visit]
    if visit == "remembered":
        return load(case, patient, doctor)
    return None


def tone(trust: float) -> str:
    return "warm" if trust >= 0.6 else "cold" if trust <= 0.35 else "neutral"


GREETING = {
    "warm": 'Greet them like someone you\'re glad to see again: "Ah, doctor! Good to see you again. How are you?"',
    "neutral": 'Greet them politely but plainly: "Hello again, doctor."',
    "cold": 'Greet them curtly, a little guarded: "Hi." or "Morning." Nothing more.',
}
GUARD = {
    "warm": "You trust this doctor. You open up sooner: on a specific question you give the true answer "
            "rather than the minimised one, and you may mention a worry if they give you room.",
    "neutral": "You are neither guarded nor especially open; the usual disclosure rules apply.",
    "cold": "You did not feel listened to last time. You are guarded: short answers, the minimised "
            "version first, and you make them earn it again. If they are kind now, you soften slowly.",
}


def block(mem: dict | None, case: dict) -> tuple[str, float | None]:
    """Prompt block for a returning visit, and the trust to start from. ("", None) when fresh."""
    if not mem:
        return "", None
    trust = float(mem.get("trust_end", 0.4))
    t = tone(trust)
    b = mem.get("behaviour", {})
    did = []
    if b.get("empathy"):
        did.append("they listened and showed they understood")
    if b.get("jargon"):
        did.append("they used words you didn't understand")
    if b.get("interruptions"):
        did.append("they cut you off")
    if not did:
        did.append("it was an ordinary, businesslike visit")
    facts = {f["id"]: f["value"] for f in case["facts"]}
    told = [facts[i] for i in mem.get("facts", []) if i in facts]
    lines = [
        "", "", "TODAY IS A FOLLOW-UP VISIT (one week later, the same doctor)",
        f"Last time: {'; '.join(did)}. You came away feeling {'reassured' if t == 'warm' else 'brushed off' if t == 'cold' else 'so-so'}.",
        f"Disclosure rule 1 (the opening line) does not apply today. {GREETING[t]}",
        GUARD[t],
        "Nothing medical has changed since last week and nothing new has happened; if asked, it's about the same.",
    ]
    if told:
        lines.append("You already told this doctor (you won't pretend otherwise): " + " / ".join(told))
    return "\n".join(lines), trust
