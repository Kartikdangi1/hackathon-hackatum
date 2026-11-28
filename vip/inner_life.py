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
    """Prompt block for one case: the lived moment (where you have just come from, what your body feels). Feelings, fears and shame
    now live in the persona's motives (vip/persona_spec.py); this block keeps only the day so far. Empty if the case has none."""
    life = _data().get(case_id)
    if not life:
        return ""
    lines = ["", "", "RIGHT NOW (your day so far)"]
    for key in ("now", "body"):
        lines += [i["text"] for i in life.get(key, [])]
    return "\n".join(lines)
