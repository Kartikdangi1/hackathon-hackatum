"""The patient's inner life (Person A): a first-person, present-tense lived moment for live voice.

A fact list makes a patient who recites; a lived moment (where he has just come from, what his body
feels, what he fears, what he is ashamed of, what he wants) makes one who *reacts*. Every line cites
evidence in the case (fact ids or identity/setting), so feelings colour the delivery but never add a
symptom: "he may feel more, never invent". Data: vip/data/inner_life.json. Tested: tests/test_inner_life.py.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "inner_life.json"
SECTIONS = [("now", "Right now"), ("body", "Your body"), ("fear", "What you're afraid of"),
            ("shame", "What you'd rather not admit"), ("goal", "What you want")]


@lru_cache(maxsize=1)
def _data() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {}


def block(case_id: str, persona_id: str) -> str:
    """Prompt block for one case and persona; empty if the case has no inner life yet."""
    life = _data().get(case_id)
    if not life:
        return ""
    lines = ["", "", "YOUR INNER LIFE (this is your real life, today; feel it, don't recite it)"]
    for key, title in SECTIONS:
        items = life.get(key, [])
        if items:
            lines.append(f"{title}: " + " ".join(i["text"] for i in items))
    carry = life.get("carry", {}).get(persona_id)
    if carry:
        lines.append(f"How you carry it: {carry}")
    lines += [
        "Rules: inside the conversation you are this person, living this day; never refer to role-play,",
        "AI, a simulation or a script. These feelings shape HOW you answer (hesitation, a joke, a quieter",
        "voice); they never add symptoms or facts beyond YOUR FACTS, and the disclosure rules still",
        "decide WHICH medical facts you say. When the doctor asks how you feel, what worries you or what you",
        "think is going on, say it in your own way: a real answer, not a deflection. Never list your feelings",
        "like a checklist; let them leak.",
    ]
    return "\n".join(lines)
