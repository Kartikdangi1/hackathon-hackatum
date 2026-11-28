"""Leak check: what the model (or a student's browser) must not be able to read before a hidden fact is earned.

A hidden (tier 2/3) fact's value is what the doctor has to earn. Its *distinctive tokens* are the words and
numbers of the value that are not already public somewhere else in the case (tier-1 facts, identity, opening
line, vocabulary, the downplayed or cover wording of that fact itself). If one of them shows up in a session
prompt, a per-turn note for a withheld fact, a topic label or a student-facing response, the gate is bypassed.

Used by tests/test_leaks.py, by engine.lint_case (topic labels) and by the persona text checks.
"""

from __future__ import annotations

import re

_WORD = re.compile(r"[a-z0-9][a-z0-9'.-]*")
STOP = frozenset("""
a about after again all also an and any are as at be been before being but by can could did do does doing done each
even ever every for from get gets got had has have having he her here hers herself him himself his how i if in into
is it its itself just like made make many may me might more most much must my myself no nor not now of off often on
once one only or other our out over own same she should so some still such than that the their them then there these
they this those though through to too two under up us very was we were what when where which while who why will with
would you your yours yourself will not too say says said tell told ask asked asks first last time times day days week
weeks month months year years ago back down way thing things really actually probably sometimes mostly usually
""".split())


def _words(text: str) -> set[str]:
    out = set()
    for w in _WORD.findall((text or "").lower()):
        w = w.strip(".-'")
        if w and w not in STOP and (len(w) >= 3 or w.isdigit()):
            out.add(w)
    return out


def _stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def public_words(case: dict) -> set[str]:
    """Words the model may say or know before anything is earned."""
    ident = case.get("identity", {})
    parts = [str(v) for v in ident.values()] + [case.get("opening_line", ""), case.get("setting", ""),
                                                  case.get("title", "")]
    parts += case.get("vocabulary", {}).get("understands", [])
    mr = case.get("medical_record") or {}
    for v in mr.values():
        parts.append(" ".join(v) if isinstance(v, list) else (" ".join(map(str, v.values())) if isinstance(v, dict) else str(v)))
    for f in case.get("facts", []):
        if f.get("tier") == 1:
            parts.append(f.get("value", ""))
    return _words(" ".join(parts))


def hidden_tokens(case: dict, fact: dict) -> set[str]:
    """Distinctive tokens of one hidden fact's value."""
    own_ok = _words(" ".join([fact.get("minimised", ""), fact.get("cover", ""), fact.get("private", "")]))
    pub = public_words(case)
    ok = {_stem(w) for w in own_ok | pub}
    return {w for w in _words(fact.get("value", "")) if _stem(w) not in ok}


def tokens_in(text: str, tokens: set[str]) -> list[str]:
    low = (text or "").lower()
    found = []
    for t in sorted(tokens):
        if re.search(rf"(?<![a-z0-9]){re.escape(t)}", low):
            found.append(t)
    return found


def terms(case: dict, fact: dict, strict: bool = False) -> set[str]:
    """Curated `leak_terms` of the fact (decisive phrases of its hidden content). Strict channels, where only
    code-written text appears (topic labels, per-turn notes, student-facing responses), add the automatic
    distinctive tokens too. Persona prose is checked with the curated terms only: it legitimately shares many
    ordinary words with the case (a wife, a shift, a flat)."""
    t = {x.lower() for x in fact.get("leak_terms", [])}
    if strict or not t:
        t |= {w for w in hidden_tokens(case, fact) if len(w) >= 4 or w.isdigit()}
    return t


def leaks(case: dict, text: str, only_ids: set[str] | None = None, strict: bool = False) -> list[tuple[str, str]]:
    """(fact id, term) for every hidden-content term of a (still hidden) fact found in text."""
    out = []
    for f in case.get("facts", []):
        if f.get("tier", 1) < 2 or (only_ids is not None and f["id"] not in only_ids):
            continue
        out += [(f["id"], t) for t in tokens_in(text, terms(case, f, strict))]
    return out
