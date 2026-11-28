"""Human patient avatar specification, 16-state expression library, asymmetric FACS & adaptive trust engine.

Bridges persona traits (`vip/delivery.py`, `vip/data/personas.json`) and the Patient Engine
(`vip/engine.py`) to the browser WebGL2 Video-Call Patient Avatar SDK (`web/avatar-sdk.js`).

Design goals:
- Pure Python, deterministic, <0.1 ms per call (safe on the live-voice hot path).
- 16 rich clinical & human expressions (`attentive`, `guarded`, `wry_deflecting`, `anxious`, `puzzled`,
  `skeptical`, `in_pain`, `frustrated`, `surprised`, `exhausted`, `tearful`, `ashamed`, `vulnerable`,
  `relieved`, `warm_laugh`, `thinking`), plus arbitrary multi-emotion blending (`emotion_mix`),
  `expression_intensity` scaling, and direct per-channel `facs_overrides`.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields
from functools import lru_cache

from vip import delivery, prompts

OPEN_QUESTION = re.compile(
    r"^\s*(what|how|tell me|walk me|describe|could you tell|can you tell|in your own words|anything else)"
)
JUDGEMENTAL = re.compile(
    r"\b(why didn't you|you should have|bad habit|too much|seriously\?|really\?|still smoking|your fault)\b"
)
CHEST_SYMPTOM_WORDS = re.compile(r"\b(chest|tight|band|pain|arm|stairs|breath|squeeze|heavy|ache|crush|hurt|sharp)\b")
SKEPTICAL_WORDS = re.compile(r"\b(are you sure|really think|doubt|just stress|pulled muscle|necessary)\b")
FRUSTRATED_WORDS = re.compile(r"\b(already told|already said|listen|hurry|interrupt|again\?)\b")
SURPRISED_WORDS = re.compile(r"\b(hospital|ambulance|emergency|admit|heart attack|urgent|right now)\b")
FATIGUE_WORDS = re.compile(r"\b(tired|exhausted|worn out|sleep|drained|early shift|long hours)\b")
RECALL_WORDS = re.compile(r"\b(when exactly|how many times|what day|which tablet|dose|how long ago)\b")

CHEST_DISTRESS = {"cc_tight", "radiation", "breathless"}
DEEP_FEAR_FACTS = {"family_hx", "ice"}
SHAME_FACTS = {"smoking", "bp_meds", "exercise_diet"}

DEFAULT_THETA = {"1": 0.0, "2": 0.48, "3": 0.70}

MALE_ANCHORS = [(26, "male_26"), (58, "male_58"), (76, "male_76")]
FEMALE_ANCHORS = [(26, "female_26"), (45, "female_45"), (76, "female_76")]

# Canonical 16-expression FACS + head-pose + gaze prototypes for flexible presetting & blending
EXPRESSION_PROTOTYPES: dict[str, dict] = {
    "attentive": {
        "au1": 0.05, "au2": 0.08, "au4": 0.04, "au5": 0.06, "au6": 0.10, "au7": 0.04,
        "au9": 0.0, "au12": 0.12, "smirk": 0.0, "au14": 0.0, "au15": 0.0, "au17": 0.0,
        "au18": 0.0, "au20": 0.0, "au23": 0.0, "au26": 0.0, "au38": 0.0, "au43": 0.0,
        "brow_asym": 0.0, "tear_film": 0.0, "yaw": 0.0, "pitch": 0.5, "roll": 0.8, "gaze": [0.0, 0.0],
    },
    "guarded": {
        "au1": 0.06, "au2": 0.0, "au4": 0.46, "au5": 0.0, "au6": 0.0, "au7": 0.36,
        "au9": 0.0, "au12": 0.0, "smirk": 0.08, "au14": 0.32, "au15": 0.12, "au17": 0.35,
        "au18": 0.0, "au20": 0.0, "au23": 0.58, "au26": 0.0, "au38": 0.0, "au43": 0.08,
        "brow_asym": -0.15, "tear_film": 0.0, "yaw": -4.5, "pitch": -1.8, "roll": -1.2, "gaze": [-0.14, -0.06],
    },
    "wry_deflecting": {
        "au1": 0.14, "au2": 0.28, "au4": 0.12, "au5": 0.0, "au6": 0.38, "au7": 0.18,
        "au9": 0.0, "au12": 0.18, "smirk": 0.82, "au14": 0.52, "au15": 0.0, "au17": 0.28,
        "au18": 0.0, "au20": 0.0, "au23": 0.12, "au26": 0.0, "au38": 0.0, "au43": 0.06,
        "brow_asym": -0.52, "tear_film": 0.0, "yaw": -2.5, "pitch": 2.2, "roll": 3.8, "gaze": [-0.18, -0.08],
    },
    "anxious": {
        "au1": 0.76, "au2": 0.18, "au4": 0.56, "au5": 0.46, "au6": 0.0, "au7": 0.22,
        "au9": 0.0, "au12": 0.0, "smirk": 0.0, "au14": 0.0, "au15": 0.26, "au17": 0.24,
        "au18": 0.0, "au20": 0.24, "au23": 0.18, "au26": 0.06, "au38": 0.28, "au43": 0.0,
        "brow_asym": 0.08, "tear_film": 0.28, "yaw": -1.2, "pitch": -1.5, "roll": -1.8, "gaze": [0.06, -0.04],
    },
    "puzzled": {
        "au1": 0.12, "au2": 0.32, "au4": 0.74, "au5": 0.0, "au6": 0.08, "au7": 0.64,
        "au9": 0.08, "au12": 0.0, "smirk": 0.0, "au14": 0.0, "au15": 0.08, "au17": 0.16,
        "au18": 0.22, "au20": 0.0, "au23": 0.0, "au26": 0.08, "au38": 0.0, "au43": 0.0,
        "brow_asym": 0.46, "tear_film": 0.0, "yaw": 1.2, "pitch": 0.8, "roll": 6.4, "gaze": [0.06, 0.04],
    },
    "skeptical": {
        "au1": 0.10, "au2": 0.56, "au4": 0.48, "au5": 0.0, "au6": 0.12, "au7": 0.44,
        "au9": 0.06, "au12": 0.0, "smirk": 0.44, "au14": 0.42, "au15": 0.14, "au17": 0.34,
        "au18": 0.15, "au20": 0.0, "au23": 0.36, "au26": 0.0, "au38": 0.0, "au43": 0.14,
        "brow_asym": 0.85, "tear_film": 0.0, "yaw": -3.6, "pitch": 2.6, "roll": -3.4, "gaze": [0.22, -0.04],
    },
    "in_pain": {
        "au1": 0.48, "au2": 0.0, "au4": 0.82, "au5": 0.0, "au6": 0.58, "au7": 0.78,
        "au9": 0.68, "au12": 0.0, "smirk": 0.0, "au14": 0.0, "au15": 0.28, "au17": 0.22,
        "au18": 0.0, "au20": 0.64, "au23": 0.0, "au26": 0.18, "au38": 0.58, "au43": 0.24,
        "brow_asym": -0.12, "tear_film": 0.32, "yaw": -1.8, "pitch": -3.6, "roll": -2.8, "gaze": [-0.08, 0.12],
    },
    "frustrated": {
        "au1": 0.0, "au2": 0.0, "au4": 0.80, "au5": 0.18, "au6": 0.10, "au7": 0.66,
        "au9": 0.34, "au12": 0.0, "smirk": 0.0, "au14": 0.25, "au15": 0.22, "au17": 0.42,
        "au18": 0.0, "au20": 0.18, "au23": 0.74, "au26": 0.0, "au38": 0.52, "au43": 0.0,
        "brow_asym": -0.20, "tear_film": 0.0, "yaw": -2.4, "pitch": -1.4, "roll": -1.6, "gaze": [0.0, -0.04],
    },
    "surprised": {
        "au1": 0.78, "au2": 0.82, "au4": 0.0, "au5": 0.76, "au6": 0.0, "au7": 0.0,
        "au9": 0.0, "au12": 0.06, "smirk": 0.0, "au14": 0.0, "au15": 0.0, "au17": 0.0,
        "au18": 0.14, "au20": 0.0, "au23": 0.0, "au26": 0.34, "au38": 0.22, "au43": 0.0,
        "brow_asym": 0.06, "tear_film": 0.0, "yaw": 0.0, "pitch": 2.4, "roll": 0.6, "gaze": [0.0, -0.05],
    },
    "exhausted": {
        "au1": 0.22, "au2": 0.0, "au4": 0.18, "au5": 0.0, "au6": 0.0, "au7": 0.08,
        "au9": 0.0, "au12": 0.0, "smirk": 0.0, "au14": 0.0, "au15": 0.28, "au17": 0.0,
        "au18": 0.0, "au20": 0.0, "au23": 0.0, "au26": 0.10, "au38": 0.0, "au43": 0.56,
        "brow_asym": -0.08, "tear_film": 0.12, "yaw": -1.0, "pitch": -3.8, "roll": 2.2, "gaze": [-0.06, 0.16],
    },
    "tearful": {
        "au1": 0.86, "au2": 0.06, "au4": 0.58, "au5": 0.12, "au6": 0.24, "au7": 0.34,
        "au9": 0.14, "au12": 0.0, "smirk": 0.0, "au14": 0.0, "au15": 0.72, "au17": 0.68,
        "au18": 0.0, "au20": 0.22, "au23": 0.18, "au26": 0.06, "au38": 0.26, "au43": 0.16,
        "brow_asym": 0.06, "tear_film": 0.88, "yaw": -1.6, "pitch": -4.2, "roll": 2.6, "gaze": [-0.14, 0.14],
    },
    "ashamed": {
        "au1": 0.32, "au2": 0.0, "au4": 0.28, "au5": 0.0, "au6": 0.0, "au7": 0.18,
        "au9": 0.0, "au12": 0.0, "smirk": 0.0, "au14": 0.28, "au15": 0.48, "au17": 0.44,
        "au18": 0.0, "au20": 0.0, "au23": 0.52, "au26": 0.0, "au38": 0.0, "au43": 0.32,
        "brow_asym": -0.10, "tear_film": 0.22, "yaw": -4.2, "pitch": -5.2, "roll": -2.0, "gaze": [-0.36, -0.26],
    },
    "vulnerable": {
        "au1": 0.80, "au2": 0.10, "au4": 0.44, "au5": 0.18, "au6": 0.12, "au7": 0.20,
        "au9": 0.0, "au12": 0.0, "smirk": 0.0, "au14": 0.0, "au15": 0.62, "au17": 0.38,
        "au18": 0.0, "au20": 0.10, "au23": 0.08, "au26": 0.04, "au38": 0.14, "au43": 0.08,
        "brow_asym": 0.05, "tear_film": 0.65, "yaw": -1.0, "pitch": -3.0, "roll": 2.4, "gaze": [-0.06, 0.06],
    },
    "relieved": {
        "au1": 0.08, "au2": 0.18, "au4": 0.0, "au5": 0.06, "au6": 0.66, "au7": 0.08,
        "au9": 0.0, "au12": 0.64, "smirk": 0.06, "au14": 0.0, "au15": 0.0, "au17": 0.0,
        "au18": 0.0, "au20": 0.0, "au23": 0.0, "au26": 0.0, "au38": 0.0, "au43": 0.06,
        "brow_asym": 0.0, "tear_film": 0.08, "yaw": 0.0, "pitch": 1.8, "roll": 2.4, "gaze": [0.0, 0.0],
    },
    "warm_laugh": {
        "au1": 0.12, "au2": 0.26, "au4": 0.0, "au5": 0.0, "au6": 0.84, "au7": 0.24,
        "au9": 0.08, "au12": 0.82, "smirk": 0.08, "au14": 0.0, "au15": 0.0, "au17": 0.0,
        "au18": 0.0, "au20": 0.0, "au23": 0.0, "au26": 0.36, "au38": 0.12, "au43": 0.08,
        "brow_asym": -0.08, "tear_film": 0.14, "yaw": 0.8, "pitch": 2.6, "roll": 3.2, "gaze": [0.0, 0.0],
    },
    "thinking": {
        "au1": 0.14, "au2": 0.34, "au4": 0.36, "au5": 0.08, "au6": 0.0, "au7": 0.26,
        "au9": 0.0, "au12": 0.0, "smirk": 0.10, "au14": 0.22, "au15": 0.0, "au17": 0.24,
        "au18": 0.46, "au20": 0.0, "au23": 0.22, "au26": 0.0, "au38": 0.0, "au43": 0.06,
        "brow_asym": 0.42, "tear_film": 0.0, "yaw": 2.8, "pitch": 2.2, "roll": 3.6, "gaze": [0.30, -0.20],
    },
}


_PROTOTYPE_KEYS = tuple(k for k in EXPRESSION_PROTOTYPES["attentive"] if k != "gaze")
_EXPRESSION_NAMES = list(EXPRESSION_PROTOTYPES.keys())


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(v)))


@lru_cache(maxsize=64)
def normalize_gender(raw: str | None) -> str:
    s = (raw or "male").strip().lower()
    if s in ("f", "female", "woman", "girl", "she", "her"):
        return "female"
    if s in ("nb", "nonbinary", "non-binary", "neutral", "other", "androgynous", "x"):
        return "nonbinary"
    return "male"


def _age_bracket_blend(age: float, anchors: list[tuple[int, str]]) -> tuple[str, str, float]:
    """Select primary & secondary portrait anchors; snap cleanly at exact anchor ages."""
    if age <= anchors[0][0] + 0.25:
        return anchors[0][1], anchors[0][1], 0.0
    if age >= anchors[-1][0] - 0.25:
        return anchors[-1][1], anchors[-1][1], 0.0
    for (a0, id0), (a1, id1) in zip(anchors, anchors[1:]):
        if abs(age - a0) <= 0.25:
            return id0, id0, 0.0
        if abs(age - a1) <= 0.25:
            return id1, id1, 0.0
        if a0 < age < a1:
            t = (age - a0) / max(1.0, float(a1 - a0))
            return id0, id1, round(_clamp(t), 3)
    return anchors[0][1], anchors[0][1], 0.0


@lru_cache(maxsize=256)
def compute_demographic_morph(age: int | float = 58, gender: str = "male") -> dict:
    """Map continuous (age, gender) into dual-rig portrait morph weights + aging shader dials."""
    age_val = _clamp(age, 18.0, 92.0)
    g = normalize_gender(gender)
    if g == "female":
        p_id, s_id, blend = _age_bracket_blend(age_val, FEMALE_ANCHORS)
    elif g == "male":
        p_id, s_id, blend = _age_bracket_blend(age_val, MALE_ANCHORS)
    else:
        m_id, m_s, m_t = _age_bracket_blend(age_val, MALE_ANCHORS)
        f_id, f_s, f_t = _age_bracket_blend(age_val, FEMALE_ANCHORS)
        p_id = m_s if m_t > 0.5 else m_id
        s_id = f_s if f_t > 0.5 else f_id
        blend = 0.5

    return {
        "primary": p_id,
        "secondary": s_id,
        "blend": blend,
        "skin_creases": round(_clamp((age_val - 22.0) / 62.0) ** 1.15, 3),
        "hair_silver": round(_clamp((age_val - 36.0) / 44.0) ** 1.1, 3),
        "under_eye": round(_clamp((age_val - 28.0) / 58.0) * 0.75, 3),
        "jaw_softness": round(_clamp((age_val - 48.0) / 42.0) * 0.65, 3),
        "youth_smooth": round(_clamp((30.0 - age_val) / 12.0) * 0.5, 3),
    }


@dataclass
class TrustVector:
    """3D adaptive trust vector tracking consultation dynamics across turns."""
    rapport: float = 0.40
    emotional_safety: float = 0.40
    clinical_confidence: float = 0.50

    @property
    def composite(self) -> float:
        return round(_clamp(0.45 * self.rapport + 0.35 * self.emotional_safety + 0.20 * self.clinical_confidence), 3)

    @classmethod
    def from_start(cls, trust_start: float, anxiety: float = 0.3, bluff: float = 0.5) -> "TrustVector":
        base = _clamp(trust_start)
        return cls(
            rapport=round(_clamp(base), 3),
            emotional_safety=round(_clamp(base - 0.08 * bluff - 0.05 * anxiety + 0.04), 3),
            clinical_confidence=round(_clamp(base + 0.12), 3),
        )

    @classmethod
    def from_dict(cls, d: dict | None, fallback_trust: float = 0.4,
                  anxiety: float = 0.3, bluff: float = 0.5) -> "TrustVector":
        if not d:
            return cls.from_start(fallback_trust, anxiety, bluff)
        known = {k: _clamp(v) for k, v in d.items() if k in _TVEC_FIELDS and isinstance(v, (int, float))}
        if not known:
            return cls.from_start(fallback_trust, anxiety, bluff)
        base = cls.from_start(fallback_trust, anxiety, bluff)
        for k, v in known.items():
            setattr(base, k, round(v, 3))
        return base


_TVEC_FIELDS = frozenset(f.name for f in fields(TrustVector))


@dataclass
class AvatarTurnContext:
    """Turn-level signals driving natural expressions, gestures, and micro-reactions."""
    question: str = ""
    sensitive: bool = False
    empathy: bool = False
    jargon: bool = False
    open_question: bool = False
    judgemental: bool = False
    opener: str = "direct"
    phase: str = "idle"
    bluffing: bool = False
    fact_ids: list[str] = field(default_factory=list)
    leaks: list[str] = field(default_factory=list)
    turn: int = 0
    emotion: str = "auto"
    emotion_mix: dict[str, float] = field(default_factory=dict)
    expression_intensity: float = 1.0
    facs_overrides: dict[str, float] = field(default_factory=dict)


def _theta_for(patient_id: str | None, overrides: dict | None = None) -> dict[str, float]:
    theta = dict(DEFAULT_THETA)
    if patient_id:
        try:
            p = prompts.persona("patients", patient_id)
            raw = p.get("theta_by_tier") or p.get("vector", {}).get("theta_by_tier") or {}
            for k, v in raw.items():
                theta[str(k)] = _clamp(v)
        except KeyError:
            pass
    if overrides and isinstance(overrides.get("theta_by_tier"), dict):
        for k, v in overrides["theta_by_tier"].items():
            theta[str(k)] = _clamp(v)
    return theta


def update_trust_vector(
    vec: TrustVector,
    ctx: AvatarTurnContext,
    explicit_trust: float | None = None,
) -> TrustVector:
    """Evolve the 3D adaptive trust vector from doctor communication behaviour."""
    r, s, c = vec.rapport, vec.emotional_safety, vec.clinical_confidence

    if ctx.empathy:
        r += 0.08
        s += 0.09
    if ctx.open_question:
        r += 0.04
        s += 0.03
    if ctx.jargon:
        c -= 0.12
        r -= 0.04
    if ctx.judgemental:
        s -= 0.14
        r -= 0.08
    if ctx.sensitive and s < 0.42 and not ctx.empathy:
        s -= 0.03

    r, s, c = _clamp(r), _clamp(s), _clamp(c)

    if explicit_trust is not None:
        target = _clamp(explicit_trust)
        current = 0.45 * r + 0.35 * s + 0.20 * c
        diff = target - current
        r = _clamp(r + diff * 0.95)
        s = _clamp(s + diff * 0.95)
        c = _clamp(c + diff * 0.75)

    return TrustVector(rapport=round(r, 3), emotional_safety=round(s, 3), clinical_confidence=round(c, 3))


def _blend_prototypes(mix: dict[str, float]) -> dict[str, float]:
    """Blend arbitrary weighted combinations from EXPRESSION_PROTOTYPES."""
    valid = {k: max(0.0, float(v)) for k, v in mix.items() if k in EXPRESSION_PROTOTYPES and float(v) > 0.001}
    if not valid:
        return {}
    total = sum(valid.values())
    norm = max(1.0, total)
    out: dict[str, float | list[float]] = {}
    for fk in _PROTOTYPE_KEYS:
        out[fk] = sum(EXPRESSION_PROTOTYPES[ek][fk] * (w / norm) for ek, w in valid.items())
    gx = sum(EXPRESSION_PROTOTYPES[ek]["gaze"][0] * (w / norm) for ek, w in valid.items())
    gy = sum(EXPRESSION_PROTOTYPES[ek]["gaze"][1] * (w / norm) for ek, w in valid.items())
    out["gaze"] = [round(gx, 3), round(gy, 3)]
    return out


def compute_avatar_state(
    traits: delivery.Traits,
    theta_by_tier: dict[str, float] | None = None,
    trust: float | None = None,
    trust_vector: dict | TrustVector | None = None,
    ctx: AvatarTurnContext | None = None,
) -> dict:
    """Compute 16-state emotions, asymmetric FACS, somatic gestures, eye gaze, and posture."""
    ctx = ctx or AvatarTurnContext()
    theta = theta_by_tier or dict(DEFAULT_THETA)
    base_trust = traits.trust_start if trust is None else _clamp(trust)
    intensity = _clamp(ctx.expression_intensity, 0.2, 1.8)

    tvec = trust_vector if isinstance(trust_vector, TrustVector) else TrustVector.from_dict(
        trust_vector, fallback_trust=base_trust, anxiety=traits.anxiety, bluff=traits.bluff
    )
    if ctx.question or trust is not None:
        tvec = update_trust_vector(tvec, ctx, explicit_trust=trust)

    t_val = round(base_trust if trust is not None else tvec.composite, 3)

    q_str = (ctx.question or "").lower()
    fact_set = set(ctx.fact_ids or ())
    deep_fear = bool(fact_set & DEEP_FEAR_FACTS)
    shame_topic = bool(fact_set & SHAME_FACTS)
    chest_pain_now = bool(fact_set & CHEST_DISTRESS) or (bool(q_str) and bool(CHEST_SYMPTOM_WORDS.search(q_str)))
    skeptical_cue = bool(q_str) and bool(SKEPTICAL_WORDS.search(q_str))
    frustrated_cue = bool(q_str) and bool(FRUSTRATED_WORDS.search(q_str))
    surprised_cue = bool(q_str) and bool(SURPRISED_WORDS.search(q_str))
    fatigue_cue = bool(q_str) and bool(FATIGUE_WORDS.search(q_str))
    recall_cue = ctx.phase == "thinking" or (bool(q_str) and bool(RECALL_WORDS.search(q_str)))

    is_bluffing = ctx.bluffing or (
        traits.bluff >= 0.55 and (ctx.sensitive or shame_topic) and tvec.emotional_safety < theta.get("2", 0.45) + 0.1
    )
    jargon_confused = ctx.jargon and traits.vocabulary < 0.55

    # 16-way clinical & human emotion weights
    guarded_w = _clamp((1.0 - t_val) * (0.65 + 0.55 * traits.bluff - 0.35 * traits.openness))
    anxious_w = _clamp(traits.anxiety * (0.65 + (0.35 if ctx.sensitive else 0.0) - 0.20 * tvec.emotional_safety))
    wry_w = _clamp(traits.humour * traits.bluff * (1.25 if ctx.opener in ("deflect", "laugh") or is_bluffing else 0.35))
    puzzled_w = 0.88 if jargon_confused else (0.25 if ctx.opener == "echo" else 0.0)
    ashamed_w = _clamp((0.75 if shame_topic or is_bluffing else 0.0) * (1.0 - tvec.emotional_safety) + (0.35 if ctx.judgemental else 0.0))
    vulnerable_w = _clamp((0.88 if deep_fear else (0.45 if ctx.sensitive and t_val >= theta.get("3", 0.68) else 0.0)))
    relieved_w = _clamp((0.72 if ctx.empathy else 0.0) * (0.5 + 0.5 * t_val))
    attentive_w = _clamp(0.30 + 0.55 * t_val * (1.0 - 0.5 * traits.anxiety))

    in_pain_w = _clamp((0.78 if bool(fact_set & CHEST_DISTRESS) else (0.45 if chest_pain_now else 0.0)) * (1.0 - 0.35 * traits.bluff))
    skeptical_w = _clamp((0.80 if skeptical_cue else 0.0) + (0.32 * traits.bluff * (1.0 - tvec.clinical_confidence) if not jargon_confused else 0.0))
    frustrated_w = _clamp((0.82 if frustrated_cue else 0.0) + (0.42 if ctx.judgemental and traits.anxiety < 0.45 else 0.0))
    surprised_w = _clamp((0.82 if surprised_cue else 0.0) + (0.52 if ctx.opener == "oh" else 0.0))
    exhausted_w = _clamp((0.76 if fatigue_cue else 0.0) + (0.28 if ctx.opener == "sigh" and traits.anxiety < 0.5 else 0.0))
    tearful_w = _clamp((0.84 if "family_hx" in fact_set and traits.anxiety > 0.55 else 0.0))
    warm_laugh_w = _clamp((0.82 if ctx.opener == "laugh" and t_val >= 0.55 and traits.openness >= 0.45 else 0.0))
    thinking_w = _clamp(0.72 if recall_cue and not jargon_confused and not deep_fear else 0.0)

    weights = {
        "puzzled": round(puzzled_w, 3),
        "vulnerable": round(vulnerable_w, 3),
        "tearful": round(tearful_w, 3),
        "in_pain": round(in_pain_w, 3),
        "skeptical": round(skeptical_w, 3),
        "frustrated": round(frustrated_w, 3),
        "surprised": round(surprised_w, 3),
        "exhausted": round(exhausted_w, 3),
        "warm_laugh": round(warm_laugh_w, 3),
        "thinking": round(thinking_w, 3),
        "wry_deflecting": round(wry_w, 3),
        "relieved": round(relieved_w, 3),
        "ashamed": round(ashamed_w, 3),
        "anxious": round(anxious_w, 3),
        "guarded": round(guarded_w, 3),
        "attentive": round(attentive_w, 3),
    }

    explicit_mix: dict[str, float] = {}
    if ctx.emotion_mix:
        explicit_mix = {k: _clamp(v, 0.0, 1.5) for k, v in ctx.emotion_mix.items() if k in EXPRESSION_PROTOTYPES}
    if ctx.emotion and ctx.emotion != "auto" and ctx.emotion in EXPRESSION_PROTOTYPES:
        explicit_mix[ctx.emotion] = max(explicit_mix.get(ctx.emotion, 0.0), 1.0)

    if explicit_mix:
        for k in weights:
            weights[k] = round(_clamp(explicit_mix.get(k, weights[k] * 0.18), 0.0, 1.0), 3)
        primary_emotion = max(explicit_mix, key=explicit_mix.get)
    else:
        primary_emotion = max(weights, key=weights.get)

    # Compute organic FACS channels
    au1 = _clamp(0.72 * anxious_w + 0.82 * vulnerable_w + 0.85 * tearful_w + 0.75 * surprised_w + 0.45 * in_pain_w + 0.25 * ashamed_w + (0.30 if ctx.opener == "sigh" else 0.0))
    au2 = _clamp(0.80 * surprised_w + 0.55 * skeptical_w + (0.55 if ctx.opener == "oh" else 0.0) + 0.30 * thinking_w + 0.22 * puzzled_w + 0.18 * traits.openness * t_val)
    au4 = _clamp(0.82 * in_pain_w + 0.78 * frustrated_w + 0.68 * puzzled_w + 0.52 * anxious_w + 0.42 * guarded_w + 0.45 * vulnerable_w + 0.45 * skeptical_w + (0.30 if chest_pain_now else 0.0) - 0.30 * relieved_w)
    au5 = _clamp(0.76 * surprised_w + 0.48 * anxious_w + (0.35 if ctx.opener == "oh" else 0.0) - 0.25 * guarded_w)
    au6 = _clamp(0.84 * warm_laugh_w + 0.65 * relieved_w + 0.56 * in_pain_w + 0.35 * wry_w + 0.28 * t_val * traits.openness)
    au7 = _clamp(0.78 * in_pain_w + 0.65 * frustrated_w + 0.62 * puzzled_w + 0.42 * skeptical_w + 0.35 * guarded_w + (0.32 if chest_pain_now else 0.0))
    au9 = _clamp(0.68 * in_pain_w + 0.34 * frustrated_w + (0.28 if chest_pain_now and not is_bluffing else 0.0))
    au12 = _clamp(0.82 * warm_laugh_w + 0.52 * relieved_w + 0.22 * t_val * traits.openness + (0.28 if ctx.opener == "laugh" and traits.anxiety > 0.5 else 0.0))
    smirk = _clamp(0.78 * wry_w + 0.42 * skeptical_w + (0.25 if ctx.opener == "deflect" else 0.0))
    au14 = _clamp(0.65 * is_bluffing + 0.45 * wry_w + 0.40 * skeptical_w + 0.30 * guarded_w)
    au15 = _clamp(0.72 * tearful_w + 0.68 * vulnerable_w + 0.42 * ashamed_w + 0.26 * exhausted_w + (0.20 if chest_pain_now else 0.0) - 0.35 * wryW_val(wry_w))
    au17 = _clamp(0.68 * tearful_w + 0.48 * is_bluffing + 0.40 * frustrated_w + 0.38 * guarded_w + 0.30 * ashamed_w)
    au18 = _clamp(0.46 * thinking_w + 0.22 * puzzled_w + (0.24 if ctx.opener == "sigh" else 0.0))
    au20 = _clamp(0.64 * in_pain_w + 0.24 * anxious_w + 0.22 * tearful_w)
    au23 = _clamp(0.72 * frustrated_w + 0.58 * guarded_w + 0.45 * ashamed_w + 0.35 * skeptical_w + (0.30 if ctx.judgemental else 0.0) - 0.35 * traits.openness)
    au26 = _clamp(0.36 * warm_laugh_w + 0.34 * surprised_w + 0.16 * in_pain_w)
    au38 = _clamp(0.58 * in_pain_w + 0.52 * frustrated_w + 0.28 * anxious_w + (0.25 if chest_pain_now else 0.0))
    au43 = _clamp(0.56 * exhausted_w + 0.30 * ashamed_w + 0.18 * in_pain_w)
    brow_asym = _clamp(0.85 * skeptical_w + 0.44 * puzzled_w + 0.40 * thinking_w - 0.50 * wry_w, -1.0, 1.0)
    tear_film = _clamp(0.88 * tearful_w + 0.62 * vulnerable_w + 0.30 * in_pain_w + 0.25 * anxious_w)

    head_yaw = (-5.0 * guarded_w - 4.0 * is_bluffing - 3.4 * skeptical_w + 2.6 * thinking_w) * (1.0 - 0.5 * t_val)
    head_pitch = -5.5 * ashamed_w - 4.0 * tearful_w - 3.6 * exhausted_w - 3.4 * in_pain_w - 3.2 * vulnerable_w + 2.5 * wry_w + 2.4 * skeptical_w + 2.2 * surprised_w + (2.2 if t_val > 0.65 else -1.5 * guarded_w)
    head_roll = (7.2 if jargon_confused else 0.0) + (3.8 if ctx.opener == "deflect" else 0.0) + 2.6 * relieved_w + 3.4 * thinking_w - 3.2 * skeptical_w - 2.6 * in_pain_w
    gaze_bias = [-0.36, -0.26] if (ashamed_w > 0.45 or is_bluffing) else (
        [0.22, -0.04] if skeptical_w > 0.5 else (
            [0.06, 0.04] if puzzled_w > 0.5 else (
                [0.30, -0.18] if thinking_w > 0.45 else [0.0, 0.0]
            )
        )
    )

    if explicit_mix:
        proto = _blend_prototypes(explicit_mix)
        au1, au2, au4, au5 = proto["au1"], proto["au2"], proto["au4"], proto["au5"]
        au6, au7, au9, au12 = proto["au6"], proto["au7"], proto["au9"], proto["au12"]
        smirk, au14, au15, au17 = proto["smirk"], proto["au14"], proto["au15"], proto["au17"]
        au18, au20, au23, au26 = proto["au18"], proto["au20"], proto["au23"], proto["au26"]
        au38, au43 = proto["au38"], proto["au43"]
        brow_asym, tear_film = proto["brow_asym"], proto["tear_film"]
        head_yaw, head_pitch, head_roll = proto["yaw"], proto["pitch"], proto["roll"]
        gaze_bias = proto["gaze"]

    # Apply expression_intensity scaling & optional direct per-channel FACS overrides
    def sc(v: float, hi: float = 1.0) -> float:
        return round(_clamp(v * intensity, 0.0, hi), 3)

    facs_dict = {
        "au1_inner_brow_raise": sc(au1),
        "au2_outer_brow_raise": sc(au2),
        "au4_brow_lowerer": sc(au4),
        "au5_upper_lid_raiser": sc(au5),
        "au6_cheek_raiser": sc(au6),
        "au7_lid_tightener": sc(au7),
        "au9_nose_wrinkler": sc(au9),
        "au12_lip_corner_puller": sc(au12),
        "au12_asymmetric_smirk": sc(smirk),
        "au14_dimpler": sc(au14),
        "au15_lip_corner_depressor": sc(au15),
        "au17_chin_raiser": sc(au17),
        "au18_lip_pucker": sc(au18),
        "au20_lip_stretcher": sc(au20),
        "au23_lip_tightener": sc(au23),
        "au26_jaw_drop": sc(au26, 0.65),
        "au38_nostril_dilator": sc(au38),
        "au43_lid_droop": sc(au43, 0.85),
        "brow_asymmetry": round(_clamp(brow_asym * intensity, -1.0, 1.0), 3),
        "tear_film": sc(tear_film),
    }
    for ok, ov in (ctx.facs_overrides or {}).items():
        if ok in facs_dict and isinstance(ov, (int, float)):
            lo = -1.0 if ok == "brow_asymmetry" else 0.0
            facs_dict[ok] = round(_clamp(float(ov), lo, 1.0), 3)

    photo_worry = _clamp(0.78 * anxious_w + 0.85 * vulnerable_w + 0.75 * in_pain_w + 0.42 * puzzled_w + (0.35 if chest_pain_now else 0.0) - 0.35 * relieved_w)
    photo_warm = _clamp(0.85 * warm_laugh_w + 0.72 * wry_w + 0.78 * relieved_w + 0.32 * max(0.0, t_val - 0.50) * traits.openness - 0.45 * photo_worry)

    gesture = {"kind": "none", "intensity": 0.0, "duration_ms": 0}
    if chest_pain_now or deep_fear or primary_emotion == "in_pain":
        gesture = {"kind": "chest_touch", "intensity": round(_clamp(0.55 + 0.35 * (anxious_w + vulnerable_w + in_pain_w)), 2), "duration_ms": 3600}
    elif is_bluffing or ctx.opener in ("deflect", "well") or primary_emotion in ("wry_deflecting", "skeptical"):
        gesture = {"kind": "shrug", "intensity": round(_clamp(0.45 + 0.45 * traits.bluff), 2), "duration_ms": 1800}
    elif jargon_confused or ctx.opener in ("um", "echo") or primary_emotion in ("puzzled", "thinking"):
        gesture = {"kind": "head_tilt_inquire", "intensity": 0.75, "duration_ms": 2400}

    eye_contact = _clamp(
        0.42 + 0.46 * t_val + 0.14 * traits.openness
        - 0.28 * ashamed_w - (0.22 if is_bluffing else 0.0) - 0.12 * anxious_w - 0.15 * thinking_w,
        0.18, 0.95,
    )

    blink_rate = round(13.5 + 15.5 * anxious_w + 8.0 * tearful_w + (5.0 if is_bluffing else 0.0) + (4.0 if puzzled_w > 0.5 else 0.0) - 4.0 * exhausted_w, 1)
    breath_rate = round(12.5 + 9.5 * anxious_w + 5.0 * in_pain_w + (3.0 if chest_pain_now else 0.0) - 1.5 * relieved_w - 2.0 * exhausted_w, 1)
    breath_depth = round(_clamp(0.35 + 0.28 * anxious_w + 0.22 * in_pain_w + (0.48 if ctx.opener == "sigh" else 0.0)), 3)

    lean = round(_clamp((t_val - 0.45) * 0.85 + 0.20 * traits.openness - 0.22 * surprised_w - (0.35 if ctx.judgemental else 0.0), -0.5, 0.6), 3)
    shoulder_tension = round(_clamp(0.25 + 0.52 * anxious_w + 0.45 * in_pain_w + 0.40 * frustrated_w + 0.32 * guarded_w - 0.35 * relieved_w - 0.25 * t_val), 3)

    micro = None
    if traits.bluff >= 0.5 and (ctx.sensitive or deep_fear) and wry_w >= 0.25:
        micro = {"kind": "suppressed_worry", "duration_ms": 280, "intensity": round(_clamp(0.48 + 0.42 * traits.bluff), 2)}
    elif chest_pain_now and traits.bluff >= 0.5:
        micro = {"kind": "pain_twinge", "duration_ms": 320, "intensity": 0.72}
    elif ctx.judgemental:
        micro = {"kind": "guarded_flinch", "duration_ms": 240, "intensity": 0.68}

    return {
        "emotion": primary_emotion,
        "emotion_weights": weights,
        "expression_intensity": round(intensity, 2),
        "blendshapes": {
            "worry": round(photo_worry, 3),
            "warm_wry": round(photo_warm, 3),
        },
        "gesture": gesture,
        "trust": t_val,
        "trust_vector": {
            "rapport": tvec.rapport,
            "emotional_safety": tvec.emotional_safety,
            "clinical_confidence": tvec.clinical_confidence,
        },
        "unlocks": {
            "tier_2": t_val >= theta.get("2", 0.48),
            "tier_3": t_val >= theta.get("3", 0.70),
            "theta_by_tier": theta,
        },
        "flags": {
            "bluffing": bool(is_bluffing),
            "jargon_confused": bool(jargon_confused),
            "sensitive": bool(ctx.sensitive),
            "empathy": bool(ctx.empathy),
            "chest_distress": chest_pain_now,
            "deep_fear": deep_fear,
        },
        "facs": facs_dict,
        "nonverbal": {
            "eye_contact": round(eye_contact, 3),
            "gaze_bias": gaze_bias,
            "saccade_rate": round(0.75 + 1.45 * anxious_w, 2),
            "blink_rate_per_min": max(6.0, blink_rate),
            "breath_rate_per_min": max(8.0, breath_rate),
            "breath_depth": breath_depth,
            "head_pose": {
                "yaw": round(head_yaw, 2),
                "pitch": round(head_pitch, 2),
                "roll": round(head_roll, 2),
                "lean": lean,
            },
            "shoulder_tension": shoulder_tension,
            "skin_flush": round(_clamp(0.45 * anxious_w + 0.55 * ashamed_w + 0.48 * tearful_w + 0.30 * frustrated_w), 3),
            "skin_pallor": round(_clamp((0.42 if chest_pain_now else 0.0) + 0.45 * in_pain_w + 0.28 * vulnerable_w), 3),
            "opener": ctx.opener,
            "phase": ctx.phase,
        },
        "micro_expression": micro,
    }


def wryW_val(v: float) -> float:
    return v


def build_avatar_state(
    case_id: str = "chest_pain",
    patient: str = "downplayer",
    trait_overrides: dict | None = None,
    state: dict | None = None,
    question: str = "",
    opener: str = "direct",
    fact_ids: list[str] | None = None,
    bluffing: bool = False,
    emotion: str = "auto",
    emotion_mix: dict[str, float] | None = None,
    expression_intensity: float = 1.0,
    facs_overrides: dict[str, float] | None = None,
    *,
    traits: delivery.Traits | None = None,
    theta: dict[str, float] | None = None,
    jargon_terms: tuple[str, ...] | None = None,
    feats: dict | None = None,
) -> dict:
    """Fast path returning only the avatar `state` dict (skips morph/identity/asdict overhead)."""
    if traits is None:
        traits = delivery.persona_traits(patient, trait_overrides)
    if theta is None:
        theta = _theta_for(patient, trait_overrides)
    st = state or {}
    q_low = question.lower() if question else ""
    if feats is None:
        if q_low:
            if jargon_terms is None:
                try:
                    jargon_terms = tuple(prompts.load_case(case_id).get("vocabulary", {}).get("does_not_understand", ()))
                except FileNotFoundError:
                    jargon_terms = ()
            feats = delivery.features(q_low, jargon_terms)
        else:
            feats = {"sensitive": False, "empathy": False, "jargon": False}
    ctx = AvatarTurnContext(
        question=q_low,
        sensitive=feats["sensitive"],
        empathy=feats["empathy"],
        jargon=feats["jargon"],
        open_question=bool(OPEN_QUESTION.search(q_low)) if q_low else False,
        judgemental=bool(JUDGEMENTAL.search(q_low)) if q_low else False,
        opener=opener,
        phase=st.get("phase", "idle"),
        bluffing=bluffing,
        fact_ids=list(fact_ids or ()),
        turn=int(st.get("turn", 0)),
        emotion=emotion if emotion != "auto" else st.get("emotion", "auto"),
        emotion_mix=dict(emotion_mix or st.get("emotion_mix") or {}),
        expression_intensity=float(st.get("expression_intensity", expression_intensity)),
        facs_overrides=dict(facs_overrides or st.get("facs_overrides") or {}),
    )
    return compute_avatar_state(
        traits=traits,
        theta_by_tier=theta,
        trust=st.get("trust"),
        trust_vector=st.get("trust_vector"),
        ctx=ctx,
    )


def build_avatar_spec(
    case_id: str = "chest_pain",
    patient: str = "downplayer",
    identity_overrides: dict | None = None,
    trait_overrides: dict | None = None,
    state: dict | None = None,
    question: str = "",
    opener: str = "direct",
    fact_ids: list[str] | None = None,
    bluffing: bool = False,
    emotion: str = "auto",
    emotion_mix: dict[str, float] | None = None,
    expression_intensity: float = 1.0,
    facs_overrides: dict[str, float] | None = None,
) -> dict:
    """Build complete Avatar Generator SDK config + current emotional state."""
    try:
        case = prompts.load_case(case_id)
    except FileNotFoundError:
        case = {"id": case_id, "identity": {"name": "Simulated Patient", "age": 50, "sex": "male", "job": ""},
                "vocabulary": {"does_not_understand": []}}

    persona_doc: dict = {}
    try:
        persona_doc = prompts.persona("patients", patient)
    except KeyError:
        pass
    persona_id_fields = {
        k: persona_doc[k]
        for k in ("name", "age", "gender", "job", "skin_tone", "avatar_model")
        if persona_doc.get(k) not in (None, "")
    }
    raw_id = {**case.get("identity", {}), **persona_id_fields, **(identity_overrides or {})}
    age = int(round(_clamp(raw_id.get("age", 58), 18, 92)))
    gender = normalize_gender(raw_id.get("gender") or raw_id.get("sex") or "male")
    name = raw_id.get("name") or "Patient"
    job = raw_id.get("job") or ""

    traits = delivery.persona_traits(patient, trait_overrides)
    theta = _theta_for(patient, trait_overrides)

    persona_label = persona_doc.get("label", patient)

    jargon_terms = tuple(case.get("vocabulary", {}).get("does_not_understand", ()))
    avatar_state = build_avatar_state(
        case_id=case_id,
        patient=patient,
        trait_overrides=trait_overrides,
        state=state,
        question=question,
        opener=opener,
        fact_ids=fact_ids,
        bluffing=bluffing,
        emotion=emotion,
        emotion_mix=emotion_mix,
        expression_intensity=expression_intensity,
        facs_overrides=facs_overrides,
        traits=traits,
        theta=theta,
        jargon_terms=jargon_terms,
    )

    identity_out = {"name": name, "age": age, "gender": gender, "job": job}
    if raw_id.get("skin_tone"):
        identity_out["skin_tone"] = raw_id["skin_tone"]
    if raw_id.get("avatar_model"):
        identity_out["avatar_model"] = raw_id["avatar_model"]
    return {
        "identity": identity_out,
        "morph": dict(compute_demographic_morph(age, gender)),
        "persona": {"id": patient, "label": persona_label, **asdict(traits), "theta_by_tier": theta},
        "state": avatar_state,
        "available_expressions": list(_EXPRESSION_NAMES),
    }
