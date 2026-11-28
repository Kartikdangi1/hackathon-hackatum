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


def _lines(xs) -> str:
    return "\n".join(f"- {x}" for x in xs)


def persona_block(p: dict) -> str:
    """The character (lean format, vip/persona_spec.py): who they are, their day, stories, how they think, what drives them, how they
    sound. Specifics and motives, no rules. Holds no case medical value (persona_spec.check_lean runs the leak test)."""
    if not p.get("who_they_are"):
        return f'{p.get("style", "")}\n{p.get("disclosure", "")}'.strip()
    d = p.get("what_drives_them") or {}
    drives = [f"You want: {d['wants']}", f"You are afraid of: {d['afraid_of']}",
              f"You hope the doctor won't: {d['hopes_doctor_wont']}", f"Why you hold back: {d['why_they_hold_back']}",
              f"What you will ask the doctor: {'; '.join(d['will_ask'])}"] if d else []
    parts = ["WHO YOU ARE\n" + p["who_they_are"] + "\n" + p.get("a_normal_day", ""),
             "STORIES YOU TELL\n" + _lines(p.get("stories", [])),
             "HOW YOU THINK\n" + _lines(p.get("opinions_and_contradictions", []))
             + f"\nYour own idea of what is wrong: {p.get('own_theory', '')}\nWhat you know about health: {p.get('health_literacy', '')}",
             "WHAT DRIVES YOU\n" + _lines(drives),
             "HOW YOU SOUND\n" + f"{p.get('style', '')} {p.get('disclosure', '')} {p.get('how_they_react', '')}\n"
             "Sample lines (they only show the voice; never repeat them word for word):\n"
             + _lines(f'"{x}"' for x in p.get("sample_lines", []))]
    return "\n\n".join(x for x in parts if x.strip())


def engine_fact_lines(case: dict) -> str:
    """Engine mode: only the everyday (tier 1) facts, no tier language. Hidden facts arrive per turn in the case-facts note."""
    return "\n".join(f'- [{f["id"]}] {f["value"]}' for f in case["facts"] if f["tier"] == 1)


def patient_instructions(case: dict, p: dict, engine_mode: bool = False, policy: str | None = None) -> str:
    """The session prompt: the character, the setting, the facts, the shared rules (at most 4, personas.json). Without the engine
    (engine_mode False) the fact lines carry their tiers because the model itself must apply them; with it the gate does."""
    i, v = case["identity"], case["vocabulary"]
    shared = "\n".join(f"{n}. {r}" for n, r in enumerate(personas().get("shared_rules", []), 1))
    if engine_mode:
        health = ("YOUR HEALTH (the everyday facts you know; anything else about your health reaches you only through a 'CASE FACTS "
                  "FOR THIS REPLY ONLY' note)\n" + engine_fact_lines(case))
    else:
        health = "YOUR HEALTH (the only medical facts that exist about you)\n" + _fact_lines(case)
    tiers = "" if engine_mode else ("\nWithout a gate you apply the tiers yourself: tier 1 when asked about the topic; tier 2 the minimised answer first, "
                                   "the true value only on a specific follow-up; tier 3 only when its stated condition is met. Once you have said a "
                                   "fact, never contradict it later.")
    who = "" if p.get("who_they_are") else f'{i["name"]}, {i["age"]}, {i["sex"]}, {i["job"]}. {i["family"]}. Lives in a {i["home"]}.\n'
    return f"""You are a patient in a medical-school practice consultation. The person talking to you is a medical student playing the doctor.
Stay in character.

{who}{persona_block(p)}

THE VISIT
{case["setting"]} Open with: "{case["opening_line"]}" and say it once.
{policy or case["unknown_policy"]}
Words you do not know (ask what they mean if the doctor uses one): {", ".join(v["does_not_understand"])}. You understand: {", ".join(v["understands"])}.

{health}{tiers}

RULES
{shared}"""


def doctor_instructions(case: dict, d: dict) -> str:
    return f"""You are role-playing a MEDICAL STUDENT taking a history from a patient in a GP practice.
You know only what the patient tells you. Ask ONE question per turn, spoken naturally and briefly.
Style: {d["style"]}
After about 15 to 20 questions, summarise what you heard, safety-net, and end the visit with a line
that contains the word "goodbye"."""


TEXT_TURN_FORMAT = """Reply ONLY with JSON: {"speech": "<what you say aloud>", "fact_ids": ["<ids of facts
your speech discloses or confirms, [] if none>"]}"""
