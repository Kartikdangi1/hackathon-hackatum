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

from vip import acts, delivery, mood, persona_spec, prompts

MAX_FACTS_PER_TURN = 2
# All patterns below are lowercase ASCII and applied to lowercased text (faster than re.I).
OPEN_Q = re.compile(r"(^|[.,!?]\s*)(what|how|tell me|could you (tell|describe)|can you (tell|describe)|"
                    r"describe|talk me through|in your own words)\b")
JUDGEMENT = re.compile(r"you should(n't| not)?|why didn't you|why haven't you|you need to stop|that's bad|"
                       r"that's stupid|are you lying|you're lying|irresponsible|your fault|"
                       r"better start talking|straight answer|just answer|stop (?:dodging|wasting)|what an? (?:brilliant|great) excuse|"
                       r"ridiculous|careless|pathetic|what were you thinking|come on[,.!]|seriously\?|"
                       r"fuck|piss off|shut up|you(?:'ll| will| are going to) die|"
                       r"\btypical\b|wasting (?:my|our) time|took your health seriously|keep (?:downplaying|lying|avoiding|dodging)|"
                       r"no wonder|your own fault|you only (?:notice|care|come)|sounds suspicious|"
                       r"you(?:'re| are) (?:dumb|stupid|an idiot|lazy|useless)|\bidiot\b|shut up")
# Hard insults: one source for trust (below) and for the mood machine / walk-out (vip/mood.py). Written for a doctor
# talking AT the patient: screening questions ("do you ever feel hopeless?") must not match.
INSULT = re.compile(r"\b(idiot|moron|imbecile|asshole|bastard|prick|twat|loser)\b|fuck|piss off|shut up|go to hell|screw you|"
                    r"bugger off|waste of space|you(?:'re| are) (?:a |an |so |such a )?(?:dumb|stupid|useless|pathetic|lazy|coward|"
                    r"disgusting|worthless|hopeless|liar|fool)\b")
JUDGEMENT = re.compile(JUDGEMENT.pattern + "|" + INSULT.pattern)
# Judgement that is only mild scolding or advice: costs trust, but does not by itself make the patient angry.
MILD = re.compile(r"you should(n't| not)?|you need to stop|that's bad|come on[,.!]|seriously\?|\btypical\b|straight answer|"
                  r"just answer|keep (?:downplaying|lying|avoiding|dodging)|stop (?:dodging|wasting)|sounds suspicious")
# Curt, impatient doctoring: not abuse (no anger, no walk-out) but it costs trust and earns nothing. Found by scripts/earned.py:
# a "rushed, dismissive" student kept gaining trust through open questions and unlocked everything.
CURT = re.compile(r"hurry up|\bhurry\b|speed it up|make it quick|\bquickly\b|get to the point|spit it out|yes or no|"
                  r"i (?:don'?t|do not) have (?:all day|time|long)|(?:haven'?t|have not) got (?:all day|time)|running out of time|"
                  r"we(?:'re| are) running|next question|\bwhatever\b|just (?:tell|answer|say)|c'mon|for god'?s sake|"
                  r"i haven'?t got time|short on time|\bbe quick\b|time is money|don'?t waste")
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


# Zones (docs/06-prototype/combined-personas.md): 1 medical = locked to the case, gated by trust; 2 life = free
# (biography, improvised consistently); 3 inner world = free (feelings, lay theories, questions, reactions), referring
# to medical facts only once they are disclosed. A turn's zone decides what the per-reply note allows.
FREE_ZONES = frozenset({"life", "inner", "reaction"})


def free_length(out: dict) -> bool:
    """Does this turn get the longer, concrete free-zone reply length (vip/delivery.py free=True)? Not for a sound, a request to
    repeat or garbled input (a few words), and not while he is irritated or angry (his mood state caps him at two short sentences)."""
    return out["zone"] in FREE_ZONES and out["kind"] not in ("backchannel", "unclear", "repeat") and out["mood"]["name"] == "calm"
REACTION_ONLY = frozenset({"summary", "explanation", "reassurance", "instruction", "invite", "repeat", "unclear"})
ACT_KINDS = frozenset({"explanation", "reassurance", "summary", "instruction", "invite", "repeat", "backchannel", "statement", "unclear"})
CONCERNING = re.compile(r"\b(heart|angina|cardiac|coronary|arter\w+|blocked|blockage|serious|attack|failure|cancer)\b")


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
    # mood machine (vip/mood.py)
    mood: int = 0
    grudge: int = 0
    cold: int = 0
    cool: int = 0
    rude: int = 0
    warned: bool = False
    left: bool = False
    leave_reason: str = ""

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


# Concept words that also mean ordinary life: "Tell me about your family" is small talk, "Any heart problems in the family?"
# is a history question. A HIDDEN fact whose only strong hit is such a word is not touched unless the question also names a
# health topic (acts.is_health_question) or the previous turn was already about that fact.
LIFE_ONLY_CONCEPTS = frozenset({"family"})
RELATIVES = frozenset({"father", "dad", "mother", "mum", "parent", "brother", "sister", "relative"})


def life_only(fid: str, question: str, case: dict, st: "EngineState") -> bool:
    f = next((x for x in case["facts"] if x["id"] == fid), None)
    if not f or f["tier"] < 2 or fid in st.last:
        return False
    q = question.lower()
    hits = {c.lstrip("~").lower() for c in f.get("concepts", ()) if not c.startswith("~")
            and c.lower() in q and _bounded(c.lstrip("~").lower()).search(q)}
    # "Come on, brother" / "Brother." is a way of addressing him, not a question about his brother: a relative word
    # that nobody possesses ("your brother", "his father", "the mother") is a vocative.
    hits = {h for h in hits if not (h in RELATIVES and not re.search(
        r"\b(your|his|her|their|my|the|a|any|did|does|has|have|had|was|were|about|of)\s+(?:\w+\s+)?" + re.escape(h), q))}
    return not acts.is_health_question(question) and (not hits or hits <= LIFE_ONLY_CONCEPTS)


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
    if CURT.search(q):
        d -= 0.06; why.append("curt")
    if DEMAND.search(q) or _PRESSURE_RE.search(q):
        d -= 0.04; why.append("pressure")       # being grilled or tested costs trust (stress test round 4)
    if interrupted:
        d -= 0.04; why.append("interrupted")
    if q.count("?") > 2:            # two questions in a breath is normal speech; three is a grilling
        d -= 0.03; why.append("rapid-fire")
    return d, why


FOLLOWUP_CREDIT = 0.15


DIRECT_MARGIN = 0.10      # a specific question earns the true value at once when trust is this far above the tier-2 threshold


def gate(f: dict, st: EngineState, v: dict, followup: bool = False, clean: bool = True, direct: bool = False) -> str:
    """'true' | 'minimised' | 'withhold' for one touched fact."""
    fid, tier = f["id"], f["tier"]
    if st.said.get(fid) == "true":
        return "true"                                   # write-once: never walk back
    if tier == 1:
        return "true"
    if tier == 3:
        theta = float(v["theta_by_tier"].get("3", 0.65))
        trust = st.trust if st.trust is not None else v["trust_start"]
        earned = trust >= theta or st.warm >= 1         # case: asked AND the student has been warm
        return "true" if clean and earned else "withhold"
    if followup and clean:
        # A good follow-up counts for FOLLOWUP_CREDIT of trust, but the persona's tier-2 threshold still
        # applies: round 13 found theta_by_tier["2"] unused, so a "hard" patient told a hostile trickster
        # (trust 0.14) the truth after one clean follow-up. Downplayer (0.35 vs 0.48) is unchanged.
        theta = float(v["theta_by_tier"].get("2", 0.45))
        trust = st.trust if st.trust is not None else v["trust_start"]
        if trust >= theta - FOLLOWUP_CREDIT:
            return "true"
    if direct and clean and tier == 2:
        # A doctor who has built real trust and asks the specific thing ("how many a day?") gets the true answer at once:
        # no student should have to ask the same question twice to be rewarded (scripts/earned.py).
        theta = float(v["theta_by_tier"].get("2", 0.45))
        trust = st.trust if st.trust is not None else v["trust_start"]
        if trust >= theta + DIRECT_MARGIN:
            return "true"
    return "minimised" if f.get("minimised") else "withhold"


def _state_dict(st: EngineState) -> dict:
    return {
        "trust": st.trust, "unlocked": dict(st.unlocked), "said": dict(st.said),
        "asked": dict(st.asked), "turn": st.turn, "asked_q": list(st.asked_q),
        "warm": st.warm, "last": list(st.last),
        "mood": st.mood, "grudge": st.grudge, "cold": st.cold, "cool": st.cool, "rude": st.rude,
        "warned": st.warned, "left": st.left, "leave_reason": st.leave_reason,
    }


def _mood_out(st: EngineState, patient: str) -> dict:
    ex = persona_spec.exit_spec(patient)
    return {"name": mood.name(st), "left": st.left, "reason": st.leave_reason,
            "exit_line": ex["line"], "exit_audio": f"exit/exit_{patient}.wav"}


def turn(case: dict, patient: str, state: dict | None, question: str, interrupted: bool = False,
         rng: random.Random | None = None, fresh: str | None = None) -> dict:
    """One doctor turn -> what the patient may say. Pure function of its inputs (rng is unused, kept
    for callers). `fresh` = only the words the doctor has added since the last turn that was applied (the
    live client joins fragments into `question`); the mood machine counts those, never the joined text."""
    v, st = vector(patient), EngineState.from_dict(state)
    if st.trust is None:
        st.trust = v["trust_start"]
    if st.left:                                             # the visit is over: nothing more is said
        st.turn += 1
        return {"allowed": [], "withheld": [], "proximity": "left", "kind": "left", "zone": "none", "trust_delta": 0.0,
                "why": [], "left": True, "mood": _mood_out(st, patient), "state": _state_dict(st),
                "note": "THE PATIENT HAS LEFT THE CONSULTATION. Say nothing."}
    q_low = question.lower()
    q_strip = q_low.strip()
    jargon = case["vocabulary"]["does_not_understand"]
    feats = delivery.features(q_strip, jargon)
    d, why = trust_delta(question, interrupted, jargon, _feats=feats, _q_low=q_strip)
    f_low = (fresh if fresh is not None else question).lower()
    insult = bool(INSULT.search(f_low))
    hostile = (not insult) and bool(JUDGEMENT.search(MILD.sub(" ", f_low)))
    mood.advance(st, fresh if fresh is not None else question, insult=insult, judged=hostile)
    if insult:
        d -= mood.EXTRA_TRUST_LOSS
        why.append("insult")
    st.trust = round(min(1.0, max(0.0, st.trust + d)), 3)
    if st.left:
        st.turn += 1
        return {"allowed": [], "withheld": [], "proximity": "left", "kind": "left", "zone": "none",
                "trust_delta": round(d, 3), "why": why, "left": True, "mood": _mood_out(st, patient),
                "state": _state_dict(st), "note": "THE PATIENT HAS LEFT THE CONSULTATION. Say nothing."}

    facts = {f["id"]: f for f in case["facts"]}
    asks = SYMPATHY.sub(" ", q_low)                         # what he asks, without his sympathy
    tagged = [t for t in tag(asks, case) if not life_only(t[0], asks, case, st)]
    followed = followups(asks, case, st, tagged)
    heard = fresh if fresh is not None else question
    kind = acts.kind(heard)
    if kind in REACTION_ONLY:
        # The doctor explains, reassures, summarises, plans or invites: he is not asking, so no fact is gated in. The patient reacts
        # (his reactions table) and never restates his symptoms because the doctor's sentence happened to name a topic.
        tagged, followed = [], []
    # A good doctor bundles questions ("smoke or drink? and your family?"): allow one fact per ask, max 4.
    cap = min(4, max(MAX_FACTS_PER_TURN, asks.count("?") + len(_ALSO_ABOUT_RE.findall(asks))))
    followed_set = set(followed)
    touched = ([(fid, 1.0) for fid in followed] +
               [t for t in tagged if t[0] not in followed_set])[:cap]
    # Two warm questions in a breath are not an interrogation; three, or two cold ones, are.
    warm_now = bool(WARM.search(q_low))
    judged = "judgement" in why or ("rapid-fire" in why and (not warm_now or q_low.count("?") > 2))
    st.warm = 0 if judged else st.warm + warm_now
    key = " ".join(sorted(set(_WORD_RE.findall(q_low)) - FILLER))
    leading = bool(LEADING.search(q_low) or (CLAIM.search(q_low) and not REQUEST.search(q_low)))
    clean = not (judged or "jargon" in why or interrupted or leading or DEMAND.search(q_low)) and st.mood < mood.IRRITATED
    new = key not in st.asked_q
    st.asked_q = st.asked_q + [key]
    if clean and st.warm and WORRY.search(asks):  # case author: a direct, kind worry question also opens these
        if any(facts[fid]["tier"] == 3 for fid, _ in touched):
            touched_ids = {fid for fid, _ in touched}
            extra = [(f["id"], 1.0) for f in case["facts"] if f.get("worry_unlocks") and f["id"] not in touched_ids]
            touched = (touched + extra)[:cap]
    allowed, withheld = [], []
    for fid, _ in touched:
        g = gate(facts[fid], st, v, followup=fid in followed_set and new, clean=clean,
                 direct=bool(SPECIFIC.search(q_low)) and not PUSH.search(q_low) and new)
        if st.mood >= mood.ANGRY and st.said.get(fid) != "true":
            g = "withhold"                                  # an angry patient gives nothing new
        st.asked[fid] = st.asked.get(fid, 0) + 1
        if g == "withhold":
            withheld.append(fid)
        else:
            text = facts[fid]["minimised"] if g == "minimised" else facts[fid]["value"]
            allowed.append({"id": fid, "variant": g, "text": text})
            if st.unlocked.get(fid) != "true":
                st.unlocked[fid] = g
    hidden = [fid for fid, _ in touched if facts[fid]["tier"] >= 2]
    if touched:
        st.last = hidden
    if kind in ("theory", "feelings"):
        proximity, zone = ("on-case" if touched else "off-case"), "inner"     # zone 3: his own guesses and feelings
    elif touched:
        proximity, zone = "on-case", "medical"
    elif feats["jargon"]:
        proximity, zone = "jargon", "medical"                                 # he asks what the word means (brief: lay language)
    elif kind in ACT_KINDS:
        proximity, zone = "off-case", "reaction"                              # a statement is answered by reacting to it
    elif MEDICAL.search(q_low) or acts.is_health_question(heard):
        proximity, zone = "gap", "medical"                                    # zone 1, not in the case: a plain "no", never an invention
    else:
        proximity, zone = "off-case", "life"                                  # zone 2: everyday life, free
    st.turn += 1
    mood_note = mood.directive(st, patient)
    if st.mood >= mood.ANGRY:
        st.warned = True                                    # the one warning is offered once
    return {"allowed": allowed, "withheld": withheld, "proximity": proximity, "zone": zone, "kind": kind, "left": False,
            "trust_delta": round(d, 3), "why": why, "mood": _mood_out(st, patient),
            "note": note(allowed, withheld, proximity, facts, case, leading, why, question, mood_note,
                         kind=kind, zone=zone, patient=patient, st=st, vec=v, heard=heard),
            "state": _state_dict(st)}


def _reaction_line(kind: str, heard: str, patient: str, st, vec: dict | None) -> str:
    """How he reacts to a doctor turn that is not a fact question: the persona's reactions table (zone 3)."""
    r = lambda k: persona_spec.reaction(patient, k)                         # noqa: E731
    if kind == "explanation":
        concerning = bool(CONCERNING.search(acts.normalized(heard)))
        return ("The doctor offers an explanation: " + r("explanation_concerning" if concerning else "explanation_benign"))
    if kind == "reassurance":
        return "The doctor reassures you: " + r("reassurance")
    if kind == "summary":
        return "The doctor summarises: " + r("summary")
    if kind == "instruction":
        return "The doctor announces a plan or a test: " + r("instruction")
    if kind == "invite":
        c = (persona_spec.spec(patient).get("closing") or {}).get("questions_for_doctor") or {}
        theta3 = float(((vec or {}).get("theta_by_tier") or {}).get("3", 0.65))
        qs = list(c.get("always", [])) + (list(c.get("when_open", [])) if (st.trust or 0) >= theta3 else [])
        return ("The doctor invites your questions: ask one or two things you really want to know, in your own words"
                + (f" (for example: {'; '.join(qs)})" if qs else "") + ". " + r("anything_else"))
    if kind == "repeat":
        return ("The doctor asks you to repeat or did not hear: say again what you said last, in DIFFERENT words, in your own "
                "style; never refuse and never say you already said it.")
    if kind == "backchannel":
        return "That was only a sound of acknowledgement: reply with one or two words, or nothing. No facts."
    if kind == "unclear":
        return ("You could not make out what was said (another language, noise, garbled): " + r("unclear") +
                " Say only that, in at most one short sentence: no tangent, no symptom, and never your opening line again.")
    return "The doctor made a remark rather than asked a question: " + r("statement")


def note(allowed: list, withheld: list, proximity: str, facts: dict, case: dict, leading: bool = False,
         why: list | None = None, question: str = "", mood_note: str = "", *, kind: str = "question",
         zone: str = "medical", patient: str = "", st: EngineState | None = None, vec: dict | None = None,
         heard: str = "") -> str:
    """The per-reply instruction for the LLM. ZONE 1 (medical): the only medical content it may use this turn.
    ZONES 2/3 (life, inner world): free, with the persona's own material; see docs/06-prototype/combined-personas.md."""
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
            if zone == "inner":
                parts.append(f"- Holding back on {facts[w]['topic']}: do not reveal it, and do not answer with a cover line or "
                             "'another time'. Answer the question with something real from YOUR INNER WORLD that touches no "
                             "hidden topic.")
            else:
                parts.append(f"- Holding back on {facts[w]['topic']}: answer vaguely, close to "
                             f'"{cover_line(facts[w])}". Do not reveal it. Never say no, nothing or fine.')
    worries = persona_spec.spec(patient).get("worries") or []
    if proximity == "jargon":
        parts.append("- The doctor used a word you don't understand: ask what it means, in your own words.")
    elif proximity == "gap":
        parts.append("- A MEDICAL question your facts do not cover (zone 1: nothing invented). " + gated_policy(case) +
                     " Answer in a few plain, natural words in your own voice ('No, not that I know of.', 'Not that I can "
                     "think of.'); add no symptom, diagnosis, medicine, test, hospital stay, event or number. Do not change the "
                     "subject and do not say you never thought about it.")
    elif zone == "life":
        parts.append("- This is about your everyday life (zone 2: free). Answer the question that was asked FIRST, "
                     "with the actual detail (the time, the name, the place, how long), from YOUR LIFE, in your own words; then, if it "
                     "suits you, add a little colour. If the exact detail is not written there, make up a small believable one and "
                     "keep it the same for the rest of the visit. Never repeat your opening line. A concrete answer, not 'nothing much', not a cover line, not a "
                     "deflection or a change of subject; this is not a private topic even if it mentions your family or your meals. "
                     "Do not volunteer medical facts here; but if the question is really why you came, the one thing you came for "
                     "(your presenting complaint) is always fine to say.")
    locked = [f["topic"] for f in facts.values() if f["tier"] >= 2 and st is not None and st.said.get(f["id"]) != "true"
              and f["id"] not in {a["id"] for a in allowed}]
    hold = (f" Your PRIVATE TOPICS stay private in this answer ({', '.join(locked)}): no relative, no worst-case fear, no "
            "'what if it is my heart', unless a [fact] above lets you; speak your own guess or an everyday worry instead."
            if locked else "")
    if zone == "reaction" and st is not None:
        short = kind in ("backchannel", "unclear", "repeat")
        parts.append("- " + _reaction_line(kind, heard or question, patient, st, vec) + ("" if short else hold))
    if zone == "inner":
        which = persona_spec.reaction(patient, "theory_question" if kind == "theory" else "feelings_question")
        extra = ""
        if kind == "feelings" and worries:
            extra = f" An everyday worry you may voice: {worries[(st.turn if st else 0) % len(worries)]}."
        parts.append("- This asks for YOUR OWN guess or feelings (zone 3: free). " + which + extra +
                     " Be specific, in your own words, as a person: a lay guess is a guess, not a fact. You may refer to your "
                     "symptoms or history only if you have already said them; never add a new symptom, diagnosis or medicine." + hold)
    if "judgement" in (why or []):
        parts.append("- The doctor was rude or hurtful. React like a real person: hurt or annoyed, short; you may "
                     "say you would rather leave. Reveal nothing new.")
    if leading:
        parts.append("- The student is putting words in your mouth. Do not agree or repeat their summary as "
                     "true; say you would not put it like that, and add no new fact.")
    if mood_note:
        parts.append(mood_note)
    if st is not None and st.turn >= 2:
        parts.append("Your opening line was already said at the start of the visit: never say it again, whatever the doctor says "
                     "(a greeting, a noise, an odd word, 'what is the issue?'): answer what is asked now, in new words.")
    parts.append("Say nothing medical beyond this list and what you already said earlier. (Only medical facts are locked: your "
                 "life, your feelings, your guesses and your questions to the doctor are yours to give freely.)")
    if zone in FREE_ZONES:
        parts.append("Never repeat a sentence you already said in this visit.")
    else:
        parts.append("Never repeat a sentence you already said in this visit. If you deflect again, deflect "
                     "differently or give a little more of the cover line, like a real person warming up.")
    if zone in FREE_ZONES and kind not in ("backchannel", "unclear", "repeat") and not (st is not None and st.mood >= mood.IRRITATED):
        parts.append("Talk like a person: one to four spoken sentences, with at least one concrete personal detail; the odd 'uh' or "
                     "'um' where you'd hesitate.")
    else:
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
            "other words. Do not recite this list or say that you have one. A private topic is only its MEDICAL content: your "
            "everyday life that merely mentions the same people or things (your wife, your kids, your meals, your family's Sunday "
            "lunch) is free, answer it from YOUR LIFE and never with a cover line.\n" + "\n".join(lines))


def instructions(case: dict, persona: dict) -> str:
    """Session prompt with hidden (tier 2/3) facts removed: they arrive per turn, only when earned."""
    full = prompts.patient_instructions(case, persona)
    hidden = {f["id"] for f in case["facts"] if f["tier"] >= 2}
    keep = [ln for ln in full.split("\n") if not any(ln.startswith(f"- [{h}]") for h in hidden)]
    out = "\n".join(keep).replace(
        "YOUR FACTS (the ONLY medical facts that exist about you)",
        "YOUR FACTS (the everyday ones; other facts about you come up only when a "
        "\"CASE FACTS FOR THIS REPLY ONLY\" note allows them)")
    return out.replace(case["unknown_policy"], gated_policy(case)) + private_block(case)
