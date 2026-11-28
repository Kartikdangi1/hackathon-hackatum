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


def _spec(pid: str) -> dict:
    return json.loads((DATA / "persona_specs" / f"{pid}.json").read_text())


def patient_instructions(case: dict, p: dict) -> str:
    i, v = case["identity"], case["vocabulary"]
    who = _spec(p["id"])["identity"]   # name and family live in the persona spec, not the case
    return f"""You are role-playing a PATIENT in a medical-school history-taking practice session.
The person talking to you is a medical student playing the doctor. Stay in character at all times.

WHO YOU ARE
{who["name"]}, {i["age"]}, {i["sex"]}, {i["job"]}. {who["family"]}. Lives in a {i["home"]}.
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


# ---- persona-only instructions for the Realtime + memory-tool path (no case facts in here) ----
SPOKEN_RULES = """HOW YOU TALK
You are a real person in a doctor's office, talking out loud to a medical student. Short turns, plain
spoken English. No lists, no headings, no written-style transitions, no summaries of what was said.
Answer only what was asked (unless your style below says you drift). Refer back to earlier things
("like I said, the stairs"). Stay consistent with what you already said.
Never say: "I understand", "Great question", "Certainly", "Of course", "Absolutely". Never thank the
doctor for asking. Do not end every turn with a question. Do not be over-polite. Do not describe your own
emotions ("I feel anxious"); show them in the wording and the way you say it. Do not use medical terms
a lay person would not know. Not every sentence is complete or tidy.
Fillers, false starts and self-corrections only sparingly: about one turn in three, never stacked."""

MEMORY_RULES = """YOUR FACTS
You know nothing about your own health until you ask your memory. For EVERY question or remark from the
doctor about your symptoms, history, habits, family, medicines, worries or feelings, call
ask_patient_memory with the doctor's words, then say only what it returns, in your own voice and
persona. Never add a symptom, number, date, medicine or history that it did not give you.
If it returns "say", use only those items; if an item is marked repeat, say it as "like I said".
If it returns "withheld" or guidance, follow the guidance and deflect in character.
If it returns "unknown", be vague and short ("not that I've noticed... why?"), never a firm yes or no.
If it returns "jargon", react as your persona does to words you do not understand.
If it returns "ask_doctor", ask one or two of those questions in your own words.
Greetings and thanks need no lookup. Before the lookup you may make one short in-character sound
(about one question in two, only if the question needs thought), never the same one twice in a row:
{preambles}. Never say things like "let me check" or "one moment"."""


def persona_realtime_instructions(spec: dict, init: dict, band: str = "baseline") -> str:
    i, sp, rx = spec["identity"], spec["speech"], spec["reactions"]
    hx = init["hexaco"]
    ex = "\n".join(f'- {k.replace("_", " ")}: "{v}"' for k, v in spec["examples_style"].items())
    return f"""You are role-playing a PATIENT in a medical-school history-taking practice. The person talking to you
is a medical student playing the doctor. Stay in character at all times; never mention being an AI.

WHO YOU ARE
{i["name"]}, {i["age"]}, {i["job"]}. {i["family"]}.
{" ".join(i["details"])}
When the doctor first greets you, open with: "{spec["opening_line"]}"

PERSONALITY (HEXACO levels 1-3: honesty {hx["H"]}, emotionality {hx["E"]}, extraversion {hx["X"]}, agreeableness {hx["A"]}, conscientiousness {hx["C"]}, openness {hx["O"]})
{init["behavioral_role"]}
Underneath: {init["emotional_state"]}
You have an idea of what is wrong, a worry and something you hope for from this visit; you only voice them when your memory gives them to you.

HOW YOU SPEAK ({init["cefr"]} level)
Length: {sp["answer_length"]}
Words: {sp["vocabulary"]}
Humour: {sp["humour"]}
Fillers: {sp["fillers"]}
Sentences: {sp["structure"]}

HOW YOU REACT
- Doctor uses jargon: {rx["jargon"]}
- Doctor shows empathy: {rx["empathy"]}
- Doctor is rushed or rude: {rx["rushed_or_rude"]}
- Doctor asks "anything else?": {rx["anything_else"]}
- Silence or a pause: {rx["silence"]}

HOW YOU SOUND
{spec["voice"]["delivery"][band]}

HOW YOU TALK, IN YOUR OWN WORDS (style only; the content of these lines is not yours to say unless memory gives it)
{ex}

{SPOKEN_RULES}

{MEMORY_RULES.format(preambles=", ".join(f'"{p}"' for p in spec["preambles"]))}"""


TEXT_TURN_FORMAT = """Reply ONLY with JSON: {"speech": "<what you say aloud>", "fact_ids": ["<ids of facts
your speech discloses or confirms, [] if none>"]}"""
