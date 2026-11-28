"""Deterministic turn validator (port of the resume pipeline's verify_generation idea). Milliseconds.

A patient reply passes when:
  - every number in it belongs to a fact that is allowed this turn or was already said, to an everyday
    (tier 1) fact, which he always knows, or to his identity (age); "no invented numbers";
  - every medical word in it appears somewhere in the case (facts, vocabulary): no foreign symptom,
    medicine or diagnosis;
  - it uses none of the jargon the persona does not understand, except to ask what it means.
Fail -> the caller regenerates once, then falls back to the pre-written phrasing.
"""

from __future__ import annotations

import re

from vip.engine import MEDICAL, numbers

IGNORE_NUMS = {"1", "2", "0.5"}  # "one thing", "a couple of", "half the time" are everyday speech


# A sentence that asks about or disowns a word may repeat it.
ASKS = re.compile(r"\?|\bwhat(?:'s| is| does| do you mean)\b|not sure what|do(?:n't| not) (?:know|understand|get)|"
                  r"no idea|\bmeans?\b", re.I)


def case_text(case: dict) -> str:
    v = case["vocabulary"]
    return " ".join([f["value"] + " " + (f.get("minimised") or "") for f in case["facts"]]
                    + v.get("understands", []) + [case.get("opening_line", "")]).lower()


def _inner_life_text(case_id: str) -> str:
    try:
        from vip import inner_life
        life = inner_life._data().get(case_id, {})
        return " ".join(i["text"] for k, _ in inner_life.SECTIONS for i in life.get(k, [])).lower()
    except Exception:  # noqa: BLE001 - optional context
        return ""


def validate(reply: str, case: dict, allowed: list[dict], said: dict | None = None) -> list[str]:
    facts = {f["id"]: f for f in case["facts"]}
    ok_nums = numbers(str(case["identity"].get("age", "")))
    for f in case["facts"]:
        if f["tier"] == 1:
            ok_nums |= numbers(f["value"])
    for a in allowed:
        ok_nums |= numbers(a["text"])
    for fid, variant in (said or {}).items():
        if fid in facts:
            ok_nums |= numbers(facts[fid]["value"] if variant == "true" else facts[fid].get("minimised") or "")
    problems = [f"number not allowed: {n}" for n in sorted(numbers(reply) - ok_nums - IGNORE_NUMS)]
    known = case_text(case)
    known += " " + _inner_life_text(case.get("id", ""))       # his feelings (e.g. tired) are part of the case
    for mm in MEDICAL.finditer(reply):
        m = mm.group(0).lower()
        before = reply.lower()[max(0, mm.start() - 25):mm.start()]
        if m in known or re.search(r"\b(no|not|never|nothing|n't|without|any)\b[\w\s,']*$", before):
            continue                                            # a plausible negative ("no dizziness") is allowed
        problems.append(f"medical term not in the case: {m}")
    sentences = re.findall(r"[^.!?]+[.!?]*", reply.lower())
    for j in case["vocabulary"]["does_not_understand"]:
        word = rf"\b{re.escape(j.lower())}\b"
        if any(re.search(word, s) and not ASKS.search(s) for s in sentences):
            problems.append(f"jargon the patient does not know: {j}")
    return problems


AGAIN = ["Like I said, it's nothing much.", "I told you, it's not a big deal.", "Same as I said, really.",
         "Hm. Not much more to it.", "Honestly? Nothing new there."]


def fallback(allowed: list[dict], already: set[str] | None = None) -> str:
    """Pre-written phrasing when the LLM keeps failing: the downplayed line, or a safe non-answer.
    Never the same canned line twice (the stress test caught the fallback repeating itself)."""
    already = already or set()
    norm = lambda x: " ".join(re.findall(r"[a-z']+", x.lower()))  # noqa: E731
    for a in allowed:
        if a["variant"] == "minimised" and norm(a["text"]) not in already:
            return a["text"]
    fresh = [x for x in AGAIN + ["Hm. I'm not sure, really."] if norm(x) not in already]
    return fresh[len(already) % len(fresh)] if fresh else "Hm."
