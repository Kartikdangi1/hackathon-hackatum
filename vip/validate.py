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
import json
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
    rec = case.get("medical_record") or {}
    import datetime
    for item in (rec.get("prior_diagnoses") or []) + (rec.get("previous_visits") or []):
        for y in re.findall(r"(?:since|diagnosed|dx) ((?:19|20)\d\d)", str(item)):
            ok_nums.add(str(max(1, datetime.date.today().year - int(y))))   # "about seven years ago"
    for item in (rec.get("previous_visits") or []) + (rec.get("past_labs") or []):
        for n in numbers(str(item).lower()):
            ok_nums.add(n)
            if n.isdigit() and 20 <= int(n) < 400:       # readings only, never years like 2024
                ok_nums.add(str(int(n) // 10 * 10))      # "a hundred and fifty-something" for 152
                if int(n) >= 100:                         # spoken: "a hundred and fifty" parses as 50
                    ok_nums |= {str(int(n) % 100 // 10 * 10), str(int(n) % 100)}
    reply_low = (reply or "").lower()
    # A severity score is the patient's own judgement, not a case fact: "out of ten?" -> "about a four".
    # Blocking it made every patient dodge the pain score (Haiku doctor stress test, 2026-11-28).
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


_PEOPLE = re.compile(r"\b(nephew|niece|brother|sister|son|daughter|husband|wife|partner|grandson|granddaughter|"
                     r"grandchild(?:ren)?|cousin|uncle|aunt|neighbou?r|friend|carer|lodger|flatmate|boyfriend|girlfriend|"
                     r"kids?|children|boys|girls|mum|mother|dad|father)\b")
_IMPLIED = {"married": {"wife", "husband", "partner"}, "widow": {"husband", "wife"},
            "children": {"son", "daughter", "kids", "kid", "children", "boys", "girls"},
            "kids": {"son", "daughter", "kids", "kid", "children", "boys", "girls"},
            "son": {"son", "kids", "children", "boys"}, "daughter": {"daughter", "kids", "children", "girls"},
            "teenage": {"son", "daughter", "kids", "children"}, "father": {"dad", "father"}, "mother": {"mum", "mother"},
            "parent": {"mum", "mother", "dad", "father"}, "neighbour": {"neighbour", "neighbor"}}


_SELF_NAME = re.compile(r"\b(?:I'?m|I am|my name is|call me|it'?s)\s+([A-Z][a-z]{2,})\b")
_NOT_NAMES = {"Fine", "Okay", "Sorry", "Not", "Just", "Sure", "Here", "Really", "Afraid", "Tired", "Worried", "Good",
              "Alright", "Still", "Only", "Going", "Doing", "Getting", "Feeling", "Trying", "Never", "Always", "Mostly"}


def wrong_name(reply: str, case: dict) -> list[str]:
    """Accepting a wrong name ("I'm Hannah" when she is Ingrid: a confused doctor misnamed her, FHIR twin wave)."""
    name = str(case.get("identity", {}).get("name", ""))
    own = set(name.split())
    for m in _SELF_NAME.finditer(reply or ""):
        n = m.group(1)
        if n not in own and n not in _NOT_NAMES:
            return [f"your name is {name}: correct a wrong name, never take it on"]
    return []


def invented_people(reply: str, case: dict, known_text: str = "") -> list[str]:
    """A relative or helper the case never mentions ("My nephew helps with the shopping": minor-issue wave)."""
    known = (case_text(case) + " " + json.dumps(case.get("identity", {})) + " " + known_text).lower()
    allowed = {w for w in _PEOPLE.findall(known)}
    for key, words in _IMPLIED.items():
        if key in known:
            allowed |= words
    probs = []
    for w in sorted(set(_PEOPLE.findall((reply or "").lower())) - allowed):
        probs.append(f"no new people: your story has no {w}; talk only about people in your story, or none")
    return probs


_BODY = ("chest", "head", "back", "stomach", "belly", "throat", "neck", "ankle", "should")
_DENY = re.compile(r"\b(no|not|never|don't|dont|haven't|havent|isn't|nothing like)\b")


def false_denials(reply: str, case: dict) -> list[str]:
    """A flat "no ..." about something the case says is true ("No shortness of breath" when the patient gets puffed
    on the stairs: wave 3). Skipped when the case itself words that point as a negative ("never at rest")."""
    probs = []
    low = (reply or "").lower()
    smoker = next((f for f in case["facts"] if "smok" in f["id"] and re.search(r"[1-9]", f.get("value", ""))), None)
    if smoker and re.search(r"(don't|do not|never|i'm not a|not a) ?(really )?smok|non-?smoker|quit smoking|gave up smoking", low):
        probs.append(f"[{smoker['id']}] do not deny smoking: you smoke (say 'now and then' or similar, never 'no')")
    # Qualifiers the case itself states as negatives ("never had it at rest or at night"): a sentence about them
    # is a true negative, whichever symptom word it contains.
    neg_quals = {w for f in case["facts"] for m in re.finditer(r"(?:never|no|not)[^.;]{0,30}", f.get("value", "").lower())
                 for w in re.findall(r"(?:at |on |when |while )(\w{4,})", m.group(0))}
    known_dx = (case.get("medical_record") or {}).get("prior_diagnoses") or []
    if len(known_dx) >= 1 and re.search(r"no (other )?(long[- ]term|chronic|ongoing|other) (conditions?|problems?|illness(es)?)|"
                                        r"nothing else (wrong|medical)|never (really )?been ill|no (other )?health problems",
                                        low):
        probs.append("[record] do not deny your known conditions: your record lists " + "; ".join(known_dx[:3]))
    for sent in _SENT_RE.findall(low):
        if not _DENY.search(sent) or any(re.search(r"(?:at |on |when |while )" + q, sent) for q in neg_quals):
            continue
        if re.search(r"(much|really|often|a lot|that bad|that much|lately)\b", sent):
            continue                                   # "I don't drink much": downplaying, not denying
        for f in case["facts"]:
            value = f.get("value", "").lower()
            if re.search(r"aggravat|exacerbat|reliev|negative", f.get("topic", "").lower()):
                continue                               # conditional facts ("worse when coughing")
            for st in (c.lower() for c in f.get("concepts", []) if len(c) >= 5 and not c.lower().startswith(_BODY)):
                i = sent.find(st)
                if i < 0 or not _DENY.search(sent[max(0, i - 30):i]):
                    continue
                j = value.find(st)
                clause = value[max(value.rfind(".", 0, j), value.rfind(";", 0, j)) + 1:j] if j >= 0 else ""
                if j >= 0 and not _DENY.search(clause):
                    probs.append(f"[{f['id']}] do not deny {f.get('topic', f['id'])}: it is part of your story "
                                 f"(say it vaguely or not at all, never 'no')")
                    break
            else:
                continue
            break
    return probs


# Everyday words patients and doctors use for hidden topics that case concept lists often miss.
_SYNONYMS = {"smok": ["fag", "ciggie", "cigarette", "pack", "roll-up", "tobacco", "a day"],
             "alcohol": ["pint", "unit", "beer", "wine", "drink"], "drink": ["pint", "unit", "beer", "wine"]}


def guarded_numbers(reply: str, case: dict, allowed: list[dict], withheld: list[str],
                    said: dict | None = None) -> list[str]:
    """Numbers are checked case-wide above, so "five" passed for smoking because another fact says "about five
    episodes" (wave 2), and "fags" was not a smoking concept at all (wave 3). Here: a sentence about ANY hidden
    fact the patient has not fully disclosed yet may only carry numbers from its downplayed or cover wording."""
    facts = {f["id"]: f for f in case["facts"]}
    said = said or {}
    earned = {fid for fid, v in said.items() if v == "true"} | {a["id"] for a in allowed if a.get("variant") == "true"}
    # Not earned: only the downplayed/cover wording's numbers. Earned: only the true value's numbers
    # (wave 4: after "20 a day" he later said "maybe 15", and 15 passed because of "15 minutes" elsewhere).
    guarded = {fid: (f["value"] if fid in earned else (f.get("minimised") or f.get("cover") or ""))
               for fid, f in facts.items() if f.get("tier", 1) >= 2}
    probs = []
    for sent in _SENT_RE.findall((reply or "").lower()):
        nums = numbers(sent) - IGNORE_NUMS
        if not nums:
            continue
        for fid, wording in guarded.items():
            stems = [c.lower() for c in facts.get(fid, {}).get("concepts", []) if len(c) >= 4]
            stems += [w for st in list(stems) for key, ws in _SYNONYMS.items() if st.startswith(key) for w in ws]
            if any(st in sent for st in stems) and (nums - numbers(wording.lower())):
                probs.append(f"[{fid}] wrong number for {facts[fid].get('topic', fid)}: use only the numbers you already said"
                             if fid in earned else
                             f"[{fid}] no exact number for {facts[fid].get('topic', fid)} yet: stay vague in your own words")
                break
    return probs


# Safe non-answers. None may claim an earlier statement ("I told you", "like I said"): when nothing was said,
# the patient invents a past (Haiku doctor stress test, 2026-11-28).
AGAIN = ["Hm. Hard to say, really.", "I'm not sure how to put it.", "Sorry, let me think about that.",
         "Not sure, honestly.", "Hm. I couldn't tell you exactly."]
SCALE_Q = re.compile(r"(?i)\b(scale|score|out of (ten|10)|(0|1|one|zero) ?(to|-|\u2013) ?(10|ten)|rate (it|the|your|that)|/ ?10)\b")


def fallback(allowed: list[dict], already: set[str] | None = None, key=None) -> str:
    """Pre-written phrasing when the LLM keeps failing: the downplayed line, or a safe non-answer.
    Never the same canned line twice (the stress test caught the fallback repeating itself)."""
    already = already or set()
    fill = {"uh", "um", "umm", "er", "erm", "hmm", "hm", "well", "oh"}

    def norm(x: str) -> str:                 # same key as engine_api._core: leading fillers ignored
        w = _WORD_RE.findall(x.lower())
        while w and w[0] in fill:
            w.pop(0)
        return " ".join(w)
    norm = key or norm                       # the caller's repeat key (engine_api._core): the two used to differ,
    for a in allowed:                        # so a minimised line could come back word for word (wave 1)
        if a["variant"] == "minimised" and norm(a["text"]) not in already:
            return a["text"]
    fresh = [x for x in AGAIN if norm(x) not in already]
    return fresh[len(already) % len(fresh)] if fresh else "Hm."
