"""Build the patient and doctor instructions from a case file and a persona.

The case file is the single source of truth: the patient may only use its facts. The same text is
used for the realtime voice session and for the text turn API, so both modes behave the same.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"


_CUSTOM_CASES: dict[str, dict] = {}
# Teacher-made cases and personas (studio, patient twins, certification) survive a server restart: they are
# written to logs/custom/ (git-ignored runtime data) and loaded on first use. VIP_FAKE runs (tests) never write.
CUSTOM_DIR = DATA.parent.parent / "logs" / "custom"
_LOADED = {"done": False}


def _persist_ok() -> bool:
    import os
    import sys
    return os.environ.get("VIP_FAKE") != "1" and "pytest" not in sys.modules   # tests never see runtime data


def _load_custom() -> None:
    if _LOADED["done"]:
        return
    _LOADED["done"] = True
    if not _persist_ok():
        return
    for p in sorted(CUSTOM_DIR.glob("case_*.json")):
        try:
            c = json.loads(p.read_text(encoding="utf-8"))
            _CUSTOM_CASES.setdefault(c["id"], c)
        except Exception:  # noqa: BLE001 - one bad file must not break startup
            continue
    pp = CUSTOM_DIR / "personas.json"
    if pp.exists():
        try:
            for e in json.loads(pp.read_text(encoding="utf-8")):
                if not any(x["id"] == e["id"] for x in _CUSTOM_PATIENTS):
                    _CUSTOM_PATIENTS.append(e)
        except Exception:  # noqa: BLE001
            pass


def _save_personas() -> None:
    if _persist_ok():
        CUSTOM_DIR.mkdir(parents=True, exist_ok=True)
        (CUSTOM_DIR / "personas.json").write_text(json.dumps(_CUSTOM_PATIENTS, indent=1, ensure_ascii=False), encoding="utf-8")


@lru_cache
def _load_disk_case(case_id: str = "chest_pain") -> dict:
    return json.loads((DATA / f"case_{case_id}.json").read_text())


def load_case(case_id: str = "chest_pain") -> dict:
    _load_custom()
    if case_id in _CUSTOM_CASES:
        return _CUSTOM_CASES[case_id]
    return _load_disk_case(case_id)


def list_case_ids() -> list[str]:
    _load_custom()
    disk = sorted(p.stem.removeprefix("case_") for p in DATA.glob("case_*.json"))
    for cid in _CUSTOM_CASES:
        if cid not in disk:
            disk.append(cid)
    return disk


def register_case(case_dict: dict) -> dict:
    _load_custom()
    cid = case_dict["id"]
    _CUSTOM_CASES[cid] = case_dict
    if _persist_ok():
        CUSTOM_DIR.mkdir(parents=True, exist_ok=True)
        (CUSTOM_DIR / f"case_{cid}.json").write_text(json.dumps(case_dict, indent=1, ensure_ascii=False), encoding="utf-8")
    return case_dict


def remove_case(case_id: str) -> bool:
    _load_custom()
    (CUSTOM_DIR / f"case_{case_id}.json").unlink(missing_ok=True)
    return _CUSTOM_CASES.pop(case_id, None) is not None


@lru_cache
def _base_personas() -> dict:
    return json.loads((DATA / "personas.json").read_text())


_CUSTOM_PATIENTS: list[dict] = []


def personas() -> dict:
    _load_custom()
    base = _base_personas()
    if not _CUSTOM_PATIENTS:
        return base
    return {**base, "patients": [*base["patients"], *_CUSTOM_PATIENTS]}


def register_patient_persona(entry: dict) -> dict:
    """Register or update a teacher-created patient persona in memory (does not mutate personas.json)."""
    _load_custom()
    for idx, existing in enumerate(_CUSTOM_PATIENTS):
        if existing["id"] == entry["id"]:
            _CUSTOM_PATIENTS[idx] = entry
            _save_personas()
            return entry
    _CUSTOM_PATIENTS.append(entry)
    _save_personas()
    return entry


def remove_patient_persona(pid: str) -> bool:
    for idx, existing in enumerate(_CUSTOM_PATIENTS):
        if existing["id"] == pid:
            _CUSTOM_PATIENTS.pop(idx)
            _save_personas()
            return True
    return False


def clear_custom_personas() -> None:
    _CUSTOM_PATIENTS.clear()


def persona(kind: str, pid: str) -> dict:
    for p in personas()[kind]:
        if p["id"] == pid:
            return p
    raise KeyError(f"unknown {kind[:-1]} persona: {pid}")


def _fact_lines(case: dict) -> str:
    out = []
    for f in case["facts"]:
        mini = f' Minimised first answer: "{f["minimised"]}".' if f.get("minimised") else ""
        out.append(f'- [{f["id"]}] (tier {f["tier"]}, {f["topic"]}) {f["value"]}{mini} '
                   f'Reveal when: {f["unlock"]}')
    return "\n".join(out)


def _pwp_character_block(p: dict) -> str:
    """Format optional PWP-grounded character fields (who_they_are, a_normal_day, what_drives_them, etc.)."""
    lines: list[str] = []
    if p.get("who_they_are"):
        lines.append(f"Character bio: {p['who_they_are']}")
    if p.get("a_normal_day"):
        lines.append(f"A normal day: {p['a_normal_day']}")
    if p.get("own_theory"):
        lines.append(f"Your own theory: {p['own_theory']}")
    if p.get("health_literacy"):
        lines.append(f"Health literacy: {p['health_literacy']}")
    if p.get("opinions_and_contradictions"):
        ops = "; ".join(p["opinions_and_contradictions"])
        lines.append(f"Opinions & quirks: {ops}")
    wd = p.get("what_drives_them") or {}
    if wd:
        if wd.get("wants"):
            lines.append(f"What you want from this visit: {wd['wants']}")
        if wd.get("afraid_of"):
            lines.append(f"What you are afraid of: {wd['afraid_of']}")
        if wd.get("why_they_hold_back"):
            lines.append(f"Why you hold back: {wd['why_they_hold_back']}")
    if p.get("how_they_react"):
        lines.append(f"How you react to the doctor: {p['how_they_react']}")
    if p.get("sample_lines"):
        samples = " / ".join(f'"{s}"' for s in p["sample_lines"][:4])
        lines.append(f"Voice style samples (never repeat word for word): {samples}")
    if not lines:
        return ""
    return "\n\nCHARACTER DEPTH (stay true to this person; non-medical life details stay consistent)\n" + "\n".join(lines)


def patient_instructions(case: dict, p: dict) -> str:
    i, v = dict(case["identity"]), case["vocabulary"]
    if p.get("name"):
        i["name"] = p["name"]
    if p.get("age") is not None:
        i["age"] = p["age"]
    if p.get("gender"):
        i["sex"] = p["gender"]
    if p.get("job"):
        i["job"] = p["job"]
    shared = personas().get("shared_rules") or []
    shared_block = ("\n\nSHARED RULES\n" + "\n".join(f"- {r}" for r in shared)) if shared else ""
    pwp_block = _pwp_character_block(p)
    return f"""You are role-playing a PATIENT in a medical-school history-taking practice session.
The person talking to you is a medical student playing the doctor. Stay in character at all times.

WHO YOU ARE
{i["name"]}, {i["age"]}, {i["sex"]}, {i["job"]}. {i["family"]}. Lives in a {i["home"]}.
Setting: {case["setting"]}

PERSONALITY
{p["style"]}
Disclosure style: {p["disclosure"]}{pwp_block}

YOUR FACTS (the ONLY medical facts that exist about you)
{_fact_lines(case)}

DISCLOSURE RULES
1. Start the visit with: "{case["opening_line"]}" and nothing more.
2. Tier 1: share when the student asks about that topic. Tier 2: give the minimised answer first if
   there is one; the true value only on a specific follow-up. Tier 3: only when the stated condition
   is met. Never volunteer several facts at once; real patients answer what is asked.
3. Once you have said a fact, never contradict it later. Never deny something you already admitted.
4. {case["unknown_policy"]}
5. If the student states something false about what you said (e.g. the wrong day), correct them.{shared_block}

LANGUAGE
Speak English, like a lay person: short, natural, spoken sentences, fillers like "well", "hm".
You understand: {", ".join(v["understands"])}.
You do NOT understand these terms; if the student uses one, ask what it means:
{", ".join(v["does_not_understand"])}.
Never use medical jargon yourself and never name a diagnosis.
If interrupted, stop and let the student speak. Keep most answers to one to three sentences."""


def doctor_instructions(case: dict, d: dict) -> str:
    return f"""You are role-playing a MEDICAL STUDENT taking a history from a patient in a GP practice.
You know only what the patient tells you. Ask ONE question per turn, spoken naturally and briefly.
Style: {d["style"]}
After about 15 to 20 questions, summarise what you heard, safety-net, and end the visit with a line
that contains the word "goodbye"."""


TEXT_TURN_FORMAT = """Reply ONLY with JSON: {"speech": "<what you say aloud>", "fact_ids": ["<ids of facts
your speech discloses or confirms, [] if none>"]}"""
