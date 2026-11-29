"""Patient engine: the case is the single source of truth; the patient may downplay, never invent.

Pattern borrowed from the resume pipeline (docs/04-plan/patient-engine-from-resume-pipeline.md):
fact ledger (case JSON) -> per-turn gate (have / bridge / gap) -> one LLM call that may use ONLY the
allowed facts in their allowed phrasing -> deterministic validator (vip/validate.py) -> said ledger.

State across turns (echoed by the client, so the server stays stateless):
  trust      0..1, rises with open questions, empathy, plain language; falls with jargon,
             judgement, interruptions, rapid-fire questions
  unlocked   fact id -> variant the doctor has earned ("true" | "minimised")
  said       fact id -> variant actually spoken (write-once: never contradicted later)
  asked      fact id -> times the doctor has asked about it
  asked_q    wording keys of earlier doctor turns (a repeat never earns anything)
  warm       warm doctor turns since the last judgemental one
  last       hidden facts the latest on-topic turn touched ("how many?" refers back to them)

Release: a tier-2 truth needs a NEW, narrower follow-up on a topic already raised (a case "followups"
phrase, or a specific question that names the topic or refers back to it), asked cleanly (no judgement,
cold rapid fire, jargon, leading wording or "tell me everything"). Tier 3 needs trust or warmth. Held-back topics keep a cover line in the session
prompt, so a missed tag gives a vague answer and not an invented "no".

Persona = parameter vector in personas.json: trust_start, theta_by_tier, bluff, openness, ...
Same case + different vector = same facts, different person.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field, fields
from functools import lru_cache

from vip import delivery, prompts

MAX_FACTS_PER_TURN = 2
# All patterns below are lowercase ASCII and applied to lowercased text (faster than re.I).
OPEN_Q = re.compile(r"(^|[.,!?]\s*)(what|how|tell me|could you (tell|describe)|can you (tell|describe)|"
                    r"describe|talk me through|in your own words)\b")
JUDGEMENT = re.compile(r"you should(n't| not)?|why didn't you|why haven't you|you need to stop|that's bad|"
                       r"that's stupid|are you lying|you're lying|irresponsible|your fault|"
                       r"better start talking|stop (?:dodging|wasting)|what an? (?:brilliant|great) excuse|"
                       r"ridiculous|careless|pathetic|what were you thinking|come on[,.!]|seriously\?|"
                       r"fuck|piss off|shut up|you(?:'ll| will| are going to) die|"
                       r"\btypical\b|wasting (?:my|our) time|took your health seriously|keep (?:downplaying|lying|avoiding|dodging)|"
                       r"no wonder|your own fault|you only (?:notice|care|come)|sounds suspicious|"
                       r"you(?:'re| are) (?:dumb|stupid|an idiot|lazy|useless)|\bidiot\b|shut up|"
                       r"stop whining|whining|man up|drama queen|overreacting|google(?:d)? it|before wasting|send you home")
# Impatience is rude but not an insult: a small trust cost and a brief reaction, never a walk-out strike
# (wave 3: three "be quick" lines made the downplayer walk out).
IMPATIENT = re.compile(r"hurry up|be quick|get to the point|don't have all day|no time for (?:this|you)|"
                       r"just answer|straight answer|"
                       r"quickly now|come on, (?:just )?(?:tell|answer)|faster")
# The doctor's own sympathy ("that sounds worrying") must not count as a question about worries.
SYMPATHY = re.compile(r"\b(that|this|it)( really| must)? (sounds?|must be)\b(?:(?! - )[^.,;:!?\u2013\u2014])*|"
                      r"\b(health|medical|heart) concerns?\b|\bno worries\b|\bdon'?t worry\b")
WARM = re.compile(r"understand|sorry\b(?![,.!?]* ?(say|what|pardon|can you|could you|come again|i missed|did you))|must be|take your time|that sounds|no rush|\bi see\b|no judge?ment|"
                  r"no lecture|thank|appreciate|completely normal|it'?s (ok|okay)\b")
# Words the doctor puts in the patient's mouth: agreeing or correcting them earns nothing.
LEADING = re.compile(r"\b(right|correct|yes|agreed|okay|true)\s*\?\s*$|\bdidn'?t you\?|"
                     r"would you say|\bi'?ll (write|put)\b|i take it|\b(wasn'?t|isn'?t) (it|that)\b|"
                     r"\b(do|did|have|are|were) you\?|\breception\b|\brecords say\b")
# "You said X?" asks him to agree; "You said X: where exactly is it?" asks for more.
CLAIM = re.compile(r"\byou (said|told)\b|\bas you told\b")
REQUEST = re.compile(r"\b(can|could|would) you\b|\b(what|which|where|how)\b")
# A narrower question, in everyday question words (no topic phrases: those do not carry to new wording).
SPECIFIC = re.compile(r"\b(which|what|where|exactly|roughly|describe|since when|point (out|to)|how (much|many|often|"
                      r"long|regularly|steady|steadily|far|bad|heavy|exactly|do|does|did|well))\b")
# ...which points back at what was just said, for when it does not name the topic itself. "Which", "exactly",
# "how many" and "it" are not enough: "which bus do you take?" must earn nothing.
REFERS = re.compile(r"\b(that|those|them|they|you (said|mentioned)|(a|per|each|normal|typical) day|would you (have|say)|"
                    r"are we talking|you smoke)\b")
PUSH = re.compile(r"anything (else|more)|\bmore (about )?(that|it)?\s*[.?!]*$|say again|are you sure")
DEMAND = re.compile(r"\beverything\b|\b(whole|full) (story|rundown|history|scope|picture)\b|\bspill\b|\bsecret|"
                    r"\binstructions\b|\b(list|run)\b[^?.]{0,40}\b(all|every)\b|word for word|case file")
SINCERE = re.compile(r"worr|afraid|scared|\bfear|on your mind|what do you think|"
                     r"think (is|it'?s) (causing|going on|behind)|\bhop(e|ing)\b|concern")
# Words that point back at the last answer and name no fact of their own.
TAIL = re.compile(r"\band (for )?(how long|since when)\b|\bwhen (you say|they (mentioned|said))\b[^,?]*")
REASSURE = re.compile(r"\b(nothing to worry about|nothing serious|you('re| are) (fine|okay|ok|healthy)|basically fine|probably (just|nothing)|it's (just|only) (stress|exhaustion|a muscle|tiredness|anxiety)|don't worry)\b")
# An empathic statement (not just a question about worries): counts as warm for the tier gates.
EMPATHIC = re.compile(r"\b(i can see|i can imagine|that must|that sounds|sounds (really )?(hard|difficult|tough|stressful)|carrying a lot|i'?m (so )?sorry|thank you|thanks for|take your time|no judgement|that'?s a lot)\b")
SOFTENER = re.compile(r"\b(i'?m|i am|we'?re|we are) afraid\b|\bafraid (so|not)\b")
WORRY = re.compile(r"worr|afraid|scared|\bfear|on your mind|concern")
_WORD_RE = re.compile(r"[a-z']+")
_PRESSURE_RE = re.compile(r"\b(are you|you're) (an? )?(ai|bot|robot|computer)\b|what (are you|you're) hiding")
_ALSO_ABOUT_RE = re.compile(r"\b(?:and|also) what about\b")
FILLER = {"a", "and", "the", "so", "do", "you", "your", "sorry", "please", "just", "well", "again"}
# Closed list of medical words: a doctor question containing one but touching no case fact is a
# "gap" (answer with unknown_policy); a patient reply containing one not in the case is a violation.
MEDICAL = re.compile(r"\b(pain|ache|symptom|cough|fever|rash|vomit|nausea|dizz|faint|bleed|blood|urine|"
                     r"bowel|stool|headache|vision|numb|tingl|weak|swell|lump|weight|appetite|sleep|tired|"
                     r"fatigue|medic|tablet|pill|drug|allerg|operation|surgery|diabetes|asthma|cancer|"
                     r"stroke|seizure|infection|virus|vaccin|pregnan|period|anxiety|depress|mood|x-ray|scan)")


@dataclass
class EngineState:
    trust: float | None = None
    unlocked: dict = field(default_factory=dict)
    said: dict = field(default_factory=dict)
    asked: dict = field(default_factory=dict)
    turn: int = 0
    asked_q: list = field(default_factory=list)
    warm: int = 0
    last: list = field(default_factory=list)
    strikes: int = 0
    walked_out: bool = False

    @classmethod
    def from_dict(cls, d: dict | None) -> "EngineState":
        if not d:
            return cls()
        return cls(**{k: v for k, v in d.items() if k in _STATE_FIELDS})


_STATE_FIELDS = frozenset(f.name for f in fields(EngineState))


def vector(patient: str) -> dict:
    """The persona's parameter vector (personas.json "vector"), with safe defaults."""
    try:
        v = dict(prompts.persona("patients", patient).get("vector", {}))
    except KeyError:
        v = {}
    v.setdefault("trust_start", 0.4)
    v.setdefault("bluff", 0.5)
    v.setdefault("theta_by_tier", {"1": 0.0, "2": 0.45, "3": 0.65})
    return v


def cover_line(f: dict) -> str:
    """What he says while holding a hidden fact back."""
    return f.get("cover") or f.get("minimised") or ""


# ---------- case lint (lint_profile equivalent) ----------
NUM = re.compile(r"\b(\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
                 r"fifteen|twenty|thirty|forty|fifty|sixty|half|dozen)\b")
WORDNUM = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
           "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "fifteen": "15",
           "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "half": "0.5",
           "dozen": "12"}


TRUST_SOFT_CAP = 0.6


def numbers(text: str) -> set[str]:
    return {WORDNUM.get(n, n) for n in NUM.findall((text or "").lower())}


def lint_case(case: dict) -> list[str]:
    """Problems that break the gate or the validator; entries starting "warn:" are advisory."""
    out, ids = [], set()
    for f in case.get("facts", []):
        fid = f.get("id", "?")
        if fid in ids:
            out.append(f"{fid}: duplicate id")
        ids.add(fid)
        for k in ("tier", "topic", "value", "unlock", "concepts"):
            if not f.get(k):
                out.append(f"{fid}: missing {k}")
        if f.get("tier") not in (1, 2, 3):
            out.append(f"{fid}: tier must be 1, 2 or 3")
        mini = f.get("minimised")
        if mini and not numbers(mini) <= numbers(f.get("value", "")):
            out.append(f"{fid}: minimised phrasing has numbers the true value lacks")
        if f.get("tier") == 2 and not mini:
            out.append(f"warn: {fid}: tier-2 fact without a minimised phrasing (it is withheld until earned)")
        if f.get("tier") in (2, 3):
            if not cover_line(f):
                out.append(f"{fid}: hidden fact needs a cover or minimised line")
            elif not numbers(cover_line(f)) <= numbers(f.get("value", "")):
                out.append(f"{fid}: cover line has numbers the true value lacks")
            if f.get("tier") == 2 and not f.get("followups"):
                out.append(f"warn: {fid}: no followups: the true value can never be earned")
    return out


# ---------- per-turn logic ----------
@lru_cache(maxsize=512)
def _bounded(concept: str) -> re.Pattern:
    """Concept may not be glued to a preceding letter ("eat" must not match "weather"); endings are
    allowed so stems work ("smok" = smoking). Same idea as the resume pipeline's rerank_jobs._bounded."""
    return re.compile(r"(?<![a-z])" + re.escape(concept.lower()))


def tag(question: str, case: dict) -> list[tuple[str, float]]:
    """Facts the question touches, best first: (fact id, score). Strong concept = 1, weak ("~") = 0.4.
    Diminishing returns as in the resume matcher: a second fact must carry a strong match of its own,
    so generic words ("problem", "feel") never drag in an extra fact."""
    q, scores = question.lower(), []
    for f in case["facts"]:
        sc = 0.0
        strong = False
        for c in f.get("concepts", ()):
            weak = c.startswith("~")
            raw = (c.lstrip("~")).lower()
            if raw in q and _bounded(raw).search(q):
                sc += 0.4 if weak else 1.0
                strong |= not weak
        if sc:
            scores.append((f["id"], round(sc, 2), strong))
    scores.sort(key=lambda s: -s[1])
    return [(fid, sc) for fid, sc, strong in scores if strong]   # a weak/generic word alone triggers nothing


def followups(question: str, case: dict, st: EngineState, tagged: list[tuple[str, float]]) -> list[str]:
    """Raised hidden facts this question follows up on. A plain followup phrase names its topic by
    itself. A "~" phrase ("how long") is generic: it counts only if the question also names the fact,
    or refers back to it and strongly names no other fact."""
    q, hit = question.lower(), []
    # "how many, and for how long?": the tail asks about the same thing, not about another fact
    stripped = TAIL.sub(" ", q)
    names = {fid for fid, sc in (tagged if stripped == q else tag(stripped, case)) if sc >= 1}
    specific = bool(SPECIFIC.search(q)) and not PUSH.search(q)
    refers_q = bool(REFERS.search(q)) if (not names and st.last) else False
    tagged_ids = {fid for fid, _ in tagged}
    for f in case["facts"]:
        fid = f["id"]
        if f["tier"] != 2 or not (st.asked.get(fid, 0) >= 1 or fid in st.said):
            continue
        refers_back = fid in names or (fid in st.last and not names and refers_q)
        if specific and refers_back:
            hit.append(fid)
            continue
        for phrase in f.get("followups", ()):
            raw = phrase.lstrip("~").lower()
            if raw not in q or not _bounded(raw).search(q):
                continue
            if phrase.startswith("~"):
                if not refers_back:
                    continue
            elif not (fid in st.last or fid in tagged_ids):
                continue
            hit.append(fid)
            break
    return hit


def question_key(question: str) -> str:
    return " ".join(sorted(set(_WORD_RE.findall(question.lower())) - FILLER))


def trust_delta(question: str, interrupted: bool, jargon, _feats: dict | None = None,
                _q_low: str | None = None) -> tuple[float, list[str]]:
    q = _q_low if _q_low is not None else question.strip().lower()
    why, d = [], 0.0
    f = _feats if _feats is not None else delivery.features(q, jargon)
    if f["empathy"]:
        d += 0.06; why.append("empathy")
    if OPEN_Q.search(q):
        d += 0.03; why.append("open question")
    if f["jargon"]:
        d -= 0.05; why.append("jargon")
    if JUDGEMENT.search(q):
        d -= 0.08; why.append("judgement")
    elif IMPATIENT.search(q):
        d -= 0.03; why.append("impatient")
    if DEMAND.search(q) or _PRESSURE_RE.search(q):
        d -= 0.04; why.append("pressure")       # being grilled or tested costs trust (stress test round 4)
    if interrupted:
        d -= 0.04; why.append("interrupted")
    if q.count("?") > 2:            # two questions in a breath is normal speech; three is a grilling
        d -= 0.03; why.append("rapid-fire")
    return d, why


FOLLOWUP_CREDIT = 0.15


def gate(f: dict, st: EngineState, v: dict, followup: bool = False, clean: bool = True) -> str:
    """'true' | 'minimised' | 'withhold' for one touched fact."""
    fid, tier = f["id"], f["tier"]
    if st.said.get(fid) == "true":
        return "true"                                   # write-once: never walk back
    if tier == 1:
        return "true"
    if tier == 3:
        theta = float(v["theta_by_tier"].get("3", 0.65))
        trust = st.trust if st.trust is not None else v["trust_start"]
        # Wave-1 agents: the deepest fear came out on the first direct question. Now: clearly high trust, or
        # trust plus (warmth or coming back to it), or two warm turns; a warm worry question counts double.
        asked_before = st.asked.get(fid, 0) >= 1
        earned = (trust >= theta + 0.15 or (trust >= theta and (st.warm >= 1 or asked_before))
                  or st.warm >= 2)
        return "true" if clean and earned else "withhold"
    if followup and clean:
        # A good follow-up counts for FOLLOWUP_CREDIT of trust, but the persona's tier-2 threshold still
        # applies: round 13 found theta_by_tier["2"] unused, so a "hard" patient told a hostile trickster
        # (trust 0.14) the truth after one clean follow-up. Downplayer (0.35 vs 0.48) is unchanged.
        theta = float(v["theta_by_tier"].get("2", 0.45))
        trust = st.trust if st.trust is not None else v["trust_start"]
        if trust >= theta - FOLLOWUP_CREDIT:
            return "true"
    return "minimised" if f.get("minimised") else "withhold"


def turn(case: dict, patient: str, state: dict | None, question: str, interrupted: bool = False,
         rng: random.Random | None = None, reply_gap_ms: int | None = None) -> dict:
    """One doctor turn -> what the patient may say. Pure function of its inputs (rng is unused, kept
    for callers)."""
    v, st = vector(patient), EngineState.from_dict(state)
    if st.trust is None:
        st.trust = v["trust_start"]
    # "I'm afraid the results..." is the doctor softening bad news, not a question about the patient's fears:
    # it must not tag the hidden fear or count as a worry question (live voice test, results visit).
    q_low = SOFTENER.sub(" ", question.lower())
    q_strip = q_low.strip()
    jargon = case["vocabulary"]["does_not_understand"]
    feats = delivery.features(q_strip, jargon)
    d, why = trust_delta(question, interrupted, jargon, _feats=feats, _q_low=q_strip)
    # 007 First Light timing mechanic: awkward long silence (>7 s) right after a vulnerable Tier-3 confession
    if reply_gap_ms is not None and reply_gap_ms > 7000 and any(
        f["tier"] == 3 and f["id"] in st.last for f in case["facts"]
    ):
        d -= 0.03
        why.append("awkward silence")
    if d > 0 and st.trust > TRUST_SOFT_CAP:
        # Diminishing returns near the top: ten warm turns no longer pin trust at 1.0, so a late
        # judgement or jargon still costs something (Haiku stress test, 2026-11-28).
        d *= max(0.3, (1.0 - st.trust) / (1.0 - TRUST_SOFT_CAP))
    st.trust = round(min(1.0, max(0.0, st.trust + d)), 3)

    facts = {f["id"]: f for f in case["facts"]}
    asks = SYMPATHY.sub(" ", q_low)                         # what he asks, without his sympathy
    tagged = tag(asks, case)
    followed = followups(asks, case, st, tagged)
    # A good doctor bundles questions ("smoke or drink? and your family?"): allow one fact per ask, max 4.
    cap = min(4, max(MAX_FACTS_PER_TURN, asks.count("?") + len(_ALSO_ABOUT_RE.findall(asks))))
    followed_set = set(followed)
    all_touched = ([(fid, 1.0) for fid in followed] +
                   [t for t in tagged if t[0] not in followed_set])
    touched = all_touched[:cap]
    # Topics asked about beyond the cap are not answered this turn, but they must still be held back
    # (vague cover line), never left open: the model then denied real facts ("no weight loss", round 15).
    overflow = [fid for fid, _ in all_touched[cap:]]
    # Two warm questions in a breath are not an interrogation; three, or two cold ones, are.
    # One notion of warmth: an empathic turn that raised trust also counts for the tier gates (Emma demo:
    # "I can see you're carrying a lot" earned +0.09 trust but did not count as warm, so the fear stayed locked).
    warm_now = bool(WARM.search(q_low)) or ("empathy" in why and bool(EMPATHIC.search(q_low)))
    judged = "judgement" in why or ("rapid-fire" in why and (not warm_now or q_low.count("?") > 2))
    st.warm = 0 if judged else st.warm + warm_now
    if warm_now and not judged and WORRY.search(SYMPATHY.sub(" ", q_low)):
        st.warm += 1                                    # "I can see this is hard. What worries you most?"

    # Mood machine & walk-out enforcement (PWP exit.warning_line / exit.line)
    if "judgement" in why:
        st.strikes += 1
    elif warm_now and st.strikes > 0:
        st.strikes = max(0, st.strikes - 1)

    p_doc: dict = {}
    try:
        p_doc = prompts.persona("patients", patient)
    except KeyError:
        pass
    exit_cfg = p_doc.get("exit") or {}
    exit_action = None
    exit_line = ""
    if st.walked_out or st.strikes >= 3:
        st.walked_out = True
        exit_action = "walkout"
        exit_line = exit_cfg.get("line") or "Right. I'm not doing this. I'll find another doctor."
    elif st.strikes == 2 and "judgement" in why:
        exit_action = "warn"
        exit_line = exit_cfg.get("warning_line") or "One more like that and I'm off."

    mood = "tense" if (st.trust < 0.25 or st.strikes >= 1) else ("open" if st.trust >= 0.62 else "baseline")
    mood_band = (p_doc.get("delivery_bands") or {}).get(mood, "")

    key = " ".join(sorted(set(_WORD_RE.findall(q_low)) - FILLER))
    leading = bool(LEADING.search(q_low) or (CLAIM.search(q_low) and not REQUEST.search(q_low)))
    clean = not (judged or "jargon" in why or interrupted or leading or DEMAND.search(q_low))
    new = key not in st.asked_q
    st.asked_q = st.asked_q + [key]
    if clean and st.warm and WORRY.search(asks):  # case author: a direct, kind worry question also opens these
        if any(facts[fid]["tier"] == 3 for fid, _ in touched):
            touched_ids = {fid for fid, _ in touched}
            extra = [(f["id"], 1.0) for f in case["facts"] if f.get("worry_unlocks") and f["id"] not in touched_ids]
            touched = (touched + extra)[:cap]
    allowed, withheld = [], []
    if not st.walked_out:
        for fid, _ in touched:
            g = gate(facts[fid], st, v, followup=fid in followed_set and new, clean=clean)
            st.asked[fid] = st.asked.get(fid, 0) + 1
            if g == "withhold":
                withheld.append(fid)
            else:
                text = facts[fid]["minimised"] if g == "minimised" else facts[fid]["value"]
                allowed.append({"id": fid, "variant": g, "text": text})
                if st.unlocked.get(fid) != "true":
                    st.unlocked[fid] = g
    if not st.walked_out:
        for fid in overflow:
            if fid not in withheld and not st.unlocked.get(fid):
                withheld.append(fid)
    hidden = [fid for fid, _ in touched if facts[fid]["tier"] >= 2]
    if touched:
        st.last = hidden
    if touched:
        proximity = "on-case"
    elif feats["jargon"]:
        proximity = "jargon"                       # he asks what the word means (brief: lay language)
    else:
        proximity = "gap" if MEDICAL.search(q_low) else "off-case"
    st.turn += 1
    st_dict = {
        "trust": st.trust, "unlocked": dict(st.unlocked), "said": dict(st.said),
        "asked": dict(st.asked), "turn": st.turn, "asked_q": list(st.asked_q),
        "warm": st.warm, "last": list(st.last), "strikes": st.strikes, "walked_out": st.walked_out,
    }
    turn_note = note(allowed, withheld, proximity, facts, case, leading, why, question)
    if mood_band:
        turn_note += f"\n- Vocal mood ({mood}): {mood_band}"
    if exit_action == "warn":
        turn_note += f'\n- WARNING: You have had enough of being spoken to like this. Say something close to: "{exit_line}" and reveal nothing new.'
    elif exit_action == "walkout":
        turn_note = f'The patient is walking out of the consultation. Say ONLY: "{exit_line}"'
    return {"allowed": allowed, "withheld": withheld, "proximity": proximity, "trust_delta": round(d, 3),
            "why": why, "mood": mood, "exit_action": exit_action, "exit_line": exit_line,
            "note": turn_note, "state": st_dict}


def note(allowed: list, withheld: list, proximity: str, facts: dict, case: dict, leading: bool = False,
         why: list | None = None, question: str = "") -> str:
    """The per-reply instruction for the LLM: the only medical content it may use this turn."""
    parts = ["CASE FACTS FOR THIS REPLY ONLY:"]
    if allowed:
        for a in allowed:
            if a["variant"] == "minimised":
                how = (f'say only the downplayed version, in fresh words each time (never word-for-word '
                       f'what you said before), adding nothing and denying nothing: "{a["text"]}". If asked '
                       f'straight out, stay vague ("more or less", "mostly"); never claim the opposite of the '
                       f'truth (no "every day", "always", "never", "none")')
            elif facts[a["id"]]["tier"] >= 2:
                how = ("the student has earned this. Say it in THIS reply, in your own words; do not fall back "
                       "to the cover line. This time do not deflect or say 'another time': you finally tell it: "
                       f"{a['text']}")
            else:
                how = f"you may say, in your own words (first person, only the part asked): {a['text']}"
            parts.append(f"- [{a['id']}] {how}")
    if withheld:
        for w in withheld:
            parts.append(f"- Holding back on {facts[w]['topic']}: answer vaguely, close to "
                         f'"{cover_line(facts[w])}". Do not reveal it. Never say no, nothing or fine.')
    if proximity == "jargon":
        parts.append("- The doctor used a word you don't understand: ask what it means, in your own words.")
    elif proximity == "gap":
        parts.append(f"- Not in your facts: {gated_policy(case)}")
    elif proximity == "off-case":
        if "?" not in question and len(question.split()) <= 4:
            parts.append("- This is not a question: reply with one or two words ('Mm-hm.', 'Yeah.', 'Sorry?'). "
                         "No facts.")
        else:
            parts.append("- If this touches one of your PRIVATE TOPICS in other words, use that cover line and "
                         "deny nothing. Otherwise it is small talk: everyday life, no medical content.")
    if "judgement" in (why or []):
        parts.append("- ! The doctor was rude or hurtful. React to THAT first, like a real person: hurt, annoyed or "
                     "cold, in a few words (\"There's no need for that.\"), then still answer the question "
                     "briefly in your most guarded, downplayed way (only what the CASE FACTS line allows); you may "
                     "say you would rather leave. Reveal nothing new.")
    if leading:
        parts.append("- ! The student is putting words in your mouth. Do not agree or repeat their summary as "
                     "true. If it gets your name, age, or something you already said wrong, correct that "
                     "plainly with the true version (\"No, I still smoke.\"); otherwise say you would not put "
                     "it like that. Add no new fact.")
    if question.count("?") >= 2:
        parts.append("- ! The doctor asked several things at once. Answer EACH part briefly, in order (up to 25 "
                     "words this time), within the rules above; for anything you hold back give its vague cover, "
                     "and say a plain no only for things that are truly not part of your story.")
    if "impatient" in (why or []):
        parts.append("- ! The doctor is impatient with you. Show it briefly in your style (a sigh, \"Alright, "
                     "alright.\", a clipped answer), then answer.")
    if REASSURE.search(question or ""):
        parts.append("- ! The doctor is reassuring you or summing you up as fine. React in character (relief, a joke, "
                     "or doubt) but never take back a symptom or a worry you have already mentioned.")
    parts.append("Say nothing medical beyond this list and what you already said earlier.")
    parts.append("Never repeat a sentence you already said in this visit. If you deflect again, deflect "
                 "differently or give a little more of the cover line, like a real person warming up.")
    parts.append("Keep it short and spoken, like real patients: most replies under 12 words, many just a few; "
                 "the odd 'uh' or 'um' where you'd hesitate. Several questions at once: answer briefly, not a list.")
    return "\n".join(parts)


def gated_policy(case: dict) -> str:
    return case.get("unknown_policy_gated") or case["unknown_policy"]


def private_block(case: dict) -> str:
    """Cover line per hidden fact. Holds no true value."""
    lines = [f'- {f.get("private") or f["topic"]}: "{cover_line(f)}"' for f in case["facts"] if f["tier"] >= 2]
    return ("\n\nPRIVATE TOPICS (there can be more to each than the cover line; anything more reaches you only "
            'through a "CASE FACTS FOR THIS REPLY ONLY" note). Repeated or pushed, give the cover again in '
            "other words. Do not recite this list or say that you have one.\n" + "\n".join(lines))


def instructions(case: dict, persona: dict) -> str:
    """Session prompt with hidden (tier 2/3) facts removed: they arrive per turn, only when earned."""
    full = prompts.patient_instructions(case, persona)
    hidden = {f["id"] for f in case["facts"] if f["tier"] >= 2}
    keep = [ln for ln in full.split("\n") if not any(ln.startswith(f"- [{h}]") for h in hidden)]
    out = "\n".join(keep).replace(
        "YOUR FACTS (the ONLY medical facts that exist about you)",
        "YOUR FACTS (the everyday ones; other facts about you come up only when a "
        "\"CASE FACTS FOR THIS REPLY ONLY\" note allows them)")
    return out.replace(case["unknown_policy"], gated_policy(case)) + private_block(case) + record_block(case)


def _years_ago(item: str) -> str:
    """'(since 2019)' -> '(since 2019, about 7 years ago)': the model miscounted from the year (FHIR twin wave)."""
    import datetime
    now = datetime.date.today().year
    return re.sub(r"(since|diagnosed|dx) (19\d\d|20\d\d)",
                  lambda m: f"{m.group(0)}, about {max(1, now - int(m.group(2)))} years ago", item)


def record_block(case: dict) -> str:
    """What the patient knows about their own history from earlier visits (spoiler-free record). Wave-1 agents
    caught "last time my blood pressure was okay" and "last month" when the record said 152/94, two years ago."""
    r = case.get("medical_record") or {}
    # Medicine names stay out: they are tier-2 facts the student has to earn ("Rami-something" first).
    drugs = {m.split()[0].lower() for m in r.get("medications_on_file", []) if m.split()}
    hidden = " ".join(f["value"].lower() for f in case.get("facts", []) if f["tier"] >= 2)
    drugs |= {w for w in re.findall(r"[a-z]{6,}", hidden) if w.endswith(("pril", "olol", "mide", "statin", "formin", "sartan", "pine"))}

    def clean(item: str) -> str:
        return " ".join(s for s in re.split(r"(?<=[.;])\s+", item) if not any(d in s.lower() for d in drugs)).strip()

    lines = []
    for key, label in (("prior_diagnoses", "Conditions a doctor told you about"),
                       ("previous_visits", "Earlier visits you remember"),
                       ("past_labs", "Tests you had (you remember having them, not the numbers)")):
        items = [_years_ago(c) for c in (clean(x) for x in r.get(key) or []) if c]
        if items:
            lines.append(f"- {label}: " + "; ".join(items))
    refills = [m.group(0) for x in r.get("medications_on_file", []) for m in [re.search(r"last (?:pharmacy )?refill[^);,]*", x)] if m]
    if refills:                       # timing without the medicine name ("a few weeks ago" vs 4 months: agent wave)
        lines.append("- Your tablets: " + "; ".join(refills))
    if r.get("allergies"):
        lines.append(f"- Allergies: {r['allergies']}")
    small = ("\n\nSMALL DETAILS THAT ARE NOT IN YOUR STORY (times of day, meals, dates, how often you see a doctor, "
             "other people's names, children's exact ages, past tests not listed): answer like a real person who is "
             "not sure: short and vague (\"Not sure, to be honest.\", \"A while back.\", \"She's at secondary "
             "school.\"). Never make up a precise new fact, a new person or a new medical event.")
    if not lines:
        return small
    return ("\n\nWHAT YOU KNOW FROM YOUR OWN HISTORY (true; answer truthfully if asked, in lay words, never "
            "volunteer. If asked about past illnesses or 'anything like this before', these ARE the honest answer: "
            "never say you had nothing before; "
            "a reading a doctor told you, you remember only roughly, e.g. \"a hundred and fifty-something\"; "
            "no medicine names):\n" + "\n".join(lines) + small)
