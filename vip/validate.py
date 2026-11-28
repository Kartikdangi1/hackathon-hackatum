"""Deterministic turn validator (port of the resume pipeline's verify_generation idea). Milliseconds.

A patient reply passes when:
  - every number in it belongs to a fact that is allowed this turn or was already said, or to his
    identity (age); "no invented numbers";
  - every medical word in it appears somewhere in the case (facts, vocabulary): no foreign symptom,
    medicine or diagnosis;
  - it uses none of the jargon the persona does not understand.
Fail -> the caller regenerates once, then falls back to the pre-written phrasing.
"""

from __future__ import annotations

import re

from vip.engine import MEDICAL, numbers

IGNORE_NUMS = {"1", "2", "0.5"}  # "one thing", "a couple of", "half the time" are everyday speech


def case_text(case: dict) -> str:
    v = case["vocabulary"]
    return " ".join([f["value"] + " " + (f.get("minimised") or "") for f in case["facts"]]
                    + v.get("understands", []) + [case.get("opening_line", "")]).lower()


def validate(reply: str, case: dict, allowed: list[dict], said: dict | None = None) -> list[str]:
    facts = {f["id"]: f for f in case["facts"]}
    ok_nums = numbers(str(case["identity"].get("age", "")))
    for a in allowed:
        ok_nums |= numbers(a["text"])
    for fid, variant in (said or {}).items():
        if fid in facts:
            ok_nums |= numbers(facts[fid]["value"] if variant == "true" else facts[fid].get("minimised") or "")
    problems = [f"number not allowed: {n}" for n in sorted(numbers(reply) - ok_nums - IGNORE_NUMS)]
    known = case_text(case)
    for m in {m.group(0).lower() for m in MEDICAL.finditer(reply)}:
        if m not in known:
            problems.append(f"medical term not in the case: {m}")
    for j in case["vocabulary"]["does_not_understand"]:
        if re.search(rf"\b{re.escape(j.lower())}\b", reply.lower()):
            problems.append(f"jargon the patient does not know: {j}")
    return problems


def fallback(allowed: list[dict]) -> str:
    """Pre-written phrasing when the LLM keeps failing: the downplayed line, or a safe non-answer."""
    for a in allowed:
        if a["variant"] == "minimised":
            return a["text"]
    return "Hm. I'm not sure, really."
