"""Student-facing labels for case facts: a neutral topic only, never a value.

The case file's `topic` strings are written for the engine and sometimes carry the answer ("smoking (20/day for 30 years)",
"hidden fear (father died at 58 & licence)"). The browser must only ever receive these labels."""
from __future__ import annotations

import re

_PAREN = re.compile(r"\s*\([^)]*\)")
_RULES = [
    (re.compile(r"^radiation"), "where the pain goes"),
    (re.compile(r"hidden (fear|worr)", re.I), None),          # handled below: family history or "hidden worry"
]


def public_label(fact: dict) -> str:
    t = _PAREN.sub("", fact.get("topic", "")).strip()
    low = t.lower()
    if low.startswith("radiation"):
        return "where the pain goes"
    if "family" in low:
        return "family history"
    if re.search(r"hidden (fear|worr)|ideas, concerns", low) or (fact.get("tier") == 3 and "fear" in low):
        return "hidden worry"
    t = re.sub(r"\s*/\s*hidden fear", "", t, flags=re.I)
    t = re.sub(r"\d+", "", t).strip(" ,&/-")
    return t or "topic"
