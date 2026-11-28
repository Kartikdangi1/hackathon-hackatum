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

from functools import lru_cache
import re

from vip.engine import MEDICAL, numbers

IGNORE_NUMS = {"1", "2", "0.5", "999", "112", "911"}  # everyday speech; emergency numbers


# A sentence that asks about or disowns a word may repeat it (applied to lowercased text).
ASKS = re.compile(r"\?|\bwhat(?:'s| is| does| do you mean)\b|not sure what|do(?:n't| not) (?:know|understand|get)|"
                  r"no idea|\bmeans?\b")
_NEG_RE = re.compile(r"\b(no|not|never|nothing|n't|without|any)\b[\w\s,']*$")
_SENT_RE = re.compile(r"[^.!?]+[.!?]*")
_WORD_RE = re.compile(r"[a-z']+")


@lru_cache(maxsize=256)
def _jargon_re(word: str) -> re.Pattern:
    return re.compile(rf"\b{re.escape(word)}\b")


def case_text(case: dict) -> str:
    v = case["vocabulary"]
    return " ".join([f["value"] + " " + (f.get("minimised") or "") for f in case["facts"]]
                    + v.get("understands", []) + [case.get("opening_line", "")]).lower()


@lru_cache(maxsize=8)
def _inner_life_text(case_id: str) -> str:
    try:
        from vip import inner_life
        life = inner_life._data().get(case_id, {})
        return " ".join(i["text"] for k, _ in inner_life.SECTIONS for i in life.get(k, [])).lower()
    except Exception:  # noqa: BLE001 - optional context
        return ""


def validate(reply: str, case: dict, allowed: list[dict], said: dict | None = None,
             question: str = "") -> list[str]:
    facts = {f["id"]: f for f in case["facts"]}
    ok_nums = numbers(str(case["identity"].get("age", "")))
    try:                                             # "seventy-six" parses as "6": allow the age's parts
        age = int(case["identity"].get("age"))
        ok_nums |= {str(age % 10), str(age - age % 10)}
    except (TypeError, ValueError):
        pass
    for f in case["facts"]:
        if f["tier"] == 1:
            ok_nums |= numbers(f["value"])
    for a in allowed:
        ok_nums |= numbers(a["text"])
    for fid, variant in (said or {}).items():
        if fid in facts:
            ok_nums |= numbers(facts[fid]["value"] if variant == "true" else facts[fid].get("minimised") or "")
    reply_low = (reply or "").lower()
    # A severity score is the patient's own judgement, not a case fact: "out of ten?" -> "about a four".
    # Blocking it made every patient dodge the pain score (Haiku doctor stress test, 2026-11-28).
    ok_nums |= numbers((question or "").lower())     # echoing the doctor's own number is not inventing one
    if SCALE_Q.search(question or ""):
        ok_nums |= {str(n) for n in range(11)}
    problems = [f"number not allowed: {n}" for n in sorted(numbers(reply_low) - ok_nums - IGNORE_NUMS)]
    # His feelings (e.g. tired) are part of the case; so is a word the doctor just used: "Any vomiting?"
    # -> "Threw up once" may echo it (round 11 flagged "vomit" and "sleep" answered back to the doctor).
    known = case_text(case) + " " + _inner_life_text(case.get("id", "")) + " " + (question or "").lower()
    for mm in MEDICAL.finditer(reply_low):
        m = mm.group(0)
        before = reply_low[max(0, mm.start() - 25):mm.start()]
        if m in known or _NEG_RE.search(before):
            continue                                            # a plausible negative ("no dizziness") is allowed
        problems.append(f"medical term not in the case: {m}")
    jargon_list = case["vocabulary"]["does_not_understand"]
    if jargon_list:
        sentences = None
        for j in jargon_list:
            j_low = j.lower()
            if j_low not in reply_low:
                continue
            if sentences is None:
                sentences = _SENT_RE.findall(reply_low)
            pat = _jargon_re(j_low)
            if any(pat.search(s) and not ASKS.search(s) for s in sentences):
                problems.append(f"jargon the patient does not know: {j}")
    return problems


# Safe non-answers. None may claim an earlier statement ("I told you", "like I said"): when nothing was said,
# the patient invents a past (Haiku doctor stress test, 2026-11-28).
AGAIN = ["Hm. Hard to say, really.", "I'm not sure how to put it.", "Sorry, let me think about that.",
         "Not sure, honestly.", "Hm. I couldn't tell you exactly."]
SCALE_Q = re.compile(r"(?i)\b(scale|out of (ten|10)|(0|1|one|zero) to (10|ten)|rate (it|the|your))\b")


def fallback(allowed: list[dict], already: set[str] | None = None) -> str:
    """Pre-written phrasing when the LLM keeps failing: the downplayed line, or a safe non-answer.
    Never the same canned line twice (the stress test caught the fallback repeating itself)."""
    already = already or set()
    fill = {"uh", "um", "umm", "er", "erm", "hmm", "hm", "well", "oh"}

    def norm(x: str) -> str:                 # same key as engine_api._core: leading fillers ignored
        w = _WORD_RE.findall(x.lower())
        while w and w[0] in fill:
            w.pop(0)
        return " ".join(w)
    for a in allowed:
        if a["variant"] == "minimised" and norm(a["text"]) not in already:
            return a["text"]
    fresh = [x for x in AGAIN if norm(x) not in already]
    return fresh[len(already) % len(fresh)] if fresh else "Hm."
