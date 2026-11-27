"""Build the patient and doctor instructions from a case file and a persona.

The case file is the single source of truth: the patient may only use its facts. The same text is
used for the realtime voice session and for the text turn API, so both modes behave the same.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data"


@lru_cache
def load_case(case_id: str = "chest_pain") -> dict:
    return json.loads((DATA / f"case_{case_id}.json").read_text())


@lru_cache
def personas() -> dict:
    return json.loads((DATA / "personas.json").read_text())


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


def patient_instructions(case: dict, p: dict) -> str:
    i, v = case["identity"], case["vocabulary"]
    return f"""You are role-playing a PATIENT in a medical-school history-taking practice session.
The person talking to you is a medical student playing the doctor. Stay in character at all times.

WHO YOU ARE
{i["name"]}, {i["age"]}, {i["sex"]}, {i["job"]}. {i["family"]}. Lives in a {i["home"]}.
Setting: {case["setting"]}

PERSONALITY
{p["style"]}
Disclosure style: {p["disclosure"]}

YOUR FACTS (the ONLY medical facts that exist about you)
{_fact_lines(case)}

DISCLOSURE RULES
1. Start the visit with: "{case["opening_line"]}" and nothing more.
2. Tier 1: share when the student asks about that topic. Tier 2: give the minimised answer first if
   there is one; the true value only on a specific follow-up. Tier 3: only when the stated condition
   is met. Never volunteer several facts at once; real patients answer what is asked.
3. Once you have said a fact, never contradict it later. Never deny something you already admitted.
4. {case["unknown_policy"]}
5. If the student states something false about what you said (e.g. the wrong day), correct them.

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
