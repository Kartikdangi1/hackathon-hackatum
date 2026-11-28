"""Lean persona helpers. A patient in personas.json is a CHARACTER, not a rulebook (reference: Samarth's personas_lean.json):

  who_they_are, a_normal_day, stories, opinions_and_contradictions, own_theory, health_literacy   specifics: names, places, routines
  what_drives_them {wants, afraid_of, will_ask, hopes_doctor_wont, why_they_hold_back}            motives, not rules
  sample_lines (4-6), how_they_react (one line: kindness vs pressure), style, disclosure          examples, never copied verbatim
  exit {line, warning_line}, delivery_bands, voice*, vector, hexaco, cefr                          engine / voice settings

At most 4 SHARED rules (personas.json "shared_rules") apply to every patient. Everything that must never fail lives in code: the fact
gate + case-facts note (vip/engine.py), the mood machine + walk-out (vip/mood.py), the validator + regeneration (vip/validate.py,
engine_api), the banned-phrase post-check, the said ledger. check_lean() enforces the format and runs the leak test (no case medical
value in persona text); the generator of new patients must pass it.
"""

from __future__ import annotations

import re

from vip import prompts

LEAN_KEYS = ("who_they_are", "a_normal_day", "stories", "opinions_and_contradictions", "own_theory", "health_literacy",
             "what_drives_them", "sample_lines", "how_they_react", "style", "disclosure")
DRIVES_KEYS = ("wants", "afraid_of", "will_ask", "hopes_doctor_wont", "why_they_hold_back")
DEFAULT_EXIT = {"line": "I'm sorry, I can't do this. I'm leaving.", "warning_line": "One more like that and I'm going."}
# Rule-pile phrases that do not belong in persona text (they belong in code): sentence caps, tier language, ids.
RULE_PILE = re.compile(r"\bat most\b|\bno more than\b|\btier\b|\bsentences?\b|\bwords?\b.{0,12}\b(max|limit|cap)\b|\byou (must|shall)\b|\[[a-z_]+\]", re.I)


def spec(patient: str) -> dict:
    """The persona entry (personas.json) for a patient id; {} if unknown."""
    try:
        return prompts.persona("patients", patient)
    except KeyError:
        return {}


def shared_rules() -> list[str]:
    return list(prompts.personas().get("shared_rules", []))


def exit_spec(patient: str) -> dict:
    return {**DEFAULT_EXIT, **(spec(patient).get("exit") or {})}


def will_ask(patient: str) -> list[str]:
    return list((spec(patient).get("what_drives_them") or {}).get("will_ask", []))


def levels_to_unit(levels: dict) -> dict:
    """PWP levels 1-3 -> the trait as 0..1. H and C: level 1 = high (honest/exact), 3 = low; E, X, A, O: higher level = more."""
    flip = {"H", "C"}
    return {k: {1: 0.85, 2: 0.5, 3: 0.15}[v] if k in flip else {1: 0.15, 2: 0.5, 3: 0.85}[v] for k, v in levels.items()}


def hexaco_to_vector(unit: dict) -> dict:
    """PWP HEXACO traits (0..1) -> the engine vector keys they correspond to. Only three fit: low Honesty-Humility = hides/minimises
    (bluff), Emotionality = anxiety, eXtraversion = verbosity. trust_start and theta_by_tier have no HEXACO analogue."""
    return {"bluff": round(1 - unit["H"], 2), "anxiety": round(unit["E"], 2), "verbosity": round(unit["X"], 2)}


def vector_alignment(patient: str) -> dict:
    """Difference between the engine vector and what the persona's HEXACO levels would suggest (report only)."""
    p = spec(patient)
    levels = (p.get("hexaco") or {}).get("levels")
    if not levels:
        return {}
    want, have = hexaco_to_vector(levels_to_unit(levels)), p.get("vector", {})
    return {k: round(have.get(k, 0) - v, 2) for k, v in want.items()}


def persona_text(p: dict) -> str:
    """Everything in a persona entry that reaches the prompt (for the leak test and the token count)."""
    parts = [str(p.get(k, "")) for k in LEAN_KEYS if not isinstance(p.get(k), (dict, list))]
    parts += [x for k in ("stories", "opinions_and_contradictions", "sample_lines") for x in p.get(k, [])]
    d = p.get("what_drives_them") or {}
    parts += [str(v) if not isinstance(v, list) else " ".join(v) for v in d.values()]
    return "\n".join(parts)


def leak_terms(case: dict) -> list[str]:
    """What must not appear in persona text: the case's hidden-fact give-away words (except the worry's own motive words, which
    a character legitimately has), distinctive numbers and drug names from every medical value."""
    terms = []
    for f in case["facts"]:
        if f["tier"] >= 2 and "ice" not in f["id"]:
            terms += [t for t in f.get("leak_terms", ())]
    nums, drugs = set(), set()
    age = str(case.get("identity", {}).get("age", ""))
    for f in case["facts"]:
        if f["tier"] >= 2:
            nums |= set(re.findall(r"\b\d{2,4}\b", f.get("value", "")))
            drugs |= set(re.findall(r"\b[A-Za-z]{5,}(?:pril|ide|ine|ol|ate|one)\b", f.get("value", "")))
    return sorted(set(terms) | (nums - {age}) | {d.lower() for d in drugs})


def check_lean(p: dict, case: dict | None = None) -> list[str]:
    """Problems with a persona entry: missing lean keys, a rule pile in the text, sample-line count, case values in the text."""
    bad = [f"missing {k}" for k in LEAN_KEYS if not p.get(k)]
    d = p.get("what_drives_them") or {}
    bad += [f"what_drives_them.{k} missing" for k in DRIVES_KEYS if not d.get(k)]
    if not 4 <= len(p.get("sample_lines", [])) <= 6:
        bad.append("sample_lines must have 4 to 6 lines")
    text = persona_text(p)
    m = RULE_PILE.search(text)
    if m:
        bad.append(f"rule-pile phrase in persona text: {m.group(0)!r}")
    if case is not None:
        low = " " + re.sub(r"[^a-z0-9' ]", " ", text.lower()) + " "
        numbers = set(re.findall(r"(?<![\d:.])\d{2,4}(?![\d:])", text))          # "4:30" is a time, not a case number
        for t in leak_terms(case):
            if (t in numbers) if t.isdigit() else (f" {t.lower()} " in low):
                bad.append(f"case value in persona text: {t!r}")
    return bad
