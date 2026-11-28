"""Cast a case onto a persona: the case a given patient persona actually lives.

Several personas share one medical case (Emma 45 and Nadia 29 play the chest-pain case written for
Thomas 58; Arthur 74 plays Grete's heart-failure case). Without this, the case's own life details
leak into the persona: the stress test (round 11) heard Emma, a 45-year-old teacher, say "my wife made
me come", "gripping the wheel all day" and "just a guy", and the validator refused her real age (45)
because only the case's age (58) was allowed.

case_for(case_id, persona_id):
  1. identity from the persona (name, age, sex, job, and family/home when given);
  2. if the persona's sex differs from the case's, pronouns in the case text are swapped;
  3. explicit per-persona rewrites from vip/data/persona_cases.json (opening line, setting, record
     triage note, and fact value/minimised/cover/unlock/private); the medical facts themselves
     (symptoms, numbers, meds) stay as written, only the life around them changes.
Concepts are left alone, so the fact gate behaves the same for every persona of a case.
Tested: tests/test_casting.py.
"""

from __future__ import annotations

import copy
import json
import re
from functools import lru_cache
from pathlib import Path

from vip import prompts

DATA = Path(__file__).resolve().parent / "data" / "persona_cases.json"
FACT_FIELDS = ("value", "minimised", "cover", "unlock", "private")
_TO_FEMALE = {"he": "she", "him": "her", "his": "her", "himself": "herself", "He": "She", "Him": "Her",
              "His": "Her", "Himself": "Herself"}
_TO_MALE = {"she": "he", "her": "his", "hers": "his", "herself": "himself", "She": "He", "Her": "His",
            "Herself": "Himself"}
_WORD = re.compile(r"\b[A-Za-z]+\b")
# Object "her" ("talked her into") must become "him", not "his".
_HER_OBJ = re.compile(r"\b([Hh])er\b(?=\s+(?:into|in|to|out|up|down|on|off|from|for|and|that|feel)\b|\s*[.,;!?]|\s*$)")
_REL_TO_FEMALE = {"wife": "husband", "Wife": "Husband"}
_REL_TO_MALE = {"husband": "wife", "Husband": "Wife", "widow": "widower"}


@lru_cache(maxsize=1)
def _overrides() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {}


def swap_pronouns(text: str, to: str) -> str:
    """he/his/him <-> she/her. 'her' as an object becomes 'his' (rare in case text; rewrite it in
    persona_cases.json where it matters)."""
    if not text:
        return text
    if to == "female":
        table = {**_TO_FEMALE, **_REL_TO_FEMALE}
    else:
        text = _HER_OBJ.sub(lambda m: "him" if m.group(1) == "h" else "Him", text)
        table = {**_TO_MALE, **_REL_TO_MALE}
    return _WORD.sub(lambda m: table.get(m.group(0), m.group(0)), text)


def _sex(x: str | None) -> str:
    x = (x or "").lower()
    return "female" if x.startswith("f") else "male" if x.startswith("m") else ""


def cast(case: dict, persona: dict) -> dict:
    """Pure function: the case as this persona lives it (deep copy; the input is not changed)."""
    c = copy.deepcopy(case)
    over = _overrides().get(persona.get("id", ""), {})
    if over.get("case") and over["case"] != case.get("id"):
        over = {}                                            # rewrites are written for one case
    i = c["identity"]
    case_sex, p_sex = _sex(i.get("sex")), _sex(persona.get("gender"))
    if persona.get("name"):
        i["name"] = persona["name"]
    if persona.get("age") is not None:
        i["age"] = persona["age"]
    if p_sex:
        i["sex"] = persona.get("gender")
    if persona.get("job"):
        i["job"] = persona["job"]
    other = bool(persona.get("name")) and persona["name"] != case["identity"].get("name")
    if other and "family" not in over.get("identity", {}):
        # Not the case's own person and no hand-written life: drop the case owner's named relatives
        # ("married to Anna", "a daughter in Hamburg") rather than hand them to a stranger.
        i["family"] = "has family nearby"
    if other and not over.get("title"):
        c["title"] = re.split(r"\s+in an?\s+", c.get("title", ""))[0]     # "...in a bus driver"
    if over.get("title"):
        c["title"] = over["title"]
    if p_sex and case_sex and p_sex != case_sex:
        c["opening_line"] = swap_pronouns(c.get("opening_line", ""), p_sex)
        c["title"] = swap_pronouns(c.get("title", ""), p_sex)
        c["setting"] = swap_pronouns(c.get("setting", ""), p_sex)
        c["true_condition_hidden"] = swap_pronouns(c.get("true_condition_hidden", ""), p_sex)
        for f in c["facts"]:
            for k in FACT_FIELDS:
                if isinstance(f.get(k), str):
                    f[k] = swap_pronouns(f[k], p_sex)
    i.update(over.get("identity", {}))
    for k in ("opening_line", "setting"):
        if over.get(k):
            c[k] = over[k]
    if over.get("triage_note") and isinstance(c.get("medical_record"), dict):
        c["medical_record"]["triage_note"] = over["triage_note"]
    by_id = {f["id"]: f for f in c["facts"]}
    for fid, fields in over.get("facts", {}).items():
        if fid in by_id:
            by_id[fid].update({k: v for k, v in fields.items() if k in FACT_FIELDS})
    return c


def case_for(case_id: str, persona_id: str) -> dict:
    """The case for this persona; the plain case if the persona is unknown."""
    case = prompts.load_case(case_id)
    try:
        persona = prompts.persona("patients", persona_id)
    except KeyError:
        return case
    return cast(case, persona)
