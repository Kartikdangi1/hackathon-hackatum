"""Build the patient and doctor instructions from a case file and a persona.

The case file is the single source of truth: the patient may only use its facts. The same text is
used for the realtime voice session and for the text turn API, so both modes behave the same.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"


# What the patient does with a question his facts do not cover (agenda Phase 0.2). One text for every case: the
# old "plausible, unremarkable negative" rule made him invent firm answers ("it's not cancer").
UNKNOWN_POLICY = (
    "If asked about something your facts don't cover, say you're not sure or haven't noticed, never a firm yes "
    "or no. You know what you feel and have your own guess about the cause, but you do NOT know your diagnosis; "
    "only the doctor can tell you."
)
UNKNOWN_POLICY_GATED = (
    "If asked about something your facts don't cover, FIRST check the PRIVATE TOPICS list below. If the question "
    "touches one (in any wording, medical words, a leading statement or a scolding), use that topic's cover line "
    "or stay vague: never say no, never, none or fine about it, never say a relative is alive or well, and do not "
    "agree when the student sums it up wrongly. For anything else: say you're not sure or haven't noticed, never a "
    "firm yes or no. You know what you feel and have your own guess about the cause, but you do NOT know your "
    "diagnosis; only the doctor can tell you."
)

_CUSTOM_CASES: dict[str, dict] = {}


@lru_cache
def _load_disk_case(case_id: str = "chest_pain") -> dict:
    return json.loads((DATA / f"case_{case_id}.json").read_text())


def load_case(case_id: str = "chest_pain") -> dict:
    if case_id in _CUSTOM_CASES:
        return _CUSTOM_CASES[case_id]
    return _load_disk_case(case_id)


def list_case_ids() -> list[str]:
    disk = sorted(p.stem.removeprefix("case_") for p in DATA.glob("case_*.json"))
    for cid in _CUSTOM_CASES:
        if cid not in disk:
            disk.append(cid)
    return disk


def register_case(case_dict: dict) -> dict:
    cid = case_dict["id"]
    _CUSTOM_CASES[cid] = case_dict
    return case_dict


def remove_case(case_id: str) -> bool:
    return _CUSTOM_CASES.pop(case_id, None) is not None


@lru_cache
def _base_personas() -> dict:
    return json.loads((DATA / "personas.json").read_text())


_CUSTOM_PATIENTS: list[dict] = []


def personas() -> dict:
    base = _base_personas()
    if not _CUSTOM_PATIENTS:
        return base
    return {**base, "patients": [*base["patients"], *_CUSTOM_PATIENTS]}


def register_patient_persona(entry: dict) -> dict:
    """Register or update a teacher-created patient persona in memory (does not mutate personas.json)."""
    for idx, existing in enumerate(_CUSTOM_PATIENTS):
        if existing["id"] == entry["id"]:
            _CUSTOM_PATIENTS[idx] = entry
            return entry
    _CUSTOM_PATIENTS.append(entry)
    return entry


def remove_patient_persona(pid: str) -> bool:
    for idx, existing in enumerate(_CUSTOM_PATIENTS):
        if existing["id"] == pid:
            _CUSTOM_PATIENTS.pop(idx)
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


def sample_text(s: str) -> str:
    """A sample line is stored as "situation => line" (or just the line)."""
    return s.split("=>", 1)[1].strip() if "=>" in s else s


def sample_label(s: str) -> str:
    return s.split("=>", 1)[0].strip() if "=>" in s else "tone only"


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
        lines.append("Voice samples: TONE ONLY. Each belongs to the situation named; never reuse one word for word, and never in another situation:\n"
                     + "\n".join(f"  ({sample_label(s)}) \"{sample_text(s)}\"" for s in p["sample_lines"][:6]))
    if not lines:
        return ""
    return "\n\nCHARACTER DEPTH (stay true to this person; non-medical life details stay consistent)\n" + "\n".join(lines)


def patient_instructions(case: dict, p: dict, gated: bool = False) -> str:
    """``gated``: the patient engine decides what he may reveal (vip/engine.py), so the prompt leaves out the
    tier rule it would only duplicate."""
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
    tier_rule = "" if gated else (
        "2. Tier 1: share when the student asks about that topic. Tier 2: give the minimised answer first if\n"
        "   there is one; the true value only on a specific follow-up. Tier 3: only when the stated condition\n"
        "   is met. Never volunteer several facts at once; real patients answer what is asked.\n")
    n, n2, n3 = (2, 3, 4) if gated else (3, 4, 5)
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
{tier_rule}{n}. Once you have said a fact, never contradict it later. Never deny something you already admitted.
{n2}. {case["unknown_policy"]}
{n3}. If the student states something false about what you said (e.g. the wrong day), correct them.{shared_block}

LANGUAGE
Speak English.
You understand: {", ".join(v["understands"])}.
You do NOT understand these terms; if the student uses one, ask what it means:
{", ".join(v["does_not_understand"])}.
Never use medical jargon yourself and never name a diagnosis.
If interrupted, stop and let the student speak."""


def doctor_instructions(case: dict, d: dict) -> str:
    return f"""You are role-playing a MEDICAL STUDENT taking a history from a patient in a GP practice.
You know only what the patient tells you. Ask ONE question per turn, spoken naturally and briefly.
Style: {d["style"]}
After about 15 to 20 questions, summarise what you heard, safety-net, and end the visit with a line
that contains the word "goodbye"."""


TEXT_TURN_FORMAT = """Reply ONLY with JSON: {"speech": "<what you say aloud>", "fact_ids": ["<ids of facts
your speech discloses or confirms, [] if none>"]}"""
