"""Human patient avatar specification & adaptive trust-vector emotion engine.

Bridges the persona traits (`vip/delivery.py`, `vip/data/personas.json`) and the Patient Engine
(`docs/04-plan/patient-engine-from-resume-pipeline.md`) to the browser WebGL2 Avatar Generator SDK
(`web/avatar-sdk.js`).

Design goals:
- Pure Python, deterministic, <0.1 ms per call (safe on the live-voice hot path).
- Takes demographics (`age`, `gender`/`sex`, `name`) + persona vector (`trust_start`,
  `theta_by_tier`, `bluff`, `openness`, `anxiety`, `humour`, `vocabulary`) + live conversation
  signals (`trust` / `trust_vector`, `sensitive`, `empathy`, `jargon`, `opener`, `bluffing`,
  `fact_ids`) and computes FACS Action Units, gaze/eye-contact, breathing, posture, and
  Ekman micro-expressions.
- Future-ready for Person B's `vip/engine.py`: if the engine passes an explicit `trust` or
  `trust_vector` or `unlocked_tier`, this module honours it directly without code changes.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields

from vip import delivery, prompts

OPEN_QUESTION = re.compile(
    r"^\s*(what|how|tell me|walk me|describe|could you tell|can you tell|in your own words|anything else)",
    re.I,
)
JUDGEMENTAL = re.compile(
    r"\b(why didn't you|you should have|bad habit|too much|seriously\?|really\?|still smoking)\b",
    re.I,
)
CHEST_DISTRESS = {"cc_tight", "radiation", "breathless"}
DEEP_FEAR_FACTS = {"family_hx", "ice"}
SHAME_FACTS = {"smoking", "bp_meds", "exercise_diet"}

DEFAULT_THETA = {"1": 0.0, "2": 0.45, "3": 0.68}

# Portrait bank anchors available in web/avatars/manifest.json:
MALE_ANCHORS = [(26, "male_26"), (58, "male_58"), (76, "male_76")]
FEMALE_ANCHORS = [(26, "female_26"), (45, "female_45"), (76, "female_76")]


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(v)))


def normalize_gender(raw: str | None) -> str:
    s = (raw or "male").strip().lower()
    if s in ("f", "female", "woman", "girl", "she", "her"):
        return "female"
    if s in ("nb", "nonbinary", "non-binary", "neutral", "other", "androgynous", "x"):
        return "nonbinary"
    return "male"


def _age_bracket_blend(age: float, anchors: list[tuple[int, str]]) -> tuple[str, str, float]:
    """Select primary & secondary portrait anchors and interpolation factor in [0, 1]."""
    if age <= anchors[0][0]:
        return anchors[0][1], anchors[0][1], 0.0
    if age >= anchors[-1][0]:
        return anchors[-1][1], anchors[-1][1], 0.0
    for (a0, id0), (a1, id1) in zip(anchors, anchors[1:]):
        if a0 <= age <= a1:
            t = (age - a0) / max(1.0, float(a1 - a0))
            return id0, id1, round(_clamp(t), 3)
    return anchors[0][1], anchors[0][1], 0.0


def compute_demographic_morph(age: int | float = 58, gender: str = "male") -> dict:
    """Map continuous (age, gender) into dual-mesh portrait morph weights + procedural aging dials."""
    age_val = _clamp(age, 18.0, 92.0)
    g = normalize_gender(gender)
    if g == "female":
        p_id, s_id, blend = _age_bracket_blend(age_val, FEMALE_ANCHORS)
    elif g == "male":
        p_id, s_id, blend = _age_bracket_blend(age_val, MALE_ANCHORS)
    else:
        # Nonbinary / androgynous: pair age-nearest male and female canonical rigs 50/50
        m_id, _, m_t = _age_bracket_blend(age_val, MALE_ANCHORS)
        f_id, _, f_t = _age_bracket_blend(age_val, FEMALE_ANCHORS)
        p_id = MALE_ANCHORS[min(2, round(m_t + (1 if age_val > 45 else 0)))][1] if m_t > 0.5 else m_id
        s_id = FEMALE_ANCHORS[min(2, round(f_t + (1 if age_val > 45 else 0)))][1] if f_t > 0.5 else f_id
        blend = 0.5

    # Continuous physiological aging curves (0..1) so age=22 vs age=38 vs age=58 vs age=84 all differ
    skin_creases = round(_clamp((age_val - 22.0) / 62.0) ** 1.15, 3)
    hair_silver = round(_clamp((age_val - 36.0) / 44.0) ** 1.1, 3)
    under_eye = round(_clamp((age_val - 28.0) / 58.0) * 0.75, 3)
    jaw_softness = round(_clamp((age_val - 48.0) / 42.0) * 0.65, 3)
    youth_smooth = round(_clamp((30.0 - age_val) / 12.0) * 0.5, 3)

    return {
        "primary": p_id,
        "secondary": s_id,
        "blend": blend,
        "skin_creases": skin_creases,
        "hair_silver": hair_silver,
        "under_eye": under_eye,
        "jaw_softness": jaw_softness,
        "youth_smooth": youth_smooth,
    }


@dataclass
class TrustVector:
    """3D adaptive trust vector tracking consultation dynamics across turns."""
    rapport: float = 0.40             # warmth, open questions, feeling listened to
    emotional_safety: float = 0.40    # safety to admit shameful/scary truths without judgement
    clinical_confidence: float = 0.50 # clarity, plain language, lack of confusing jargon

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
        names = {f.name for f in fields(cls)}
        known = {k: _clamp(v) for k, v in d.items() if k in names and isinstance(v, (int, float))}
        if not known:
            return cls.from_start(fallback_trust, anxiety, bluff)
        base = cls.from_start(fallback_trust, anxiety, bluff)
        for k, v in known.items():
            setattr(base, k, round(v, 3))
        return base


@dataclass
class AvatarTurnContext:
    """Turn-level signals driving momentary emotions and micro-expressions."""
    question: str = ""
    sensitive: bool = False
    empathy: bool = False
    jargon: bool = False
    open_question: bool = False
    judgemental: bool = False
    opener: str = "direct"
    phase: str = "idle"          # idle | listening | thinking | speaking | interrupted
    bluffing: bool = False       # True when engine selected `minimised` phrasing on a tier-2 fact
    fact_ids: list[str] = field(default_factory=list)
    leaks: list[str] = field(default_factory=list)
    turn: int = 0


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
    r = vec.rapport
    s = vec.emotional_safety
    c = vec.clinical_confidence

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
        # Probing sensitive topic cold slightly tenses emotional safety unless cushioned by empathy
        s -= 0.03

    r, s, c = _clamp(r), _clamp(s), _clamp(c)

    # If the Patient Engine or delivery.py supplies an authoritative scalar `trust`, align the vector mean to it
    if explicit_trust is not None:
        target = _clamp(explicit_trust)
        current = 0.45 * r + 0.35 * s + 0.20 * c
        diff = target - current
        r = _clamp(r + diff * 0.95)
        s = _clamp(s + diff * 0.95)
        c = _clamp(c + diff * 0.75)

    return TrustVector(rapport=round(r, 3), emotional_safety=round(s, 3), clinical_confidence=round(c, 3))


def compute_avatar_state(
    traits: delivery.Traits,
    theta_by_tier: dict[str, float] | None = None,
    trust: float | None = None,
    trust_vector: dict | TrustVector | None = None,
    ctx: AvatarTurnContext | None = None,
) -> dict:
    """Compute full human facial FACS, gaze, posture, breathing, and emotional state."""
    ctx = ctx or AvatarTurnContext()
    theta = theta_by_tier or dict(DEFAULT_THETA)
    base_trust = traits.trust_start if trust is None else _clamp(trust)

    if isinstance(trust_vector, TrustVector):
        tvec = trust_vector
    else:
        tvec = TrustVector.from_dict(trust_vector, fallback_trust=base_trust,
                                     anxiety=traits.anxiety, bluff=traits.bluff)

    # Apply turn updates if there is a question or explicit trust override
    if ctx.question or trust is not None:
        tvec = update_trust_vector(tvec, ctx, explicit_trust=trust)

    t_val = round(base_trust if trust is not None else tvec.composite, 3)

    fact_set = set(ctx.fact_ids or [])
    deep_fear = bool(fact_set & DEEP_FEAR_FACTS)
    shame_topic = bool(fact_set & SHAME_FACTS)
    chest_pain_now = bool(fact_set & CHEST_DISTRESS)

    # Bluffing detection: explicit from engine OR inferred when high-bluff persona hits sensitive topic at low safety
    is_bluffing = ctx.bluffing or (
        traits.bluff >= 0.55 and (ctx.sensitive or shame_topic) and tvec.emotional_safety < theta.get("2", 0.45) + 0.1
    )
    jargon_confused = ctx.jargon and traits.vocabulary < 0.55

    # Compute 8-way clinical emotion activation weights
    guarded_w = _clamp((1.0 - t_val) * (0.65 + 0.55 * traits.bluff - 0.35 * traits.openness))
    anxious_w = _clamp(traits.anxiety * (0.65 + (0.35 if ctx.sensitive else 0.0) - 0.20 * tvec.emotional_safety))
    wry_w = _clamp(
        traits.humour * traits.bluff * (1.25 if ctx.opener in ("deflect", "laugh") or is_bluffing else 0.35)
    )
    puzzled_w = 0.88 if jargon_confused else (0.25 if ctx.opener == "echo" else 0.0)
    ashamed_w = _clamp((0.75 if shame_topic or is_bluffing else 0.0) * (1.0 - tvec.emotional_safety) + (0.35 if ctx.judgemental else 0.0))
    vulnerable_w = _clamp((0.88 if deep_fear else (0.45 if ctx.sensitive and t_val >= theta.get("3", 0.68) else 0.0)))
    relieved_w = _clamp((0.72 if ctx.empathy else 0.0) * (0.5 + 0.5 * t_val))
    attentive_w = _clamp(0.30 + 0.55 * t_val * (1.0 - 0.5 * traits.anxiety))

    weights = {
        "puzzled": round(puzzled_w, 3),
        "vulnerable": round(vulnerable_w, 3),
        "wry_deflecting": round(wry_w, 3),
        "relieved": round(relieved_w, 3),
        "ashamed": round(ashamed_w, 3),
        "anxious": round(anxious_w, 3),
        "guarded": round(guarded_w, 3),
        "attentive": round(attentive_w, 3),
    }
    primary_emotion = max(weights, key=weights.get)

    # FACS Action Units (0..1, except asymmetric smirk in -1..1)
    au1 = _clamp(0.72 * anxious_w + 0.82 * vulnerable_w + 0.25 * ashamed_w + (0.30 if ctx.opener == "sigh" else 0.0))
    au2 = _clamp((0.55 if ctx.opener == "oh" else 0.0) + 0.22 * puzzled_w + 0.18 * traits.openness * t_val)
    au4 = _clamp(0.68 * puzzled_w + 0.52 * anxious_w + 0.42 * guarded_w + 0.45 * vulnerable_w + (0.30 if chest_pain_now else 0.0) - 0.30 * relieved_w)
    au5 = _clamp(0.48 * anxious_w + (0.35 if ctx.opener == "oh" else 0.0) - 0.25 * guarded_w)
    au6 = _clamp(0.65 * relieved_w + 0.35 * wry_w + 0.28 * t_val * traits.openness)
    au7 = _clamp(0.62 * puzzled_w + 0.35 * guarded_w + (0.32 if chest_pain_now else 0.0))
    au12 = _clamp(0.52 * relieved_w + 0.22 * t_val * traits.openness + (0.28 if ctx.opener == "laugh" and traits.anxiety > 0.5 else 0.0))
    smirk = _clamp(0.78 * wry_w + (0.25 if ctx.opener == "deflect" else 0.0), 0.0, 1.0)
    au14 = _clamp(0.65 * is_bluffing + 0.45 * wry_w + 0.30 * guarded_w)
    au15 = _clamp(0.68 * vulnerable_w + 0.42 * ashamed_w + (0.20 if chest_pain_now else 0.0) - 0.35 * wry_w)
    au17 = _clamp(0.48 * is_bluffing + 0.38 * guarded_w + 0.30 * ashamed_w)
    au23 = _clamp(0.58 * guarded_w + 0.45 * ashamed_w + (0.30 if ctx.judgemental else 0.0) - 0.35 * traits.openness)

    # Gaze & eye-contact dynamics
    eye_contact = _clamp(
        0.42 + 0.46 * t_val + 0.14 * traits.openness
        - 0.28 * ashamed_w - (0.22 if is_bluffing else 0.0) - 0.12 * anxious_w,
        0.15, 0.95,
    )
    if ashamed_w > 0.45 or is_bluffing:
        gaze_bias = [-0.34, -0.28]  # classic down-away gaze break on shame/minimisation
    elif puzzled_w > 0.5:
        gaze_bias = [0.08, 0.06]
    elif ctx.phase == "thinking":
        gaze_bias = [0.26, 0.18]    # episodic recall look-away during turn gap
    else:
        gaze_bias = [0.0, 0.0]

    # Physiological rates & head/body posture
    blink_rate = round(13.0 + 16.0 * anxious_w + (5.0 if is_bluffing else 0.0) + (4.0 if puzzled_w > 0.5 else 0.0), 1)
    breath_rate = round(12.5 + 9.5 * anxious_w + (3.0 if chest_pain_now else 0.0) - 1.5 * relieved_w, 1)
    breath_depth = round(_clamp(0.32 + 0.28 * anxious_w + (0.50 if ctx.opener == "sigh" else 0.0)), 3)

    head_yaw = round(
        (-4.5 * guarded_w - 3.5 * is_bluffing) * (1.0 - 0.6 * t_val), 2
    )
    head_pitch = round(
        -5.5 * ashamed_w - 3.0 * vulnerable_w + 2.5 * wry_w + (2.0 if t_val > 0.65 else -1.5 * guarded_w), 2
    )
    head_roll = round(
        (6.5 if jargon_confused else 0.0) + (3.2 if ctx.opener == "deflect" else 0.0) + (2.2 * relieved_w), 2
    )
    # Positive lean = leans subtly in as trust builds; negative = pulls slightly back when guarded/judged
    lean = round(_clamp((t_val - 0.45) * 0.85 + 0.20 * traits.openness - (0.35 if ctx.judgemental else 0.0), -0.5, 0.6), 3)
    shoulder_tension = round(_clamp(0.25 + 0.52 * anxious_w + 0.32 * guarded_w - 0.35 * relieved_w - 0.25 * t_val), 3)

    # Ekman micro-expression: when a high-bluff persona is asked a sensitive question, flash hidden worry for ~260ms before masking!
    micro = None
    if traits.bluff >= 0.5 and (ctx.sensitive or deep_fear) and wry_w >= 0.25:
        micro = {"kind": "suppressed_worry", "duration_ms": 260, "intensity": round(_clamp(0.45 + 0.45 * traits.bluff), 2)}
    elif ctx.judgemental:
        micro = {"kind": "guarded_flinch", "duration_ms": 220, "intensity": 0.65}

    return {
        "emotion": primary_emotion,
        "emotion_weights": weights,
        "trust": t_val,
        "trust_vector": asdict(tvec),
        "unlocks": {
            "tier_2": t_val >= theta.get("2", 0.45),
            "tier_3": t_val >= theta.get("3", 0.68),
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
        "facs": {
            "au1_inner_brow_raise": round(au1, 3),
            "au2_outer_brow_raise": round(au2, 3),
            "au4_brow_lowerer": round(au4, 3),
            "au5_upper_lid_raiser": round(au5, 3),
            "au6_cheek_raiser": round(au6, 3),
            "au7_lid_tightener": round(au7, 3),
            "au12_lip_corner_puller": round(au12, 3),
            "au12_asymmetric_smirk": round(smirk, 3),
            "au14_dimpler": round(au14, 3),
            "au15_lip_corner_depressor": round(au15, 3),
            "au17_chin_raiser": round(au17, 3),
            "au23_lip_tightener": round(au23, 3),
        },
        "nonverbal": {
            "eye_contact": round(eye_contact, 3),
            "gaze_bias": gaze_bias,
            "saccade_rate": round(0.7 + 1.4 * anxious_w, 2),
            "blink_rate_per_min": blink_rate,
            "breath_rate_per_min": breath_rate,
            "breath_depth": breath_depth,
            "head_pose": {"yaw": head_yaw, "pitch": head_pitch, "roll": head_roll, "lean": lean},
            "shoulder_tension": shoulder_tension,
            "skin_flush": round(_clamp(0.45 * anxious_w + 0.55 * ashamed_w), 3),
            "skin_pallor": round(_clamp((0.42 if chest_pain_now else 0.0) + 0.28 * vulnerable_w), 3),
            "opener": ctx.opener,
            "phase": ctx.phase,
        },
        "micro_expression": micro,
    }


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
) -> dict:
    """Build complete Avatar Generator SDK config + current emotional state."""
    try:
        case = prompts.load_case(case_id)
    except FileNotFoundError:
        case = {"id": case_id, "identity": {"name": "Simulated Patient", "age": 50, "sex": "male", "job": ""},
                "vocabulary": {"does_not_understand": []}}

    raw_id = {**case.get("identity", {}), **(identity_overrides or {})}
    age = int(round(_clamp(raw_id.get("age", 58), 18, 92)))
    gender = normalize_gender(raw_id.get("gender") or raw_id.get("sex") or "male")
    name = raw_id.get("name") or "Patient"
    job = raw_id.get("job") or ""

    traits = delivery.persona_traits(patient, trait_overrides)
    theta = _theta_for(patient, trait_overrides)

    persona_label = patient
    try:
        persona_label = prompts.persona("patients", patient).get("label", patient)
    except KeyError:
        pass

    jargon_terms = tuple(case.get("vocabulary", {}).get("does_not_understand", ()))
    feats = delivery.features(question, jargon_terms) if question else {"sensitive": False, "empathy": False, "jargon": False}
    ctx = AvatarTurnContext(
        question=question,
        sensitive=feats["sensitive"],
        empathy=feats["empathy"],
        jargon=feats["jargon"],
        open_question=bool(OPEN_QUESTION.search(question)) if question else False,
        judgemental=bool(JUDGEMENTAL.search(question)) if question else False,
        opener=opener,
        phase=(state or {}).get("phase", "idle"),
        bluffing=bluffing,
        fact_ids=list(fact_ids or []),
        turn=int((state or {}).get("turn", 0)),
    )

    st = state or {}
    avatar_state = compute_avatar_state(
        traits=traits,
        theta_by_tier=theta,
        trust=st.get("trust"),
        trust_vector=st.get("trust_vector"),
        ctx=ctx,
    )

    return {
        "identity": {
            "name": name,
            "age": age,
            "gender": gender,
            "job": job,
        },
        "morph": compute_demographic_morph(age, gender),
        "persona": {
            "id": patient,
            "label": persona_label,
            **asdict(traits),
            "theta_by_tier": theta,
        },
        "state": avatar_state,
    }
