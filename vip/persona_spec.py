"""Persona spec helpers: the richer persona content in vip/data/personas.json (one format).

A patient entry in personas.json holds, besides Kartik's engine vector and voice settings:
  hexaco / cefr / behavioral_role / emotional_state   PWP-style personality (NOTICE-PWP.md)
  ice {idea, expectation, concern}   the patient's own idea, expectation and (GATED) concern
  lay_theories                       his own guesses about the cause (free: they are beliefs, not facts)
  life {routine, family, home, work, opinions, memories, weekend, improv}   non-medical biography (free)
  tangents {topics, frequency}       what he drifts to
  speech, reactions, closing         how he talks, reacts to each kind of doctor turn, what he asks at the end
  states {confused, irritated, angry}, exit {line, warning_line, angry_samples}   mood machine (vip/mood.py)
  style_samples, delivery_bands      sample lines (never verbatim) and voice notes per trust band
Every key is optional: a persona without them (e.g. a Teacher Studio one) falls back to the generic defaults
below, so nothing breaks. The medical facts never live here: they come from the case through the engine.
"""

from __future__ import annotations

from vip import prompts

# Defaults for a persona that has no reactions / states of its own.
DEFAULT_REACTIONS = {
    "explanation_benign": "Takes it gladly, in your own words, one short sentence.",
    "explanation_concerning": "Goes quiet or brushes it off; do not restate your symptoms.",
    "reassurance": "Relieved, one short sentence; do not restate your symptoms.",
    "summary": "Check it against what you already said ONLY; correct a wrong detail; add nothing new.",
    "instruction": "Ask the practical thing about it (does it hurt, how long, can I go home after).",
    "statement": "A brief acknowledgement, or a small remark about what was said; do not restate your symptoms.",
    "theory_question": "Give your own lay guess about the cause, as a guess.",
    "feelings_question": "Answer honestly in your own way; show the feeling in the wording rather than naming it.",
    "small_talk": "Answer from your life with a real, specific detail; never deflect a life question.",
    "anything_else": "Answer plainly; do not volunteer a list.",
}
DEFAULT_STATES = {
    "confused": {"behavior": "You did not follow. Short and puzzled ('Sorry, what?'). Do not answer a health question. "
                             "No tangents or life stories while you feel like this. At most two short sentences.",
                 "voice": "A beat of silence first, pitch lifts slightly."},
    "irritated": {"behavior": "Curt and cool. Answer narrowly; offer nothing extra. No tangents or life stories while you "
                              "feel like this. At most two short sentences.", "voice": "Flatter and colder, clipped."},
    "angry": {"behavior": "Cold and short, one to six words. Give nothing you have not already said. Mild swearing is fine. "
                          "No slurs, no threats. No tangents or life stories while you feel like this.",
              "voice": "Low, hard and clipped, slower, no warmth."},
}
DEFAULT_EXIT = {"line": "I'm sorry, I can't do this. I'm leaving.", "warning_line": "One more like that and I'm going.",
                "angry_samples": ["Excuse me?", "Are you serious?"]}


def spec(patient: str) -> dict:
    """The persona entry (personas.json) for a patient id; {} if unknown."""
    try:
        return prompts.persona("patients", patient)
    except KeyError:
        return {}


def reaction(patient: str, kind: str) -> str:
    return (spec(patient).get("reactions") or {}).get(kind) or DEFAULT_REACTIONS.get(kind, "")


def state_spec(patient: str, mood: str) -> dict:
    return (spec(patient).get("states") or {}).get(mood) or DEFAULT_STATES.get(mood, {})


def exit_spec(patient: str) -> dict:
    return {**DEFAULT_EXIT, **(spec(patient).get("exit") or {})}


def hexaco_to_vector(unit: dict) -> dict:
    """PWP HEXACO traits (0..1) -> the engine vector keys they correspond to. Only three fit:
    low Honesty-Humility = hides/minimises (bluff), Emotionality = anxiety, eXtraversion = verbosity.
    trust_start and theta_by_tier have no HEXACO analogue (they are tuned from stress tests); humour and
    vocabulary are separate dials."""
    return {"bluff": round(1 - unit["H"], 2), "anxiety": round(unit["E"], 2), "verbosity": round(unit["X"], 2)}


def vector_alignment(patient: str) -> dict:
    """Difference between the engine vector (Kartik's tuned numbers, kept as they are) and what the persona's
    HEXACO would suggest. Report only: the vector is not overwritten (measure first)."""
    p = spec(patient)
    unit = (p.get("hexaco") or {}).get("unit")
    if not unit:
        return {}
    want, have = hexaco_to_vector(unit), p.get("vector", {})
    return {k: round(have.get(k, 0) - v, 2) for k, v in want.items()}
