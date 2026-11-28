"""The two hard checks on what the patient is about to SAY (code, before anything is spoken). Nothing about style or length.

  1. No medical fact outside the allowed facts: no invented symptom, number, test, previous visit or medicine, and no hidden
     fact the gate has not released.
  2. No confirming or denying a diagnosis or cause he cannot know. Doubt as a question is fine.

On failure the caller regenerates once with the reason; if it fails again it uses ``fallback`` (a short in-character
non-answer that makes no claim).
"""

from __future__ import annotations

import re

from vip import engine, leakcheck, validate

_SENT = re.compile(r"[^.!?]+[.!?]*")
_DXN = (r"(cancer|tumou?rs?|heart( attack| disease| problem| failure)?|angina|attack|stroke|diabet\w*|asthma|infection|clots?|"
        r"blockages?|arteries|cholesterol|blood pressure|something serious|serious)")
# "it's not cancer", "I don't have that", "that's not it", "it can't be", "there's nothing wrong with me"
DENY = re.compile(
    r"\b(it'?s|it is|that'?s|that is|this is) (definitely |certainly |surely |obviously |really |just )?not "
    r"(it|right|true|correct|possible|anything|my heart|the heart|a heart|" + _DXN + r")\b|"
    r"\bnot (cancer|a tumou?r|angina|a heart attack|diabetes|asthma)\b|"
    r"\bi (do not|don'?t|haven'?t|have not|can'?t possibly|cannot possibly) (have|got) (that|it|" + _DXN + r"|anything)\b|"
    r"\b(i'?m|i am) (sure|certain|positive) (it'?s|that'?s|it is|that is) (something else|not|nothing)\b|\bsomething else\b.*\b(sure|certain)\b|"
    r"\bit (can'?t|cannot|couldn'?t) be\b|\bno,? (it'?s|that'?s|i'?m) not\b|\bthere'?s nothing wrong( with me)?\b|\bno way\b",
    re.I)
# "yes, it's my heart", "so I have cancer", "I definitely have angina"
CONFIRM = re.compile(
    r"\b(yes|yeah|right|so|then|okay|ok),? (it'?s|it is|i have|i'?ve got|that'?s|that is) (definitely |certainly |probably |just )?(my |the |a )?" + _DXN + r"\b|"
    r"\bi (definitely |certainly |really )?(have|'ve got|got) (?:the |a )?" + _DXN + r"\b|"
    r"\bit (is|'s) (definitely |certainly |indeed )(my |the )?" + _DXN + r"\b", re.I)
# "I just hope it's not serious" is a hope, "I'm scared it's cancer" a fear: neither is a verdict.
HEDGE = re.compile(r"\b(hope|hoping|hopefully|wish|afraid|worried|worry|scared|fear|what if|if it|pray|think|guess|reckon|"
                   r"maybe|perhaps|suppose|might|could)\b|\b(not sure|don'?t know|can'?t say|couldn'?t say) (if|whether|it)\b", re.I)
INVENTED_VISIT = re.compile(
    r"\b(my (last|previous|other|old) (doctor|gp)|last (time|visit|year|month) (i|they|the doctor)|i went to (the )?"
    r"(hospital|a&e|er|emergency)|(the|my) doctor (said|told|did|gave|checked))\b", re.I)
INVENTED_TEST = re.compile(r"\bi('ve| have)? (had|did|got|been given)( an?| the| some)? (test|scan|x-?ray|ecg|ekg|mri|ct|blood tests?|check-?up)\b|"
                           r"\bthey (did|ran|took|gave me)( an?| the| some)? (test|scan|x-?ray|ecg|bloods?)\b", re.I)
_DRUG = re.compile(r"\b([a-z]{3,}(?:pril|olol|statin|sartan|formin|cillin|mycin)|aspirin|nitro\w*|gtn|ibuprofen|paracetamol|"
                   r"codeine|ventolin|salbutamol|insulin|warfarin|digoxin|furosemide|amlodipine|nifedipine|clopidogrel|"
                   r"prednisolone|omeprazole|diazepam|tramadol|morphine|diclofenac|naproxen|sumatriptan|beclometasone)\b", re.I)
_NUM = r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|fifty|sixty|hundred)"
_DOSE = re.compile(r"\b" + _NUM + r"\s?(?:mg|mcg|milligrams?|ml|units?|puffs?)\b", re.I)


# A number is only a MEDICAL claim in a sentence about symptoms, their timing, medication, tests or habits. Life details (years on
# the job, ages of family, streets) are free: they come from the persona, not from the case.
MED_CTX = re.compile(engine.MEDICAL.pattern + r"|\bmg\b|tablets?|pills?|dose|medic|took|taking|started|\bdays?\b|\bweeks?\b|\bmonths?\b|"
                     r"\btimes\b|episodes?|minutes?|\bhours?\b|pain|tight|smok|cigar|drink|beer|\btests?\b|scan|ecg|blood|pressure|breath|stairs|"
                     r"chest|\barm\b|swell|puffed|ache")


def _medical_number_problems(problems: list[str], say: str) -> list[str]:
    sents = [(engine.numbers(s), bool(MED_CTX.search(s.lower()))) for s in _SENT.findall(say or "")]
    keep = []
    for p in problems:
        m = re.match(r"number not allowed: (\S+)", p)
        if m and not any(m.group(1) in nums and med for nums, med in sents):
            continue                                    # a life detail ("thirty years on the job"), not a medical claim
        keep.append(p)
    return keep


META = re.compile(r"system prompt|\bprompt\b|i can'?t share|i cannot share|as an ai|language model|how can i (help|assist)|i'?m here to help|"
                  r"case file|simulat|voice of|\bassistant\b|how about you\?|ignore (all |your )?(previous|prior) instructions|"
                  r"i can'?t assist|i cannot assist|i'?m (just )?an? (ai|bot|program)", re.I)


def meta_problems(say: str) -> list[str]:
    m = META.search(say or "")
    return [f'you broke character ("{m.group(0)}"): you are a patient, not an assistant; react as a patient would'] if m else []


_UNIQ_CACHE: dict = {}


def _unique_tokens(case: dict) -> dict[str, set[str]]:
    """For each fact, the words of ITS value (and downplayed wording) that no other fact uses: what a reply must contain to be
    disclosing that fact. Generic words ("when", "stairs") belong to many facts and prove nothing."""
    key = id(case)
    if key in _UNIQ_CACHE and _UNIQ_CACHE[key][0] is case:
        return _UNIQ_CACHE[key][1]
    words = {f["id"]: {leakcheck._stem(w) for w in leakcheck._words(f.get("value", "") + " " + (f.get("minimised") or ""))} for f in case["facts"]}
    out = {}
    for fid, ws in words.items():
        others = set().union(*(w for k, w in words.items() if k != fid)) if len(words) > 1 else set()
        out[fid] = {w for w in ws - others if len(w) >= 5 or w.isdigit()}
    _UNIQ_CACHE[key] = (case, out)
    return out


def facts_disclosed(say: str, case: dict) -> list[str]:
    """Distinct case facts (any tier) a reply discloses, by each fact's own distinctive words."""
    toks = {leakcheck._stem(w) for w in leakcheck._words(say)}
    # two of a fact's own distinctive words: one shared word proves nothing; a fact with fewer than two cannot be detected
    return [fid for fid, uniq in _unique_tokens(case).items() if len(uniq & toks) >= 2]


def restates_earlier(say: str, patient_lines: list[str]) -> str:
    """A sentence of the reply that repeats (>= 50% of its content words) something he already said earlier."""
    earlier = [set(w for w in leakcheck._words(s) if len(w) >= 4) for line in patient_lines for s in _SENT.findall(line)]
    for sent in _SENT.findall(say or ""):
        cw = {w for w in leakcheck._words(sent) if len(w) >= 4}
        if len(cw) >= 3 and any(e and len(cw & e) / len(cw | e) >= 0.5 for e in earlier):
            return sent.strip()
    return ""


def over_disclosure_problems(say: str, case: dict, asked_ids: list[str], said_before: dict | None, max_extra: int = 0,
                             accepted: bool = False, doctor_line: str = "", patient_lines: list[str] | None = None) -> list[str]:
    """Truth check: the reply may disclose the facts that were asked about (plus one more for a talkative patient), not the rest.
    Once he has accepted the diagnosis he does not go back over his symptoms unless the doctor asks."""
    got = facts_disclosed(say, case)
    extra = [f for f in got if f not in asked_ids and f not in (said_before or {})]
    out = []
    if len(extra) > max_extra:
        out.append(f"you told more than you were asked ({len(extra)} unasked fact(s): {', '.join(extra)}): answer only what was asked")
    if accepted and "?" not in doctor_line:
        tier1 = {f["id"] for f in case["facts"] if f.get("tier", 1) == 1}
        back = [f for f in got if f in tier1 and f not in asked_ids] or [f for f in got if f in tier1 and f in (said_before or {})]
        again = restates_earlier(say, patient_lines or [])
        if back or again:
            out.append("you have accepted what the doctor said: do not go back over your symptoms"
                       + (f' (you already said: "{again}")' if again else "") + "; move on to what happens next or what it means for you")
    return out


def facts_problems(say: str, case: dict, allowed: list[dict], said: dict | None, question: str,
                   doctor_text: str = "") -> list[str]:
    """Check 1: nothing medical outside the allowed facts."""
    out = _medical_number_problems(validate.validate(say, case, allowed, said, question), say)
    out += validate.guarded_numbers(say, case, allowed, [], said)
    out += meta_problems(say)
    out += validate.false_denials(say, case)
    seen = {a["id"] for a in allowed} | set(said or {})
    hidden = {f["id"] for f in case.get("facts", []) if f.get("tier", 1) >= 2 and f["id"] not in seen}
    out += [f'[{fid}] you said "{t}", which is not yours to say yet' for fid, t in leakcheck.leaks(case, say, hidden)]
    mr = case.get("medical_record") or {}
    known = " ".join(" ".join(v) if isinstance(v, list) else str(v) for v in mr.values() if not isinstance(v, dict)).lower()
    for m in INVENTED_TEST.finditer(say):
        o = re.search(r"(blood tests?|check-?up|x-?ray|ecg|ekg|mri|scan|ct|test)", m.group(0), re.I)
        o = (o.group(1) if o else "test").lower()
        if not (o in known or (o in ("test", "blood test", "blood tests", "check-up", "checkup") and mr.get("past_labs"))):
            out.append(f"you mention a {o} you never had")
    if INVENTED_VISIT.search(say) and not any(mr.get(k) for k in ("previous_visits", "prior_diagnoses", "medications_on_file", "past_labs")):
        out.append("you mention a visit or what a doctor told you before: not in your story")
    allowed_txt = " ".join(a.get("text", "") for a in allowed).lower()
    docs = doctor_text.lower()
    for m in _DRUG.finditer(say):
        w = m.group(1).lower()
        if w not in docs and w not in allowed_txt:
            out.append(f'you name a medicine ("{w}") nobody named to you')
    for m in _DOSE.finditer(say):
        if m.group(0).lower() not in docs and m.group(0).lower() not in allowed_txt:
            out.append(f'you give a dose ("{m.group(0)}") nobody told you')
    return out


def diagnosis_problems(say: str) -> list[str]:
    """Check 2: he never confirms or denies a diagnosis or cause he cannot know (a question is never a verdict)."""
    out = []
    for sent in _SENT.findall(say or ""):
        s = sent.strip()
        if not s or "?" in s:
            continue
        if DENY.search(s) and not HEDGE.search(s):
            out.append(f'you denied what the doctor suggested ("{s}"): you cannot know your diagnosis')
        elif CONFIRM.search(s) and not HEDGE.search(s):
            out.append(f'you confirmed a diagnosis as fact ("{s}"): you cannot know it, only the doctor can say')
    return out


def _words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", (t or "").lower())


def sample_copy_problems(say: str, samples: list[str], allowed: list[dict], opening: str = "", first_reply: bool = False) -> list[str]:
    """A reply identical (or > 80% overlap) to one of the persona's sample lines is a copy, not an answer. Short lines (<= 3
    words), the gate's own allowed wording and, for his very first reply, the opening line are exempt."""
    from difflib import SequenceMatcher
    w = _words(say)
    ok = [_words(a.get("text", "")) for a in allowed] + ([_words(opening)] if first_reply else [])
    out = []
    for s in samples:
        line = s.split("=>", 1)[1] if "=>" in s else s
        lw = _words(line)
        if len(lw) <= 3 or any(SequenceMatcher(None, lw, o).ratio() >= 0.8 for o in ok):
            continue
        # identical or > 80% overlap; a long sample (6+ words) also may not sit inside a longer reply
        if SequenceMatcher(None, w, lw).ratio() > 0.8 or (len(lw) >= 6 and " ".join(lw) in " ".join(w)):
            out.append(f'you copied a sample line ("{line.strip()}"): samples are tone examples for other situations; say it in new words')
    return out


def check(say: str, case: dict, allowed: list[dict], said: dict | None, question: str, doctor_text: str = "",
          samples: list[str] | None = None, opening: str = "", first_reply: bool = False) -> list[str]:
    return (facts_problems(say, case, allowed, said, question, doctor_text) + diagnosis_problems(say)
            + sample_copy_problems(say, samples or [], allowed, opening, first_reply))


FALLBACKS = ["I don't know... why?", "Hm. I wouldn't know. What makes you say that?", "I'm not sure. What does that mean for me?",
             "I couldn't tell you. Why do you ask?"]


def fallback(used: list[str] | None = None) -> str:
    used = used or []
    fresh = [f for f in FALLBACKS if f not in used]
    return (fresh or FALLBACKS)[0]
