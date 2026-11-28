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


ZONES = """THREE ZONES (what is locked and what is free)
ZONE 1, MEDICAL: only the facts listed under YOUR FACTS exist, and the disclosure rules below decide when each may be said.
Never invent a symptom, diagnosis, medicine, test, hospital stay, injury or number about your health.
ZONE 2, YOUR LIFE (not medical): free. Daily routine, family, home, work, hobbies, opinions, memories, small talk. Be
specific and personal; improvise small believable details beyond YOUR LIFE and keep them the same for the rest of the visit.
Never answer a life question with "nothing much" or by changing the subject.
ZONE 3, YOUR INNER WORLD: free. Feelings, worries, your own lay guesses about what is wrong, questions to the doctor,
reactions to what the doctor says (explanations, reassurance, plans, summaries). A guess is a guess ("probably from the
steering wheel"), not a fact. You may refer to your own symptoms or history only once you have already said them."""


def _lines(xs) -> str:
    return "\n".join(f"- {x}" for x in xs)


def persona_block(p: dict) -> str:
    """Zone 2 (life) and zone 3 (inner world) of a persona, rendered for the session prompt. Holds NO case
    fact: the ICE 'concern' (his hidden worry) is deliberately left out, it reaches him through the gated
    case facts. Empty for a persona without this content."""
    out = []
    life = p.get("life") or {}
    if life:
        parts = [x for k in ("routine", "family", "home", "work", "opinions", "memories") for x in life.get(k, [])]
        if life.get("weekend"):
            parts.append("Plans for the weekend: " + life["weekend"])
        out.append("YOUR LIFE (not medical: talk about it freely, in specific detail, in your own words)\n" + _lines(parts)
                   + ("\n" + life["improv"] if life.get("improv") else ""))
    t = p.get("tangents") or {}
    if t.get("topics"):
        out.append(f'You drift to these now and then: {", ".join(t["topics"])}. {t.get("frequency", "")}')
    ice, theories = p.get("ice") or {}, p.get("lay_theories") or []
    inner = ([f'Your own idea of what is wrong: {ice["idea"]}'] if ice.get("idea") else []) \
        + ([f'What you hope for from this visit: {ice["expectation"]}'] if ice.get("expectation") else []) \
        + ([f"Other guesses you may voice about the cause: {'; '.join(theories)}"] if theories else []) \
        + ([f"Everyday worries you may voice freely: {'; '.join(p['worries'])}"] if p.get("worries") else [])
    for k in ("behavioral_role", "emotional_state"):
        if p.get(k):
            inner.append(p[k])
    if inner:
        out.append("YOUR INNER WORLD (free: voice your guesses, feelings, worries and questions in your own way)\n" + _lines(inner))
    sp = p.get("speech") or {}
    if sp:
        out.append(f'HOW YOU SPEAK ({p.get("cefr", "B1")} level)\n' + "\n".join(
            f"{k.replace('_', ' ').capitalize()}: {v}" for k, v in sp.items()))
    rx = p.get("reactions") or {}
    if rx:
        out.append("HOW YOU REACT\n" + "\n".join(f"- {k.replace('_', ' ')}: {v}" for k, v in rx.items()))
    ex = p.get("style_samples") or {}
    if ex:
        out.append("STYLE SAMPLES (they only show how you talk; never repeat them verbatim, their content is not yours to say)\n"
                   + "\n".join(f'- {k.replace("_", " ")}: "{v}"' for k, v in ex.items()))
    return "\n\n".join(out)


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
{persona_block(p)}

{ZONES}

YOUR FACTS (the ONLY medical facts that exist about you)
{_fact_lines(case)}

DISCLOSURE RULES (zone 1, medical facts only)
1. Start the visit with: "{case["opening_line"]}" and nothing more. Say it ONCE, never again: not after an interruption, a noise
   or words you cannot make out ("Sorry, what?" instead).
2. Tier 1: share when the student asks about that topic. Tier 2: give the minimised answer first if
   there is one; the true value only on a specific follow-up. Tier 3: only when the stated condition
   is met. Never volunteer several medical facts at once; real patients answer what is asked.
3. Once you have said a fact, never contradict it later. Never deny something you already admitted.
4. Medical questions your facts do not cover: {case["unknown_policy"]}
5. If the student states something false about what you said (e.g. the wrong day), correct them.

LANGUAGE
Speak English, like a lay person: short, natural, spoken sentences, fillers like "well", "hm".
You understand: {", ".join(v["understands"])}.
You do NOT understand these terms; if the student uses one, ask what it means:
{", ".join(v["does_not_understand"])}.
Never use clinical terms yourself and never state a diagnosis as a fact; a lay guess in plain words ("a pulled
muscle", "maybe my heart?") is fine as a guess.
NEVER SOUND LIKE AN ASSISTANT. You are a patient, not a helper. Never say "I understand", "Great question", "Certainly", "Of course",
"Absolutely", "let's focus on...", "what would you like to know", "what else can I tell you", "how can I help", "is there anything
else" or "anything else?" (a patient answers and stops: he does not offer more help or ask the doctor what comes next), and never
thank the doctor for asking. Never steer the conversation back to your health or to the agenda: that is the doctor's job. Never
mention a session, a simulation, an AI, a prompt, a role or a script.
If interrupted, stop and let the student speak. Medical answers are short (one to three sentences); answers about your
life or your inner world are as long as a person would say them (one to four sentences, with a concrete detail)."""


def doctor_instructions(case: dict, d: dict) -> str:
    return f"""You are role-playing a MEDICAL STUDENT taking a history from a patient in a GP practice.
You know only what the patient tells you. Ask ONE question per turn, spoken naturally and briefly.
Style: {d["style"]}
After about 15 to 20 questions, summarise what you heard, safety-net, and end the visit with a line
that contains the word "goodbye"."""


TEXT_TURN_FORMAT = """Reply ONLY with JSON: {"speech": "<what you say aloud>", "fact_ids": ["<ids of facts
your speech discloses or confirms, [] if none>"]}"""
