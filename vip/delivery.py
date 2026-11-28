"""Voice delivery engine (Person A): persona traits + conversation state -> a plan for the next reply.

Why: a fixed "pause, then 'uh...', then answer" rhythm is a pattern listeners spot within a minute.
Each reply gets its own sampled plan instead: how it opens (straight answer, "uh", "um", "well", an
echo of the question, a sigh, a laugh), how long the gap is (drawn from real consultations), pace,
pitch, which word to stress, how long the answer is, and how guarded. The plan is sent to the realtime
model as a short temporary system note (see web/app.js), so it costs no extra round trip.

Integration contract (for evaluation metrics later): `Traits` are the persona's stable dials (0..1);
`State` is what changes during a consultation (trust, last opener, turn). Both arrive in
POST /api/voice/plan, so metrics can override any trait or the current trust without code changes.
Each plan also shades the patient's own voice a little (vip/voices.py).
Docs: docs/04-plan/voice-persona-delivery.md, docs/04-plan/voice-diversity.md.
"""

from __future__ import annotations

import json
import random
import re
import time
from dataclasses import asdict, dataclass, field, fields
from functools import lru_cache
from pathlib import Path

from vip import voices

voices.hydrate()  # patients added without voice settings get a fitting voice (vip/voices.py)

DATA = Path(__file__).resolve().parent / "data" / "voice_traits.json"

# Real patient reply gaps after a doctor's question (PriMock57, docs/05-research/turn-gaps.md):
# quantile -> ms. The p10 overlap is floored: the model cannot start before the question ends.
GAP_Q = [(0.10, 235), (0.25, 235), (0.50, 517), (0.75, 904), (0.90, 1353)]

SENSITIVE = re.compile(r"heart|father|dad|die|death|attack|serious|worr|scared|afraid|concern|"
                       r"smok|cigar|drink|alcohol|weight|tablet|forget|famil")
EMPATHY = re.compile(r"understand|sorry|must be|take your time|how do you feel|worr|concern|"
                     r"that sounds|it's okay|no rush|i see|safe space|won't judge|not (?:here to )?judg|"
                     r"tell me anything|here for you|here to help|comfortable|in good hands|you're not alone")


@dataclass
class Traits:
    """Stable persona dials, 0..1. Names match the planned evaluation metrics."""
    trust_start: float = 0.4  # trust in the doctor at the start of the visit (engine plan: trust_start)
    bluff: float = 0.5        # tendency to minimise, deflect or deny
    vocabulary: float = 0.2   # medical vocabulary (0 = lay person, 1 = clinician)
    openness: float = 0.4     # how readily he elaborates and volunteers
    anxiety: float = 0.3      # emotionality: stress, pitch, pace
    humour: float = 0.3       # jokes / deflection by humour
    verbosity: float = 0.4    # answer length
    voice: str = "ash"        # realtime voice id
    delivery: str = ""        # base voice notes (timbre, age, accent)
    age: int = 58             # years; drives voice choice and how early fatigue sets in
    speed: float | None = None  # base playback speed; None -> 1.0

    @classmethod
    def from_dict(cls, d: dict | None) -> "Traits":
        if not d:
            return cls()
        t = cls(**{k: v for k, v in d.items() if k in _TRAITS_FIELDS})
        for name in _TRAITS_FLOAT_FIELDS:
            v = getattr(t, name)
            if isinstance(v, (int, float)):
                setattr(t, name, min(1.0, max(0.0, float(v))))
        return t


_TRAITS_FIELDS = frozenset(f.name for f in fields(Traits))
_TRAITS_FLOAT_FIELDS = tuple(f.name for f in fields(Traits) if f.type in ("float", float))


@dataclass
class State:
    """What changes during the consultation. The client echoes it back each turn."""
    trust: float | None = None   # current trust; None -> Traits.trust_start. The patient engine
                                 # (docs/04-plan/patient-engine-from-resume-pipeline.md) will own it and send it here
    last_opener: str = ""
    turn: int = 0
    history: list = field(default_factory=list)  # last few openers, to avoid patterns
    voice: dict = field(default_factory=dict)    # voice shading memory: arousal, drift, last cues
    emotion: str = ""   # optional explicit emotion (avatar/engine name); else inferred from voice levels

    @classmethod
    def from_dict(cls, d: dict | None) -> "State":
        if not d:
            return cls()
        return cls(**{k: v for k, v in d.items() if k in _STATE_FIELDS})


_STATE_FIELDS = frozenset(f.name for f in fields(State))


_CACHE: dict = {"at": -1e9, "data": {}, "traits": {}}


def _voice_traits() -> dict:
    """voice_traits.json, re-read at most every 2 s: file access on Docker Desktop bind mounts costs
    tens of ms, too much for the reply hot path; edits still apply almost at once."""
    now = time.monotonic()
    if now - _CACHE["at"] > 2.0:
        _CACHE["data"] = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else {}
        _CACHE["at"] = now
        _CACHE["traits"].clear()
    return _CACHE["data"]


def persona_traits(patient: str, overrides: dict | None = None) -> Traits:
    """Traits for a patient, layered: voice_traits.json defaults (Person A) <- the persona entry in
    personas.json (voice, tts_instructions, and the engine's vector once Person B adds it: any key
    named like a Traits field, at top level or under "vector") <- overrides (e.g. live metrics)."""
    vt = _voice_traits()
    if not overrides:
        cached = _CACHE["traits"].get(patient)
        if cached is not None:
            return cached
    base = vt.get(patient, {})
    persona: dict = {}
    prof = voices.profile(patient) or {}
    auto = {k: prof[k] for k in ("voice", "speed", "age") if k in prof}
    try:
        from vip import prompts
        p = prompts.persona("patients", patient)
        persona = {**{k: v for k, v in p.items() if k != "vector"}, **p.get("vector", {})}
        if "tts_instructions" in p:
            persona["delivery"] = p["tts_instructions"]
    except KeyError:
        pass
    t = Traits.from_dict({**base, **persona, **auto, **(overrides or {})})
    if not overrides:
        _CACHE["traits"][patient] = t
    return t


def sample_gap(rng: random.Random, scale: float = 1.0) -> int:
    u = 0.10 + rng.random() * 0.80
    for (q0, g0), (q1, g1) in zip(GAP_Q, GAP_Q[1:]):
        if u <= q1:
            return round((g0 + (g1 - g0) * (u - q0) / (q1 - q0)) * scale)
    return round(GAP_Q[-1][1] * scale)


@lru_cache(maxsize=32)
def _lower_tuple(items: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(j.lower() for j in items)


def features(question: str, jargon: list[str] | tuple = ()) -> dict:
    """What about the doctor's turn shapes the reply. The client computes the same three flags with
    the patterns from /api/voice/plan (variants mode), so the logic lives here only."""
    q = question.lower()
    j_terms = _lower_tuple(jargon) if isinstance(jargon, tuple) else (j.lower() for j in jargon)
    return {"sensitive": bool(SENSITIVE.search(q)), "empathy": bool(EMPATHY.search(q)),
            "jargon": any(j in q for j in j_terms)}


def update_trust(trust: float, f: dict) -> float:
    """Small, explainable trust dynamics; the patient engine can replace this by sending `state.trust`."""
    trust += (0.06 if f.get("empathy") else 0) - (0.05 if f.get("jargon") else 0)
    return round(min(1.0, max(0.0, trust)), 3)


# Opener catalogue: name -> (instruction, base weight). Weights are reshaped by traits below.
OPENERS = {
    "direct": "Answer straight away, no filler.",
    "uh": 'Start with a short "uh" (a tiny hesitation), then answer.',
    "um": 'Start with "um..." and a real pause, as if searching for the words.',
    "well": 'Start with "Well..." as a hedge.',
    "echo": "Start by echoing two or three words of the question back, slightly rising, then answer.",
    "sigh": "Start with a small audible sigh or breath out, then answer.",
    "laugh": "Start with a short, slightly awkward laugh, then answer.",
    "deflect": "Start with a dry little joke or brush-off, then give the real answer.",
    "oh": 'Start with "Oh," as if mildly surprised by the question.',
}


# Reply length quantiles of real patients (PriMock57, docs/05-research/data/primock57_style.json): (cumulative share, words).
_WORD_Q = [(0.0, 1.0), (0.25, 2.0), (0.5, 6.0), (0.75, 15.0), (0.95, 40.0), (1.0, 70.0)]


def sample_words(rng: random.Random, scale: float = 1.0, floor: int = 1) -> int:
    """A reply length drawn from the real distribution (interpolated in log space), scaled, at least `floor` words."""
    import math
    u = rng.random()
    for (u0, w0), (u1, w1) in zip(_WORD_Q, _WORD_Q[1:]):
        if u <= u1:
            w = math.exp(math.log(w0) + (u - u0) / (u1 - u0) * (math.log(w1) - math.log(w0)))
            return max(floor, round(w * scale))
    return max(floor, round(_WORD_Q[-1][1] * scale))


def _opener_weights(t: Traits, sensitive: bool, long_gap: bool, trust: float) -> dict[str, float]:
    w = {
        "direct": 0.35 + 0.25 * (1 - t.anxiety) - (0.15 if sensitive else 0),
        "uh": 0.12 + 0.20 * t.anxiety,
        "um": (0.25 + 0.10 * t.anxiety) if long_gap else 0.02,  # "um" signals a longer delay (Clark & Fox Tree)
        "well": 0.08 + 0.20 * t.bluff,
        "echo": 0.10,
        "sigh": (0.15 if sensitive else 0.02) + 0.10 * t.anxiety,
        "laugh": (0.10 if sensitive else 0.02) + 0.10 * t.humour * (1 - trust),
        "deflect": (0.15 if sensitive else 0.03) * t.humour * t.bluff * 2,
        "oh": 0.06,
    }
    return {k: max(0.0, v) for k, v in w.items()}


def plan_turn(t: Traits, s: State, question: str = "", jargon: list[str] | tuple = (),
              rng: random.Random | None = None, feats: dict | None = None, free: bool = False) -> dict:
    """Plan the next reply. Pure function of (traits, state, question features, rng).
    free=True: the question is about his life or inner world (zones 2/3, vip/engine.py), not a case fact. The
    1-3-word cap fitted real answers to medical closed questions (PriMock57), but it flattened every life answer
    into "Maybe a quiet one.", so free replies get a sentence or two with one concrete detail instead."""
    rng = rng or random.Random()
    f = feats if feats is not None else features(question, jargon)
    trust = update_trust(t.trust_start if s.trust is None else s.trust, f)
    sensitive = f["sensitive"]

    # Gap: real distribution, nudged by persona. Anxious people answer a bit quicker; a bluffer
    # buys time on sensitive questions. Sensitivity mostly shows inside the answer, not in the gap.
    scale = 1.0 - 0.15 * t.anxiety + (0.20 * t.bluff if sensitive else 0.0)
    gap = sample_gap(rng, scale)
    long_gap = gap > 800

    w = _opener_weights(t, sensitive, long_gap, trust)
    for recent in s.history[-2:]:          # never the same opener twice in a row, rarely within 3
        if recent in w:
            w[recent] *= 0.0 if recent == s.last_opener else 0.35
    opener = rng.choices(list(w), weights=list(w.values()))[0]

    notes = [OPENERS[opener]]
    # Prosody: at most two cues, so it stays natural rather than acted.
    cues = []
    if rng.random() < 0.6:
        cues.append("Stress the one word in your answer that matters most.")
    if sensitive and t.anxiety > 0.5:
        cues.append("Your pitch rises a little and you speed up on the worrying part.")
    elif sensitive and t.bluff > 0.5:
        cues.append("Say the key fact quickly and flatly, as if it were nothing, then trail off.")
    if rng.random() < 0.15 + 0.35 * t.anxiety:
        cues.append('Add one small "uh" or restart in the middle of a sentence.')
    notes += cues[:2]
    # The patient's own voice, shaded for this moment. A worry cue above already sets the pace.
    paced = any("speed up" in c or "quickly" in c for c in cues[:2])
    shade = voices.vary(anxiety=t.anxiety, trust=trust, age=t.age, speed=t.speed or 1.0, turn=s.turn,
                        sensitive=sensitive, empathy=bool(f.get("empathy")), memory=s.voice, rng=rng,
                        skip=("pace",) if paced else ())
    notes.append("Your voice right now (still clearly the same voice, only slightly changed): "
                 + "; ".join(shade["cues"]) + ".")
    emo = voices.emotion_of(shade["levels"], sensitive, trust, s.emotion)
    speed = shade["speed"]
    if emo:
        e = voices.catalog()["emotions"][emo]
        notes.append(e["text"])
        speed = round(min(voices.REPLY_SPEED[1], max(voices.REPLY_SPEED[0], speed * (1 + 0.5 * (e["speed"] - 1)))), 2)
    dis = voices.catalog()["disfluency"][voices.disfluency_level(
        anxiety=t.anxiety, trust=trust, age=t.age, arousal=shade["levels"]["arousal"])]
    if dis and not any("uh" in c for c in cues[:2]):
        notes.append(dis)

    # Length: a target sampled from how real patients answer (PriMock57 quartiles 2 / 6 / 15 words, 38% of turns <= 3 words),
    # scaled by this persona's verbosity and openness and by the current trust. A number is obeyed far better than "one short
    # sentence" (stress runs: medical answers sat at a median of 13 words, real 6). Free zones (life, inner world) are longer.
    scale = (0.6 + 1.4 * t.verbosity) * (0.8 + 0.3 * t.openness) * (0.85 + 0.3 * trust)
    words = sample_words(rng, scale * (2.2 if free else 1.0), floor=10 if free else 1)
    if words <= 3:
        notes.append("Reply in 1 to 3 words only (e.g. 'Yeah.', 'Not really.', 'Tuesday morning.').")
    else:
        notes.append(f"Length of this reply: about {words} words" + (", with one concrete personal detail." if free else ": answer only the part asked."))
    level = "low" if trust < 0.35 else "medium" if trust < 0.65 else "high"
    notes.append(f"Your trust in this doctor is {level}; let that shape how much you share.")
    if t.vocabulary < 0.4:
        notes.append("Use only everyday words.")

    directive = "DELIVERY FOR THIS REPLY ONLY: " + " ".join(notes)
    hist = (s.history + [opener])[-4:]
    return {"directive": directive, "gap_ms": gap, "opener": opener, "sensitive": sensitive, "words": words,
            "speed": speed, "emotion": emo, "voice_levels": shade["levels"],
            "state": {"trust": trust, "last_opener": opener, "turn": s.turn + 1, "history": hist,
                      "voice": shade["memory"], "emotion": ""}}


def plan_variants(t: Traits, s: State, jargon: list[str] | tuple = (), rng: random.Random | None = None) -> dict:
    """All 8 plans (sensitive x empathy x jargon) for the next reply, fetched before the transcript
    exists so choosing one costs nothing on the reply path. Key: "sej" as 0/1, e.g. "100"."""
    rng = rng or random.Random()
    out = {}
    for k in range(8):
        f = {"sensitive": bool(k & 4), "empathy": bool(k & 2), "jargon": bool(k & 1)}
        out[f"{int(f['sensitive'])}{int(f['empathy'])}{int(f['jargon'])}"] = plan_turn(t, s, rng=rng, feats=f)
    return {"variants": out,
            "patterns": {"sensitive": SENSITIVE.pattern, "empathy": EMPATHY.pattern, "jargon": list(jargon)}}
