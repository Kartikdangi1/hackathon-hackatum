"""Deterministic turn validator (port of the resume pipeline's verify_generation idea). Milliseconds.

A patient reply passes when (ZONE 1 only: the validator never judges his life or his inner world):
  - every number in a MEDICAL sentence (one that mentions a medical word or a case-fact topic) belongs to a fact that
    is allowed this turn or was already said, to an everyday (tier 1) fact, which he always knows, or to his identity
    (age); "no invented numbers". Numbers in life sentences ("married 31 years", "ten stops") are free;
  - every medical word in it appears somewhere in the case (facts, vocabulary): no foreign symptom, medicine or
    diagnosis. Two loosenings: a diagnosis-like word inside a hedged guess or worry ("maybe it's a virus", "I'm scared
    it's cancer") is a lay theory, not a claim; and life-ambiguous words ("sleep", "period", "weight") are free when
    the doctor did not ask a health question;
  - it uses none of the jargon the persona does not understand, except to ask what it means.
Fail -> the caller regenerates once, then repairs (drops the offending sentences, keeps the rest), and only then falls
back to the pre-written phrasing.
"""

from __future__ import annotations

from functools import lru_cache
import re

from vip import acts
from vip.engine import MEDICAL, numbers

IGNORE_NUMS = {"1", "2", "0.5"}  # "one thing", "a couple of", "half the time" are everyday speech


# A sentence that asks about or disowns a word may repeat it (applied to lowercased text).
ASKS = re.compile(r"\?|\bwhat(?:'s| is| does| do you mean)\b|not sure what|do(?:n't| not) (?:know|understand|get)|"
                  r"no idea|\bmeans?\b")
_NEG_RE = re.compile(r"\b(no|not|never|nothing|n't|without|any)\b[\w\s,']*$")
_SENT_RE = re.compile(r"[^.!?]+[.!?]*")
_WORD_RE = re.compile(r"[a-z']+")


# Zone-3 loosening: diagnosis-like words may appear in a hedged guess or worry; ambiguous everyday words are free in life talk.
THEORY_OK = {"cancer", "stroke", "infection", "virus", "diabetes", "asthma", "seizure", "anxiety", "depress", "allerg"}
LIFE_AMBIGUOUS = {"sleep", "tired", "weak", "weight", "period", "mood", "appetite"}
HEDGE = re.compile(r"\b(maybe|perhaps|probably|i think|i reckon|i guess|i suppose|could be|might be|worried|worry|afraid|"
                   r"scared|wonder|what if|fear|suspect|hope it'?s not|in case)\b")


@lru_cache(maxsize=32)
def _topic_re(case_key: str, stems: tuple) -> re.Pattern:
    """Case-fact topics (strong concept stems): a sentence naming one is a medical sentence even without a MEDICAL word."""
    return re.compile(r"(?<![a-z])(?:" + "|".join(re.escape(x) for x in stems) + ")") if stems else re.compile(r"(?!x)x")


def _case_topics(case: dict) -> re.Pattern:
    """Strong concept stems of the HIDDEN (tier 2/3) facts only: the numbers worth protecting live there (tier 1 numbers are
    always allowed), and generic stems of everyday facts ("minutes", "when", "often") must not turn life talk into medical."""
    stems = tuple(sorted({c.lstrip("~").lower() for f in case["facts"] if f["tier"] >= 2
                          for c in f.get("concepts", ()) if not c.startswith("~")}))
    return _topic_re(str(case.get("id", "")) + str(len(stems)), stems)


@lru_cache(maxsize=256)
def _term_re(term: str) -> re.Pattern:
    return re.compile(r"(?<![a-z])" + re.escape(term.lower()) + r"(?![a-z])")


def hidden_reveals(reply_low: str, case: dict, allowed: list[dict], said: dict | None, question: str) -> list[str]:
    """Hidden facts the reply gives away although the doctor has not earned them (zone 1). Each fact may list `leak_terms` in the
    case file: distinctive words of its TRUE content. A term the doctor just used himself does not count."""
    earned = {a["id"] for a in allowed if a["variant"] == "true"} | {k for k, v in (said or {}).items() if v == "true"}
    q = (question or "").lower()
    out = []
    for f in case["facts"]:
        if f["id"] in earned:
            continue
        for t in f.get("leak_terms", ()):
            if _term_re(t).search(reply_low) and not _term_re(t).search(q):
                out.append(f'reveals a hidden fact that was not earned: {f["id"]} ("{t}")')
                break
    return out


# Assistant-speak a patient never says (code, not prompt: a lean persona prompt carries no "never say" list).
ASSISTANT = re.compile(r"\b(great question|certainly|absolutely|of course|how can i help|how may i assist|what (do|would) you (need|want|like) to"
                       r" (ask|know)|what else can i (tell|help)|is there anything else|anything else\?|let.s (focus|keep this|stick to)|"
                       r"i understand (that|your|how|why|what you)|as an ai|language model|system prompt|simulation|role-?play)\b|\bAI\b", re.I)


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


NO_RESTATE_KINDS = {"explanation", "reassurance", "instruction", "statement"}


def _complaint_words(case: dict) -> set[str]:
    f = next((x for x in case["facts"] if x["id"].startswith("cc_")), case["facts"][0])
    return {w for w in re.findall(r"[a-z]{5,}", f["value"].lower())} - {"about", "since", "which", "there", "after", "worse", "started"}


def validate(reply: str, case: dict, allowed: list[dict], said: dict | None = None,
             question: str = "", zone: str | None = None, kind: str | None = None) -> list[str]:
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
    topics = _case_topics(case)
    problems = []
    # Numbers: only in medical sentences, or in any sentence when the doctor asked a medical question ("Twenty a day." answers
    # "Do you smoke?"): zone 1. "Married 31 years" or "ten stops" in life talk are free.
    q_low = (question or "").lower()
    if zone is not None:                    # the engine's own verdict on this turn
        health_q = zone == "medical"
    else:
        health_q = bool(not q_low.strip() or MEDICAL.search(q_low) or acts.is_health_question(question) or topics.search(q_low))
    bad_nums = set()
    for sent in _SENT_RE.findall(reply_low):
        if health_q or MEDICAL.search(sent) or topics.search(sent):
            bad_nums |= numbers(sent) - ok_nums - IGNORE_NUMS
    problems += [f"number not allowed: {n}" for n in sorted(bad_nums)]
    # His feelings (e.g. tired) are part of the case; so is a word the doctor just used: "Any vomiting?"
    # -> "Threw up once" may echo it (round 11 flagged "vomit" and "sleep" answered back to the doctor).
    known = case_text(case) + " " + _inner_life_text(case.get("id", "")) + " " + (question or "").lower()
    spans = [(m.start(), m.end()) for m in _SENT_RE.finditer(reply_low)]
    for mm in MEDICAL.finditer(reply_low):
        m = mm.group(0)
        before = reply_low[max(0, mm.start() - 25):mm.start()]
        if m in known or _NEG_RE.search(before):
            continue                                            # a plausible negative ("no dizziness") is allowed
        sent = next((reply_low[a:b] for a, b in spans if a <= mm.start() < b), reply_low)
        if m in THEORY_OK and HEDGE.search(sent):
            continue                                            # zone 3: a lay theory or worry, phrased as a guess
        if m in LIFE_AMBIGUOUS and not health_q:
            continue                                            # zone 2: "I sleep in the armchair" in life talk
        problems.append(f"medical term not in the case: {m}")
    problems += hidden_reveals(reply_low, case, allowed, said, question)
    if zone == "reaction" and kind in NO_RESTATE_KINDS and len(_complaint_words(case) & set(re.findall(r"[a-z]{5,}", reply_low))) >= 3:
        problems.append("restates the main complaint in reaction to a remark: react to what was said instead")
    am = ASSISTANT.search(reply or "")
    if am:
        problems.append(f"assistant-style phrase: {am.group(0)!r}")
    for f in case["facts"]:      # a patient may play a fact down, never deny it ("it doesn't spread anywhere")
        for t in f.get("deny_terms", ()):
            if _term_re(t).search(reply_low) and not _term_re(t).search((question or "").lower()):
                problems.append(f'denies a fact he must not deny: {f["id"]} ("{t}")'); break
    if zone == "life":
        # A cover line ("Family... that's a story for another day.") answers a question about a hidden topic. On an everyday-life
        # question it is a deflection: ask again.
        rn = acts.normalized(reply_low)
        for f in case["facts"]:
            cover = acts.normalized(f.get("cover") or f.get("minimised") or "")
            if f["tier"] >= 2 and len(cover) >= 18 and cover[:30] in rn:
                problems.append(f'cover line used on an everyday-life question ({f["id"]}): answer the question from your life instead')
                break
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


def repair(reply: str, case: dict, allowed: list[dict], said: dict | None = None, question: str = "",
           zone: str | None = None, kind: str | None = None) -> str:
    """Keep the sentences that pass the zone-1 checks, drop the rest. Better than a canned fallback: a life answer with
    one invented medical sentence keeps its life. '' if nothing passes."""
    kept = [x.strip() for x in _SENT_RE.findall(reply or "")
            if x.strip() and not validate(x, case, allowed, said, question, zone, kind)]
    return " ".join(kept)


AGAIN = ["Sorry, I lost my thread there.", "Hm. Give me a second.", "Sorry, what was I saying?", "Right. Er... sorry."]   # claim nothing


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
