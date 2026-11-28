"""Extra student-roster patients (asthma, migraine, appendicitis, diabetes) next to personas.json.

The roster was only chest pain and heart failure. vip/data/roster_extra.json lists four more patients
whose cases live in vip/data/case_<case>.json; register() adds them to the persona registry at server
start (prompts.register_patient_persona), so the dropdown, engine, voice and avatar all see them like
built-in patients. A persona whose case file is missing is skipped. Tested: tests/test_roster.py.
"""

from __future__ import annotations

import json
from pathlib import Path

from vip import prompts

DATA = Path(__file__).resolve().parent / "data" / "roster_extra.json"


def entries() -> list[dict]:
    return json.loads(DATA.read_text(encoding="utf-8")).get("patients", []) if DATA.exists() else []


def register() -> list[str]:
    known = {p["id"] for p in prompts.personas()["patients"]}
    added = []
    for e in entries():
        if e["id"] in known:
            continue
        try:
            prompts.load_case(e["case"])
        except FileNotFoundError:
            continue
        reg = getattr(prompts, "register_patient_persona", None)
        if reg:
            reg(e)
        else:                                        # older prompts.py: extend the cached persona list
            prompts.personas()["patients"].append(e)
        added.append(e["id"])
    return added
