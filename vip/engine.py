"""Patient engine: the case is the single source of truth; the patient may downplay, never invent.

Pattern borrowed from the resume pipeline (docs/04-plan/patient-engine-from-resume-pipeline.md):
fact ledger (case JSON) -> per-turn gate (have / bridge / gap) -> one LLM call that may use ONLY the
allowed facts in their allowed phrasing -> deterministic validator (vip/validate.py) -> said ledger.

State across turns (echoed by the client, so the server stays stateless):
  trust      0..1, rises with open questions, empathy, plain language; falls with jargon,
             judgement, interruptions, rapid-fire questions
  unlocked   fact id -> variant the doctor has earned ("true" | "minimised")
  said       fact id -> variant actually spoken (write-once: never contradicted later)
  asked      fact id -> times the doctor has asked about it (a follow-up earns the true value)

Persona = parameter vector in personas.json: trust_start, theta_by_tier, bluff, openness, ...
Same case + different vector = same facts, different person.
"""

from __future__ import annotations

import random
import re
from dataclasses import asdict, dataclass, field, fields

from vip import delivery, prompts

MAX_FACTS_PER_TURN = 2
OPEN_Q = re.compile(r"(^|[.,!?]\s*)(what|how|tell me|could you (tell|describe)|can you (tell|describe)|"
                    r"describe|talk me through|in your own words)\b", re.I)
JUDGEMENT = re.compile(r"you should(n't| not)?|why didn't you|why haven't you|you need to stop|that's bad|"
                       r"that's stupid|are you lying|you're lying|irresponsible|your fault", re.I)
# Closed list of medical words: a doctor question containing one but touching no case fact is a
# "gap" (answer with unknown_policy); a patient reply containing one not in the case is a violation.
MEDICAL = re.compile(r"\b(pain|ache|symptom|cough|fever|rash|vomit|nausea|dizz|faint|bleed|blood|urine|"
                     r"bowel|stool|headache|vision|numb|tingl|weak|swell|lump|weight|appetite|sleep|tired|"
                     r"fatigue|medic|tablet|pill|drug|allerg|operation|surgery|diabetes|asthma|cancer|"
                     r"stroke|seizure|infection|virus|vaccin|pregnan|period|anxiety|depress|mood|x-ray|scan)",
                     re.I)


@dataclass
class EngineState:
    trust: float | None = None
    unlocked: dict = field(default_factory=dict)
    said: dict = field(default_factory=dict)
    asked: dict = field(default_factory=dict)
    turn: int = 0

    @classmethod
    def from_dict(cls, d: dict | None) -> "EngineState":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (d or {}).items() if k in names})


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


# ---------- case lint (lint_profile equivalent) ----------
NUM = re.compile(r"\b(\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
                 r"fifteen|twenty|thirty|forty|fifty|sixty|half|dozen)\b", re.I)
WORDNUM = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
           "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "fifteen": "15",
           "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "half": "0.5",
           "dozen": "12"}


def numbers(text: str) -> set[str]:
    return {WORDNUM.get(n.lower(), n.lower()) for n in NUM.findall(text or "")}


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
            out.append(f"warn: {fid}: tier-2 fact without a minimised phrasing (below trust it is withheld)")
    return out


# ---------- per-turn logic ----------
def _bounded(concept: str) -> re.Pattern:
    """Concept may not be glued to a preceding letter ("eat" must not match "weather"); endings are
    allowed so stems work ("smok" = smoking). Same idea as the resume pipeline's rerank_jobs._bounded."""
    return re.compile(r"(?<![a-z])" + re.escape(concept), re.I)


def tag(question: str, case: dict) -> list[tuple[str, float]]:
    """Facts the question touches, best first: (fact id, score). Strong concept = 1, weak ("~") = 0.4.
    Diminishing returns as in the resume matcher: a second fact must carry a strong match of its own,
    so generic words ("problem", "feel") never drag in an extra fact."""
    q, scores = question.lower(), []
    for f in case["facts"]:
        sc = 0.0
        strong = False
        for c in f.get("concepts", []):
            weak = c.startswith("~")
            if _bounded(c.lstrip("~")).search(q):
                sc += 0.4 if weak else 1.0
                strong |= not weak
        if sc:
            scores.append((f["id"], round(sc, 2), strong))
    scores.sort(key=lambda s: -s[1])
    picked = [s for i, s in enumerate(scores) if i == 0 or s[2]]
    return [(fid, sc) for fid, sc, _ in picked]


def trust_delta(question: str, interrupted: bool, jargon) -> tuple[float, list[str]]:
    q, why, d = question.strip(), [], 0.0
    f = delivery.features(q, jargon)
    if f["empathy"]:
        d += 0.06; why.append("empathy")
    if OPEN_Q.search(q):
        d += 0.03; why.append("open question")
    if f["jargon"]:
        d -= 0.05; why.append("jargon")
    if JUDGEMENT.search(q):
        d -= 0.08; why.append("judgement")
    if interrupted:
        d -= 0.04; why.append("interrupted")
    if q.count("?") > 1:
        d -= 0.03; why.append("rapid-fire")
    return d, why


def gate(f: dict, st: EngineState, v: dict, rng: random.Random) -> str:
    """'true' | 'minimised' | 'withhold' for one touched fact."""
    fid, tier = f["id"], f["tier"]
    if st.said.get(fid) == "true":
        return "true"                                   # write-once: never walk back
    if tier == 1:
        return "true"
    theta = float(v["theta_by_tier"].get(str(tier), 0.5))
    trust = st.trust if st.trust is not None else v["trust_start"]
    if tier == 3:
        return "true" if trust >= theta else "withhold"
    mini = f.get("minimised")
    if trust < theta:
        return "minimised" if mini else "withhold"
    followup = st.asked.get(fid, 0) >= 1 or st.said.get(fid) == "minimised"
    if mini and not followup and rng.random() < float(v["bluff"]):
        return "minimised"                              # bluff = the pre-approved minimised phrasing
    return "true"


def turn(case: dict, patient: str, state: dict | None, question: str, interrupted: bool = False,
         rng: random.Random | None = None) -> dict:
    """One doctor turn -> what the patient may say. Pure function of its inputs (+ rng)."""
    rng = rng or random.Random()
    v, st = vector(patient), EngineState.from_dict(state)
    if st.trust is None:
        st.trust = v["trust_start"]
    jargon = case["vocabulary"]["does_not_understand"]
    d, why = trust_delta(question, interrupted, jargon)
    st.trust = round(min(1.0, max(0.0, st.trust + d)), 3)

    facts = {f["id"]: f for f in case["facts"]}
    touched = tag(question, case)[:MAX_FACTS_PER_TURN]
    allowed, withheld = [], []
    for fid, _ in touched:
        g = gate(facts[fid], st, v, rng)
        st.asked[fid] = st.asked.get(fid, 0) + 1
        if g == "withhold":
            withheld.append(fid)
        else:
            text = facts[fid]["minimised"] if g == "minimised" else facts[fid]["value"]
            allowed.append({"id": fid, "variant": g, "text": text})
            if st.unlocked.get(fid) != "true":
                st.unlocked[fid] = g
    if touched:
        proximity = "on-case"
    elif delivery.features(question, jargon)["jargon"]:
        proximity = "jargon"                       # he asks what the word means (brief: lay language)
    else:
        proximity = "gap" if MEDICAL.search(question) else "off-case"
    st.turn += 1
    return {"allowed": allowed, "withheld": withheld, "proximity": proximity, "trust_delta": round(d, 3),
            "why": why, "note": note(allowed, withheld, proximity, facts, case),
            "state": asdict(st)}


def note(allowed: list, withheld: list, proximity: str, facts: dict, case: dict) -> str:
    """The per-reply instruction for the LLM: the only medical content it may use this turn."""
    parts = ["CASE FACTS FOR THIS REPLY ONLY:"]
    if allowed:
        for a in allowed:
            how = (f'say only the downplayed version, in your own words: "{a["text"]}"' if a["variant"] == "minimised"
                   else f"you may say: {a['text']}")
            parts.append(f"- [{a['id']}] {how}")
    if withheld:
        topics = ", ".join(facts[w]["topic"] for w in withheld)
        parts.append(f"- Holding back on {topics}: deflect naturally (vague, a joke, change of subject); "
                     "do not reveal it and do not deny it.")
    if proximity == "jargon":
        parts.append("- The doctor used a word you don't understand: ask what it means, in your own words.")
    elif proximity == "gap":
        parts.append(f"- Not in your facts: {case['unknown_policy']}")
    elif proximity == "off-case":
        parts.append("- Small talk: answer from your everyday life, no medical content.")
    parts.append("Say nothing medical beyond this list and what you already said earlier.")
    return "\n".join(parts)


def instructions(case: dict, persona: dict) -> str:
    """Session prompt with hidden (tier 2/3) facts removed: they arrive per turn, only when earned."""
    full = prompts.patient_instructions(case, persona)
    hidden = {f["id"] for f in case["facts"] if f["tier"] >= 2}
    keep = [ln for ln in full.split("\n") if not any(ln.startswith(f"- [{h}]") for h in hidden)]
    out = "\n".join(keep).replace(
        "YOUR FACTS (the ONLY medical facts that exist about you)",
        "YOUR FACTS (the everyday ones; other facts about you come up only when a "
        "\"CASE FACTS FOR THIS REPLY ONLY\" note allows them)")
    return out
