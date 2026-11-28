/**
 * VIP Human Patient Video-Call Avatar & Real-Time Emotion SDK (`web/avatar-sdk.js`)
 *
 * Engineered for lifelike GP consultation telehealth presence with zero GPU `NaN` artifacts,
 * zero rubber-sheet mesh stretching, and smooth, critically-damped speech & facial biomechanics:
 * - 4:3 GP Consultation Office medium chest-up framing (`896x672`) with rock-solid background stability.
 * - Per-pixel anatomical articulation in `FRAG_SRC` (896x672 sub-pixel precision instead of coarse triangle stretching):
 *   1. Landmark-registered photographic open-mouth blendshape (`male_58_talk.webp`) with exact mandible registration.
 *   2. Skull-anchored dental arch + mandible-anchored jaw/lip cushion (`mouth_interior.webp`) so teeth progressively
 *      reveal as the jaw drops without ever stretching vertically.
 *   3. Supraorbital-masked brow articulation (brow motion never pulls eyelids/eyeballs) + subtle zygomatic cheek/lip lift.
 * - Critically-damped 2nd-order spring-damper jaw/lip physics + pre-parsed syllable coarticulation envelope
 *   (zero character-hopping jitter, zero syllable-rate head bobbing).
 */

const DEFAULT_MANIFEST_URL = "/static/avatars/manifest.json";

export const PERSONA_PRESETS = {
  downplayer: {
    id: "downplayer",
    label: "Dry-humoured downplayer",
    trust_start: 0.35,
    theta_by_tier: { 1: 0.0, 2: 0.48, 3: 0.70 },
    bluff: 0.75,
    vocabulary: 0.20,
    openness: 0.25,
    anxiety: 0.25,
    humour: 0.80,
    verbosity: 0.20,
  },
  anxious: {
    id: "anxious",
    label: "Anxious catastrophiser",
    trust_start: 0.55,
    theta_by_tier: { 1: 0.0, 2: 0.35, 3: 0.55 },
    bluff: 0.35,
    vocabulary: 0.30,
    openness: 0.70,
    anxiety: 0.85,
    humour: 0.15,
    verbosity: 0.75,
  },
  stoic: {
    id: "stoic",
    label: "Stoic introvert",
    trust_start: 0.40,
    theta_by_tier: { 1: 0.0, 2: 0.50, 3: 0.72 },
    bluff: 0.55,
    vocabulary: 0.25,
    openness: 0.15,
    anxiety: 0.20,
    humour: 0.15,
    verbosity: 0.15,
  },
  cooperative: {
    id: "cooperative",
    label: "Warm, open patient",
    trust_start: 0.65,
    theta_by_tier: { 1: 0.0, 2: 0.30, 3: 0.50 },
    bluff: 0.15,
    vocabulary: 0.45,
    openness: 0.80,
    anxiety: 0.30,
    humour: 0.45,
    verbosity: 0.60,
  },
};

const MALE_ANCHORS = [[26, "male_26"], [58, "male_58"], [76, "male_76"]];
const FEMALE_ANCHORS = [[26, "female_26"], [45, "female_45"], [76, "female_76"]];

const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, Number.isFinite(+v) ? +v : lo));
const lerp = (a, b, t) => a + (b - a) * t;

/** Critically-damped 2nd-order spring-damper step (`omega` in rad/s). Guarantees C1 smooth velocity with zero overshoot/jitter. */
function springStep(pos, vel, target, omega, dt) {
  const f = 1 + 2 * dt * omega;
  const oo = omega * omega;
  const hoo = dt * oo;
  const hhoo = dt * hoo;
  const detInv = 1 / (f + hhoo);
  const nextPos = (f * pos + dt * vel + hhoo * target) * detInv;
  const nextVel = (vel + hoo * (target - pos)) * detInv;
  return [nextPos, nextVel];
}

/** Build a smooth, coarticulated syllable viseme schedule from text (replaces jittery character-stepping). */
function buildSyllableSchedule(text, totalMs) {
  const clean = String(text || "Well, honestly it is probably nothing.").trim();
  const tokens = clean.match(/[a-zA-Z']+|[,.!?;:—–-]+/g) || ["well"];
  const units = [];

  for (const tok of tokens) {
    if (/^[,.!?;:—–-]+$/.test(tok)) {
      units.push({ pause: true, weight: tok.includes(",") ? 0.85 : 1.35, open: 0.02, spread: 0.06, pucker: 0.04, bilabial: false });
      continue;
    }
    const lower = tok.toLowerCase();
    // Split word into approximate vowel-centered syllable nuclei
    const nuclei = lower.match(/[^aeiouy]*[aeiouy]+(?:[^aeiouy]+(?=[^aeiouy][aeiouy])|[^aeiouy]*$)|[a-z]+/g) || [lower];
    nuclei.forEach((syl, idx) => {
      const bilabial = /^[mbp]/.test(syl);
      const rounded = /oo|ou|ow|aw|u|o|w/.test(syl);
      const wide = /ee|ea|ai|ay|ey|i|e/.test(syl) && !rounded;
      const openVowel = /aa|ah|ar|al|a|o/.test(syl);
      const stressed = idx === 0 && lower.length > 3 ? 1.12 : 0.94;

      const open = clamp((openVowel ? 0.52 : rounded ? 0.38 : wide ? 0.34 : 0.40) * stressed, 0.18, 0.62);
      const spread = wide ? 0.34 : openVowel ? 0.14 : 0.06;
      const pucker = rounded ? 0.36 : 0.04;
      units.push({
        pause: false,
        weight: Math.max(0.72, Math.min(1.45, 0.65 + syl.length * 0.14)),
        open,
        spread,
        pucker,
        bilabial,
      });
    });
  }

  if (!units.length) {
    units.push({ pause: false, weight: 1, open: 0.35, spread: 0.12, pucker: 0.05, bilabial: false });
  }

  const sumW = units.reduce((acc, u) => acc + u.weight, 0) || 1;
  const dur = Math.max(350, totalMs);
  let cursor = 0;
  return units.map((u) => {
    const span = (u.weight / sumW) * dur;
    const item = { ...u, t0: cursor, t1: cursor + span };
    cursor += span;
    return item;
  });
}

export function normalizeGender(raw) {
  const s = String(raw || "male").trim().toLowerCase();
  if (["f", "female", "woman", "girl", "she", "her"].includes(s)) return "female";
  if (["nb", "nonbinary", "non-binary", "neutral", "other", "androgynous", "x"].includes(s)) return "nonbinary";
  return "male";
}

function bracketBlend(age, anchors) {
  if (age <= anchors[0][0] + 0.25) return [anchors[0][1], anchors[0][1], 0];
  if (age >= anchors[anchors.length - 1][0] - 0.25) {
    const last = anchors[anchors.length - 1][1];
    return [last, last, 0];
  }
  for (let i = 0; i < anchors.length - 1; i++) {
    const [a0, id0] = anchors[i];
    const [a1, id1] = anchors[i + 1];
    if (Math.abs(age - a0) <= 0.25) return [id0, id0, 0];
    if (Math.abs(age - a1) <= 0.25) return [id1, id1, 0];
    if (age > a0 && age < a1) {
      return [id0, id1, clamp((age - a0) / Math.max(1, a1 - a0))];
    }
  }
  return [anchors[0][1], anchors[0][1], 0];
}

export function computeDemographicMorph(age = 58, gender = "male") {
  const a = clamp(age, 18, 92);
  const g = normalizeGender(gender);
  let primary, secondary, blend;
  if (g === "female") {
    [primary, secondary, blend] = bracketBlend(a, FEMALE_ANCHORS);
  } else if (g === "male") {
    [primary, secondary, blend] = bracketBlend(a, MALE_ANCHORS);
  } else {
    const [m0, m1, mt] = bracketBlend(a, MALE_ANCHORS);
    const [f0, f1, ft] = bracketBlend(a, FEMALE_ANCHORS);
    primary = mt > 0.5 ? m1 : m0;
    secondary = ft > 0.5 ? f1 : f0;
    blend = 0.5;
  }
  return {
    primary,
    secondary,
    blend: +blend.toFixed(3),
    skin_creases: +(clamp((a - 22) / 62) ** 1.15).toFixed(3),
    hair_silver: +(clamp((a - 36) / 44) ** 1.1).toFixed(3),
    under_eye: +(clamp((a - 28) / 58) * 0.75).toFixed(3),
    youth_smooth: +(clamp((30 - a) / 12) * 0.5).toFixed(3),
  };
}

export function computeClientAvatarState(persona, trustState = {}, turn = {}) {
  const p = { ...PERSONA_PRESETS.downplayer, ...(persona || {}) };
  const theta = { 1: 0, 2: 0.48, 3: 0.70, ...(p.theta_by_tier || {}) };

  const baseTrust = trustState.trust != null ? clamp(trustState.trust) : clamp(p.trust_start);
  const tvIn = trustState.trust_vector || trustState.trustVector || {};
  let rapport = tvIn.rapport != null ? clamp(tvIn.rapport) : baseTrust;
  let safety = tvIn.emotional_safety != null ? clamp(tvIn.emotional_safety)
    : tvIn.emotionalSafety != null ? clamp(tvIn.emotionalSafety)
      : clamp(baseTrust - 0.08 * p.bluff - 0.05 * p.anxiety + 0.04);
  let clinical = tvIn.clinical_confidence != null ? clamp(tvIn.clinical_confidence)
    : tvIn.clinicalConfidence != null ? clamp(tvIn.clinicalConfidence)
      : clamp(baseTrust + 0.12);

  if (turn.empathy) { rapport = clamp(rapport + 0.08); safety = clamp(safety + 0.09); }
  if (turn.openQuestion) { rapport = clamp(rapport + 0.04); safety = clamp(safety + 0.03); }
  if (turn.jargon) { clinical = clamp(clinical - 0.12); rapport = clamp(rapport - 0.04); }
  if (turn.judgemental) { safety = clamp(safety - 0.14); rapport = clamp(rapport - 0.08); }

  if (trustState.trust != null) {
    const cur = 0.45 * rapport + 0.35 * safety + 0.20 * clinical;
    const diff = baseTrust - cur;
    rapport = clamp(rapport + diff * 0.9);
    safety = clamp(safety + diff * 0.9);
    clinical = clamp(clinical + diff * 0.7);
  }
  const tVal = trustState.trust != null
    ? baseTrust
    : clamp(0.45 * rapport + 0.35 * safety + 0.20 * clinical);

  const facts = new Set(turn.fact_ids || turn.factIds || []);
  const deepFear = facts.has("family_hx") || facts.has("ice") || !!turn.deepFear;
  const shameTopic = facts.has("smoking") || facts.has("bp_meds") || facts.has("exercise_diet") || !!turn.shame;
  const chestPain = facts.has("cc_tight") || facts.has("radiation") || facts.has("breathless") || !!turn.chestDistress;
  const opener = turn.opener || "direct";
  const phase = turn.phase || "idle";

  const isBluffing = !!turn.bluffing || (p.bluff >= 0.55 && (turn.sensitive || shameTopic) && safety < (+theta[2] || 0.48) + 0.1);
  const jargonConfused = !!turn.jargon && p.vocabulary < 0.55;

  let guardedW = clamp((1 - tVal) * (0.65 + 0.55 * p.bluff - 0.35 * p.openness));
  let anxiousW = clamp(p.anxiety * (0.65 + (turn.sensitive ? 0.35 : 0) - 0.20 * safety));
  let wryW = clamp(p.humour * p.bluff * ((opener === "deflect" || opener === "laugh" || isBluffing) ? 1.25 : 0.35));
  let puzzledW = jargonConfused ? 0.88 : (opener === "echo" ? 0.25 : 0);
  let ashamedW = clamp(((shameTopic || isBluffing) ? 0.75 : 0) * (1 - safety) + (turn.judgemental ? 0.35 : 0));
  let vulnerableW = clamp(deepFear ? 0.88 : (turn.sensitive && tVal >= (+theta[3] || 0.70) ? 0.45 : 0));
  let relievedW = clamp((turn.empathy ? 0.72 : 0) * (0.5 + 0.5 * tVal));
  let attentiveW = clamp(0.30 + 0.55 * tVal * (1 - 0.5 * p.anxiety));

  if (turn.emotion && turn.emotion !== "auto") {
    const em = turn.emotion;
    guardedW = em === "guarded" ? 0.92 : guardedW * 0.25;
    anxiousW = em === "anxious" ? 0.92 : anxiousW * 0.25;
    wryW = em === "wry_deflecting" || em === "wry" ? 0.92 : wryW * 0.2;
    puzzledW = em === "puzzled" || em === "confused" ? 0.92 : puzzledW * 0.2;
    ashamedW = em === "ashamed" ? 0.90 : ashamedW * 0.2;
    vulnerableW = em === "vulnerable" ? 0.92 : vulnerableW * 0.2;
    relievedW = em === "relieved" ? 0.92 : relievedW * 0.2;
    attentiveW = em === "attentive" || em === "calm" ? 0.90 : 0.25;
  }

  const weights = {
    puzzled: puzzledW,
    vulnerable: vulnerableW,
    wry_deflecting: wryW,
    relieved: relievedW,
    ashamed: ashamedW,
    anxious: anxiousW,
    guarded: guardedW,
    attentive: attentiveW,
  };
  let emotion = "attentive";
  let best = -1;
  for (const [k, v] of Object.entries(weights)) {
    if (v > best) { best = v; emotion = k; }
  }

  const photoWorry = clamp(0.78 * anxiousW + 0.85 * vulnerableW + 0.42 * puzzledW + (chestPain ? 0.35 : 0) - 0.35 * relievedW);
  const photoWarm = clamp(0.72 * wryW + 0.78 * relievedW + 0.32 * Math.max(0, tVal - 0.50) * p.openness - 0.45 * photoWorry);

  const au1 = clamp(0.72 * anxiousW + 0.82 * vulnerableW + 0.25 * ashamedW + (opener === "sigh" ? 0.30 : 0));
  const au2 = clamp((opener === "oh" ? 0.55 : 0) + 0.22 * puzzledW + 0.18 * p.openness * tVal);
  const au4 = clamp(0.68 * puzzledW + 0.52 * anxiousW + 0.42 * guardedW + 0.45 * vulnerableW + (chestPain ? 0.30 : 0) - 0.30 * relievedW);
  const au5 = clamp(0.48 * anxiousW + (opener === "oh" ? 0.35 : 0) - 0.25 * guardedW);
  const au6 = clamp(0.65 * relievedW + 0.35 * wryW + 0.28 * tVal * p.openness);
  const au7 = clamp(0.62 * puzzledW + 0.35 * guardedW + (chestPain ? 0.32 : 0));
  const au12 = clamp(0.52 * relievedW + 0.22 * tVal * p.openness + (opener === "laugh" && p.anxiety > 0.5 ? 0.28 : 0));
  const smirk = clamp(0.78 * wryW + (opener === "deflect" ? 0.25 : 0));
  const au14 = clamp((isBluffing ? 0.65 : 0) + 0.45 * wryW + 0.30 * guardedW);
  const au15 = clamp(0.68 * vulnerableW + 0.42 * ashamedW + (chestPain ? 0.20 : 0) - 0.35 * wryW);
  const au17 = clamp((isBluffing ? 0.48 : 0) + 0.38 * guardedW + 0.30 * ashamedW);
  const au23 = clamp(0.58 * guardedW + 0.45 * ashamedW + (turn.judgemental ? 0.30 : 0) - 0.35 * p.openness);

  let gesture = turn.gesture || { kind: "none", intensity: 0, duration_ms: 0 };
  if (!turn.gesture) {
    if (chestPain || deepFear) gesture = { kind: "chest_touch", intensity: clamp(0.60 + 0.35 * (anxiousW + vulnerableW)), duration_ms: 3400 };
    else if (isBluffing || opener === "deflect" || opener === "well") gesture = { kind: "shrug", intensity: clamp(0.50 + 0.42 * p.bluff), duration_ms: 1700 };
    else if (jargonConfused || opener === "um" || opener === "echo") gesture = { kind: "head_tilt_inquire", intensity: 0.75, duration_ms: 2200 };
  }

  const eyeContact = clamp(0.42 + 0.46 * tVal + 0.14 * p.openness - 0.28 * ashamedW - (isBluffing ? 0.22 : 0) - 0.12 * anxiousW, 0.18, 0.95);
  const gazeBias = (ashamedW > 0.45 || isBluffing)
    ? [-0.34, -0.22]
    : puzzledW > 0.5 ? [0.05, 0.03] : phase === "thinking" ? [0.26, 0.15] : [0, 0];

  const micro = (p.bluff >= 0.5 && (turn.sensitive || deepFear) && wryW >= 0.25)
    ? { kind: "suppressed_worry", duration_ms: 280, intensity: clamp(0.48 + 0.42 * p.bluff) }
    : turn.judgemental ? { kind: "guarded_flinch", duration_ms: 240, intensity: 0.65 } : null;

  return {
    emotion,
    emotion_weights: weights,
    blendshapes: { worry: photoWorry, warm_wry: photoWarm },
    gesture,
    trust: +tVal.toFixed(3),
    trust_vector: {
      rapport: +rapport.toFixed(3),
      emotional_safety: +safety.toFixed(3),
      clinical_confidence: +clinical.toFixed(3),
    },
    unlocks: {
      tier_2: tVal >= (+theta[2] || 0.48),
      tier_3: tVal >= (+theta[3] || 0.70),
      theta_by_tier: theta,
    },
    flags: {
      bluffing: isBluffing,
      jargon_confused: jargonConfused,
      sensitive: !!turn.sensitive,
      empathy: !!turn.empathy,
      chest_distress: chestPain,
      deep_fear: deepFear,
    },
    facs: {
      au1_inner_brow_raise: au1,
      au2_outer_brow_raise: au2,
      au4_brow_lowerer: au4,
      au5_upper_lid_raiser: au5,
      au6_cheek_raiser: au6,
      au7_lid_tightener: au7,
      au12_lip_corner_puller: au12,
      au12_asymmetric_smirk: smirk,
      au14_dimpler: au14,
      au15_lip_corner_depressor: au15,
      au17_chin_raiser: au17,
      au23_lip_tightener: au23,
    },
    nonverbal: {
      eye_contact: eyeContact,
      gaze_bias: gazeBias,
      saccade_rate: 0.72 + 1.25 * anxiousW,
      blink_rate_per_min: 13.5 + 15.0 * anxiousW + (isBluffing ? 5 : 0) + (puzzledW > 0.5 ? 4 : 0),
      breath_rate_per_min: 12.5 + 9.0 * anxiousW + (chestPain ? 3 : 0) - 1.5 * relievedW,
      breath_depth: clamp(0.34 + 0.26 * anxiousW + (opener === "sigh" ? 0.45 : 0)),
      head_pose: {
        yaw: (-4.2 * guardedW - 3.2 * (isBluffing ? 1 : 0)) * (1 - 0.6 * tVal),
        pitch: -4.5 * ashamedW - 2.8 * vulnerableW + 2.0 * wryW + (tVal > 0.65 ? 1.8 : -1.2 * guardedW),
        roll: (puzzledW > 0.5 ? 6.2 : 0) + (opener === "deflect" ? 3.0 : 0) + 2.2 * relievedW,
        lean: clamp((tVal - 0.45) * 0.75 + 0.18 * p.openness - (turn.judgemental ? 0.30 : 0), -0.45, 0.55),
      },
      shoulder_tension: clamp(0.25 + 0.48 * anxiousW + 0.28 * guardedW - 0.32 * relievedW - 0.22 * tVal),
      skin_flush: clamp(0.42 * anxiousW + 0.50 * ashamedW),
      skin_pallor: clamp((chestPain ? 0.38 : 0) + 0.25 * vulnerableW),
      opener,
      phase,
    },
    micro_expression: micro,
  };
}

function lerp2(a, b, t) { return [lerp(a[0], b[0], t), lerp(a[1], b[1], t)]; }

function blendLandmarks(lmA, lmB, t) {
  if (!lmB || t <= 0.001) return lmA;
  if (!lmA || t >= 0.999) return lmB;
  const side = (s) => ({
    center: lerp2(lmA[s].center, lmB[s].center, t),
    inner: lerp2(lmA[s].inner, lmB[s].inner, t),
    outer: lerp2(lmA[s].outer, lmB[s].outer, t),
    upper_lid: lerp(lmA[s].upper_lid, lmB[s].upper_lid, t),
    lower_lid: lerp(lmA[s].lower_lid, lmB[s].lower_lid, t),
    iris_r: lerp(lmA[s].iris_r, lmB[s].iris_r, t),
  });
  return {
    left_eye: side("left_eye"),
    right_eye: side("right_eye"),
    brows: {
      y: lerp(lmA.brows.y, lmB.brows.y, t),
      left_inner: lerp2(lmA.brows.left_inner, lmB.brows.left_inner, t),
      left_arch: lerp2(lmA.brows.left_arch, lmB.brows.left_arch, t),
      left_outer: lerp2(lmA.brows.left_outer, lmB.brows.left_outer, t),
      right_inner: lerp2(lmA.brows.right_inner, lmB.brows.right_inner, t),
      right_arch: lerp2(lmA.brows.right_arch, lmB.brows.right_arch, t),
      right_outer: lerp2(lmA.brows.right_outer, lmB.brows.right_outer, t),
    },
    nose: {
      bridge: lerp2(lmA.nose.bridge, lmB.nose.bridge, t),
      tip: lerp2(lmA.nose.tip, lmB.nose.tip, t),
      base_y: lerp(lmA.nose.base_y, lmB.nose.base_y, t),
      half_w: lerp(lmA.nose.half_w, lmB.nose.half_w, t),
    },
    mouth: {
      center: lerp2(lmA.mouth.center, lmB.mouth.center, t),
      half_w: lerp(lmA.mouth.half_w, lmB.mouth.half_w, t),
      upper_lip_h: lerp(lmA.mouth.upper_lip_h, lmB.mouth.upper_lip_h, t),
      lower_lip_h: lerp(lmA.mouth.lower_lip_h, lmB.mouth.lower_lip_h, t),
    },
    head: {
      crown_y: lerp(lmA.head.crown_y, lmB.head.crown_y, t),
      chin_y: lerp(lmA.head.chin_y, lmB.head.chin_y, t),
      head_half_w: lerp(lmA.head.head_half_w, lmB.head.head_half_w, t),
      jaw_half_w: lerp(lmA.head.jaw_half_w, lmB.head.jaw_half_w, t),
      neck_y: lerp(lmA.head.neck_y, lmB.head.neck_y, t),
    },
  };
}

// ---------------- WebGL2 Shaders (100% NaN-Free on D3D11/ANGLE, Metal, Vulkan & OpenGL) ----------------
// VERT_SRC handles ONLY smooth whole-head/torso posture & dual-rig landmark correspondence.
// Local facial articulation (lips, jaw, eyelids, gaze, brows, cheeks) runs per-pixel in FRAG_SRC!
const VERT_SRC = `#version 300 es
precision highp float;

in vec2 aGrid; // [0..1] x [0..1], y=0 top, y=1 bottom

uniform vec2 uLeftEye;
uniform vec2 uRightEye;
uniform vec2 uNoseTip;
uniform vec2 uMouthCenter;
uniform float uChinY;
uniform float uNeckY;
uniform float uHeadHalfW;

// Dual-portrait landmark correspondence offsets (zero when single anchor)
uniform vec2 uMouthDeltaA;
uniform vec2 uMouthDeltaB;
uniform vec2 uNoseDeltaA;
uniform vec2 uNoseDeltaB;
uniform float uChinDeltaA;
uniform float uChinDeltaB;
uniform vec2 uEyeLDeltaA;
uniform vec2 uEyeLDeltaB;
uniform vec2 uEyeRDeltaA;
uniform vec2 uEyeRDeltaB;

// Whole-subject posture, breathing & subtle gestures (never stretches skin features!)
uniform vec4 uHeadPose;   // yaw(deg), pitch(deg), roll(deg), lean
uniform vec2 uChairShift;
uniform float uBreath;
uniform float uShoulderTension;
uniform vec2 uShrugLR;
uniform float uChestGuard;
uniform vec2 uCamDrift;

out vec2 vCanon;
out vec2 vUvA;
out vec2 vUvB;
out float vHeadMask;
out float vTorsoMask;

float sq(float x) { return x * x; }

float gauss(vec2 p, vec2 c, vec2 r) {
  vec2 d = (p - c) / r;
  return exp(-0.5 * dot(d, d));
}

vec2 corrOffset(vec2 p, vec2 dEyeL, vec2 dEyeR, vec2 dNose, vec2 dMouth, float dChin) {
  vec2 off = vec2(0.0);
  off += dEyeL * gauss(p, uLeftEye, vec2(0.065, 0.055));
  off += dEyeR * gauss(p, uRightEye, vec2(0.065, 0.055));
  off += dNose * gauss(p, uNoseTip, vec2(0.075, 0.070));
  off += dMouth * gauss(p, uMouthCenter, vec2(0.105, 0.075));
  off.y += dChin * gauss(p, vec2(uMouthCenter.x, uChinY), vec2(0.115, 0.075));
  return off;
}

void main() {
  vec2 p = aGrid;
  vCanon = p;

  vUvA = p + corrOffset(p, uEyeLDeltaA, uEyeRDeltaA, uNoseDeltaA, uMouthDeltaA, uChinDeltaA);
  vUvB = p + corrOffset(p, uEyeLDeltaB, uEyeRDeltaB, uNoseDeltaB, uMouthDeltaB, uChinDeltaB);

  // Pin outer frame borders so background bookshelves, frames & walls stay 100% straight (all smoothstep lo < hi!)
  float edgePin = smoothstep(0.02, 0.16, p.x) * (1.0 - smoothstep(0.84, 0.98, p.x))
                * smoothstep(0.02, 0.10, p.y);

  // Smooth anatomical head volume (strictly non-negative squared terms — zero pow() NaN risk!)
  float hw = max(0.145, uHeadHalfW * 1.08);
  vec2 hc = (p - vec2(0.50, 0.36)) / vec2(hw, 0.255);
  float headMask = exp(-0.5 * dot(hc, hc) * 1.30) * edgePin;

  // Tight foreground shoulder/torso mask (bx*bx + bx^4 super-Gaussian: completely NaN-free for all p.x!)
  float bx = (p.x - 0.50) / 0.235;
  float bx2 = bx * bx;
  float bodyX = exp(-0.5 * bx2 * (1.0 + 0.35 * bx2));
  float torsoMask = smoothstep(0.58, 0.74, p.y) * bodyX * edgePin;
  float subjectMask = clamp(headMask + torsoMask * 0.90, 0.0, 1.0);

  vHeadMask = headMask;
  vTorsoMask = torsoMask;

  vec2 disp = vec2(0.0);

  // 1. Subtle chair presence & calm breathing rise
  disp += uChairShift * subjectMask;
  disp.y -= (0.0036 * uBreath + 0.0052 * uShoulderTension) * torsoMask;
  disp.x += (p.x - 0.50) * (0.0028 * uBreath) * torsoMask;
  disp.y -= 0.0012 * uBreath * headMask;

  // 2. Subtle asymmetric shoulder shrug (kept strictly inside foreground shoulders)
  float shL = gauss(p, vec2(0.34, 0.79), vec2(0.105, 0.13)) * torsoMask;
  float shR = gauss(p, vec2(0.66, 0.79), vec2(0.105, 0.13)) * torsoMask;
  disp.y -= 0.015 * uShrugLR.x * shL + 0.012 * uShrugLR.y * shR;
  disp.x += -0.004 * uShrugLR.x * shL + 0.004 * uShrugLR.y * shR;

  // 3. Protective somatic posture draw-in when describing chest tightness
  float guardZone = gauss(p, vec2(0.38, 0.84), vec2(0.115, 0.13)) * torsoMask;
  disp.x += 0.016 * uChestGuard * guardZone;
  disp.y -= 0.015 * uChestGuard * guardZone;

  // 4. Rigid-feel head tilt, nod & subtle consultation lean around cervical neck pivot
  vec2 posed = p + disp;
  vec2 pivot = vec2(0.50, uNeckY);

  float leanScale = 1.0 + 0.018 * clamp(uHeadPose.w, -0.5, 0.6) * subjectMask;
  posed = pivot + (posed - pivot) * leanScale;

  float rollDeg = clamp(uHeadPose.z, -6.5, 6.5);
  float rollRad = radians(rollDeg) * (headMask * 0.88 + 0.12 * torsoMask);
  float cr = cos(rollRad), sr = sin(rollRad);
  vec2 rel = posed - pivot;
  posed = pivot + vec2(rel.x * cr - rel.y * sr, rel.x * sr + rel.y * cr);

  // Gentle, wide-envelope 2.5D head yaw/pitch (broad ellipsoid prevents cheek/nose stretching!)
  float yawRad = radians(clamp(uHeadPose.x, -8.0, 8.0));
  float pitchRad = radians(clamp(uHeadPose.y, -7.0, 7.0));
  float faceEllip = gauss(p, vec2(0.50, 0.42), vec2(0.155, 0.21)) * headMask;
  float noseRelief = 0.22 * gauss(p, uNoseTip, vec2(0.055, 0.065)) * headMask;
  posed.x += yawRad * 0.026 * (faceEllip + noseRelief);
  posed.y -= pitchRad * 0.022 * (faceEllip + noseRelief);

  posed += uCamDrift * smoothstep(0.0, 0.14, p.x) * (1.0 - smoothstep(0.86, 1.0, p.x))
                     * smoothstep(0.0, 0.14, p.y) * (1.0 - smoothstep(0.86, 1.0, p.y));

  gl_Position = vec4(posed.x * 2.0 - 1.0, 1.0 - posed.y * 2.0, 0.0, 1.0);
}
`;

const FRAG_SRC = `#version 300 es
precision highp float;

in vec2 vCanon;
in vec2 vUvA;
in vec2 vUvB;
in float vHeadMask;
in float vTorsoMask;

uniform sampler2D uTexA;
uniform sampler2D uTexB;
uniform sampler2D uTalkTex;
uniform sampler2D uMouthTex;
uniform float uMorphBlend;
uniform float uHasTalkTex;
uniform float uHasMouthTex;
uniform vec3 uTalkMeta; // (upper_lift, lower_drop, chin_drop)

uniform vec2 uLeftEye;
uniform vec4 uLeftEyeBounds;
uniform vec2 uRightEye;
uniform vec4 uRightEyeBounds;
uniform float uIrisR;

uniform vec2 uBrowInnerL;
uniform vec2 uBrowArchL;
uniform vec2 uBrowOuterL;
uniform vec2 uBrowInnerR;
uniform vec2 uBrowArchR;
uniform vec2 uBrowOuterR;

uniform vec2 uMouthCenter;
uniform float uMouthHalfW;
uniform float uUpperLipH;
uniform float uLowerLipH;
uniform float uChinY;

uniform vec2 uGaze;
uniform float uBlink;
uniform float uAu1;
uniform float uAu2;
uniform float uAu4;
uniform float uAu5;
uniform float uAu6;
uniform float uAu7;
uniform float uAu12;
uniform float uSmirk;
uniform float uAu14;
uniform float uAu15;
uniform float uAu17;
uniform float uAu23;
uniform float uMouthOpen;
uniform float uMouthSpread;
uniform float uMouthPucker;
uniform float uFlush;
uniform float uPallor;
uniform vec4 uAging;

out vec4 outColor;

float sq(float x) { return x * x; }

float gauss(vec2 p, vec2 c, vec2 r) {
  vec2 d = (p - c) / r;
  return exp(-0.5 * dot(d, d));
}

vec3 samplePortrait(vec2 deltaUv) {
  vec3 a = texture(uTexA, clamp(vUvA + deltaUv, 0.001, 0.999)).rgb;
  if (uMorphBlend <= 0.001) return a;
  vec3 b = texture(uTexB, clamp(vUvB + deltaUv, 0.001, 0.999)).rgb;
  return mix(a, b, uMorphBlend);
}

void evalEye(
  vec2 p, vec2 ec, float xMin, float xMax, float ulOpen, float llOpen,
  float closeAmt, float tearGlint,
  inout vec2 uvShift, inout float lidShade, inout float catchlight
) {
  float cx = 0.5 * (xMin + xMax);
  float hw = 0.5 * abs(xMax - xMin) * 1.08;
  float nx = (p.x - cx) / max(0.001, hw);
  if (abs(nx) >= 1.12) return;

  float arch = max(0.0, 1.0 - nx * nx);
  float yTopOpen = mix(ec.y + 0.0015, ulOpen, arch);
  float yBotOpen = mix(ec.y + 0.0032, llOpen, arch);

  float lidSweep = clamp(closeAmt, 0.0, 1.0);
  float yTopCur = mix(yTopOpen, yBotOpen + 0.0008, lidSweep * 0.90);
  float yBotCur = mix(yBotOpen, yTopOpen, lidSweep * 0.12 + 0.20 * uAu6 + 0.15 * uAu7);

  float hMask = 1.0 - smoothstep(0.76, 1.10, abs(nx));

  // Smooth curved upper-eyelid blink sweep (uses sq() — 100% NaN-safe!)
  if (lidSweep > 0.015 && p.y >= yTopOpen - 0.004 && p.y <= yTopCur + 0.003) {
    float span = max(0.002, yTopCur - (yTopOpen - 0.012));
    float tLid = clamp((p.y - (yTopOpen - 0.012)) / span, 0.0, 1.0);
    float srcY = mix(yTopOpen - 0.014, yTopOpen - 0.003, tLid);
    float cover = (1.0 - smoothstep(yTopCur - 0.0018, yTopCur + 0.0022, p.y)) * hMask;
    uvShift.y += (srcY - p.y) * cover;

    float lashCrease = exp(-sq((p.y - yTopCur) / 0.0024)) * hMask * lidSweep;
    float orbitalFold = exp(-sq((p.y - (yTopOpen - 0.002)) / 0.003)) * hMask * lidSweep;
    lidShade += (0.45 * lashCrease + 0.12 * orbitalFold);
  }

  // Open eye interior: subtle iris saccade + corneal catchlight + emotional tear meniscus
  if (p.y > yTopCur && p.y < yBotCur) {
    float openMask = smoothstep(0.0, 0.0028, p.y - yTopCur)
                   * smoothstep(0.0, 0.0028, yBotCur - p.y)
                   * hMask;
    uvShift -= uGaze * vec2(0.0058, 0.0038) * openMask;

    vec2 irisPos = ec + uGaze * vec2(0.0054, 0.0035);
    vec2 specPos = irisPos + vec2(-uIrisR * 0.30, -uIrisR * 0.26);
    float dSpec = length((p - specPos) / vec2(1.0, 1.25));
    float spec = exp(-sq(dSpec / max(0.0005, uIrisR * 0.21))) * openMask * (1.0 - lidSweep * 0.9);

    float meniscus = exp(-sq((p.y - (yBotCur - 0.0016)) / 0.0015))
                   * (1.0 - smoothstep(0.10, 0.65, abs(nx))) * tearGlint * (1.0 - lidSweep);

    catchlight = max(catchlight, spec * 0.18 + meniscus * 0.10);
  }
}

void main() {
  vec2 p = vCanon;
  vec2 uvShift = vec2(0.0);
  float lidShade = 0.0;
  float catchlight = 0.0;

  // ---------------- 1. Per-Pixel Anatomical Brow & Cheek Micro-Articulation ----------------
  // Strictly masked ABOVE the upper eyelids so moving eyebrows NEVER stretches the eyes!
  float eyeTopY = min(uLeftEyeBounds.z, uRightEyeBounds.z);
  float browShield = 1.0 - smoothstep(eyeTopY - 0.015, eyeTopY - 0.003, p.y);

  if (browShield > 0.005) {
    float wBiL = gauss(p, uBrowInnerL, vec2(0.028, 0.018)) * browShield;
    float wBiR = gauss(p, uBrowInnerR, vec2(0.028, 0.018)) * browShield;
    float wBoL = (gauss(p, uBrowArchL, vec2(0.032, 0.017)) + 0.6 * gauss(p, uBrowOuterL, vec2(0.026, 0.016))) * browShield;
    float wBoR = (gauss(p, uBrowArchR, vec2(0.032, 0.017)) + 0.6 * gauss(p, uBrowOuterR, vec2(0.026, 0.016))) * browShield;

    // In texture sampling, shifting uvShift.y POSITIVE moves skin features UPWARD on screen!
    uvShift.y += (0.0068 * uAu1 * (wBiL + wBiR) + 0.0052 * uAu2 * (wBoL + wBoR));
    // AU4 brow knit: pulls inner brows subtly downward and medially toward glabella
    uvShift.y -= 0.0046 * uAu4 * (wBiL + wBiR + 0.35 * (wBoL + wBoR));
    uvShift.x -= 0.0038 * uAu4 * (wBiL - wBiR);
  }

  // Subtle zygomatic cheek apple lift on genuine warmth / wry crinkle (masked below lower eyelids)
  float eyeBotY = max(uLeftEyeBounds.w, uRightEyeBounds.w);
  float cheekShield = smoothstep(eyeBotY + 0.004, eyeBotY + 0.018, p.y);
  if (uAu6 > 0.02 && cheekShield > 0.01) {
    float cL = gauss(p, uLeftEye + vec2(-0.008, 0.052), vec2(0.042, 0.034)) * cheekShield;
    float cR = gauss(p, uRightEye + vec2(0.008, 0.052), vec2(0.042, 0.034)) * cheekShield;
    uvShift.y += 0.0042 * uAu6 * (cL + cR);
  }

  // ---------------- 2. Subtle Per-Pixel Oral Commissure Expression (Smile / Smirk / Guarded) ----------------
  // Attenuated smoothly during active speech syllables so mouth corners NEVER fight speech articulation!
  float speechRelax = 1.0 - 0.72 * clamp(uMouthOpen * 1.9, 0.0, 1.0);
  float effMW = uMouthHalfW * (1.0 + 0.075 * uMouthSpread - 0.095 * uMouthPucker);

  vec2 mCornerL = uMouthCenter + vec2(-uMouthHalfW, 0.0);
  vec2 mCornerR = uMouthCenter + vec2(uMouthHalfW, 0.0);
  float wCL = gauss(p, mCornerL, vec2(0.028, 0.024));
  float wCR = gauss(p, mCornerR, vec2(0.028, 0.024));

  float liftL = (0.0058 * uAu12 + 0.0064 * uSmirk - 0.0038 * uAu15) * speechRelax;
  float liftR = (0.0058 * uAu12 + 0.0012 * uSmirk - 0.0038 * uAu15) * speechRelax;
  float pullOutL = (0.0042 * uAu12 + 0.0048 * uSmirk) * speechRelax;
  float pullOutR = (0.0042 * uAu12 + 0.0008 * uSmirk) * speechRelax;

  uvShift.y += liftL * wCL + liftR * wCR;
  uvShift.x += pullOutL * wCL - pullOutR * wCR;

  // Subtle lip press (AU23) & speech vowel rounding/spread around mouth corners
  float widthRatio = effMW / max(0.01, uMouthHalfW);
  float wMouthBand = gauss(p, uMouthCenter, vec2(uMouthHalfW * 1.35, 0.032));
  uvShift.x += (p.x - uMouthCenter.x) * (1.0 / widthRatio - 1.0) * wMouthBand * 0.65;
  if (uAu23 > 0.02 && uMouthOpen < 0.04) {
    float wLipPress = gauss(p, uMouthCenter, vec2(uMouthHalfW * 0.95, 0.018));
    uvShift.y -= (p.y - uMouthCenter.y) * 0.22 * uAu23 * wLipPress;
  }

  // ---------------- 3. Eyelids, Blink & Gaze ----------------
  float closeAmt = clamp(uBlink + 0.16 * uAu7 - 0.13 * uAu5, 0.0, 1.0);
  float tearGlint = clamp(0.70 * uAu1 + 0.30 * uFlush, 0.0, 1.0);

  evalEye(
    p, uLeftEye,
    min(uLeftEyeBounds.x, uLeftEyeBounds.y), max(uLeftEyeBounds.x, uLeftEyeBounds.y),
    uLeftEyeBounds.z, uLeftEyeBounds.w,
    closeAmt, tearGlint, uvShift, lidShade, catchlight
  );
  evalEye(
    p, uRightEye,
    min(uRightEyeBounds.x, uRightEyeBounds.y), max(uRightEyeBounds.x, uRightEyeBounds.y),
    uRightEyeBounds.z, uRightEyeBounds.w,
    closeAmt, tearGlint, uvShift, lidShade, catchlight
  );

  // ---------------- 4. Anatomically Grounded Speech & Oral Cavity (Zero Rubber Stretching!) ----------------
  float mNx = (p.x - uMouthCenter.x) / max(0.001, effMW);
  vec3 col;

  if (uHasTalkTex > 0.5 && uMorphBlend <= 0.01) {
    // PATH A: Landmark-registered Photographic Open-Mouth Blendshape (male_58_talk.webp)
    // Upper face & collar stay 100% locked; only the anatomical mandible interpolates cleanly!
    float openAmt = clamp(uMouthOpen, 0.0, 0.85);
    vec2 closedUv = vUvA + uvShift;
    vec2 talkUv = vUvA + uvShift;

    // Measured exact mandible displacement in male_58_talk.webp (occurs around conversational open=0.58)
    float refOpen = 0.58;
    float frac = clamp(openAmt / refOpen, 0.0, 1.18);
    float upperLiftRef = uTalkMeta.x;
    float lowerDropRef = uTalkMeta.y;

    // Mandible envelope: starts cleanly at lip seam, covers lower lip + chin boss, tapers to 0 before neck/collar!
    float mandX = exp(-0.5 * sq((p.x - uMouthCenter.x) / (effMW * 1.45)));
    float mandY = smoothstep(uMouthCenter.y - 0.005, uMouthCenter.y + 0.016, p.y)
                * (1.0 - smoothstep(uChinY - 0.032, uChinY + 0.018, p.y));
    float mandMask = mandX * mandY;

    // Tiny upper-vermilion lift (confined strictly below philtrum!)
    float upMask = exp(-0.5 * sq((p.x - uMouthCenter.x) / (effMW * 1.15)))
                 * smoothstep(uMouthCenter.y - 0.022, uMouthCenter.y - 0.003, p.y)
                 * (1.0 - smoothstep(uMouthCenter.y - 0.002, uMouthCenter.y + 0.006, p.y));

    float curDrop = lowerDropRef * frac;
    float curLift = upperLiftRef * frac;

    closedUv.y += (-curDrop * mandMask + curLift * upMask);
    talkUv.y += ((lowerDropRef - curDrop) * mandMask - (upperLiftRef - curLift) * upMask);

    vec3 cClosed = texture(uTexA, clamp(closedUv, 0.001, 0.999)).rgb;
    vec3 cTalk = texture(uTalkTex, clamp(talkUv, 0.001, 0.999)).rgb;

    float mouthCore = exp(-0.5 * (sq((p.x - uMouthCenter.x) / (effMW * 1.38))
                                + sq((p.y - (uMouthCenter.y + 0.016)) / 0.068)));
    float blendTalk = smoothstep(0.03, 0.36, openAmt) * smoothstep(0.04, 0.32, mouthCore);
    col = mix(cClosed, cTalk, blendTalk);
  } else {
    // PATH B: Skull-Anchored Dental Arch + Solid Mandible Jaw Pivot (mouth_interior.webp)
    // Upper teeth stay fixed to the maxilla (revealed progressively, NEVER stretched vertically!).
    float openAmt = clamp(uMouthOpen, 0.0, 0.80);
    float oralMix = 0.0;
    vec3 oralCol = vec3(0.0);
    float lowerLipSpec = 0.0;
    float innerLipShadow = 0.0;

    // Local lip-parting line follows subtle corner smile/droop
    float cornerCurve = -0.5 * (liftL * (1.0 - clamp(mNx + 1.0, 0.0, 2.0) * 0.5)
                              + liftR * clamp(mNx + 1.0, 0.0, 2.0) * 0.5) * max(0.0, mNx * mNx);
    float seamY = uMouthCenter.y + cornerCurve;

    if (openAmt > 0.005) {
      float archBase = max(0.0, 1.0 - mNx * mNx);
      float lipArch = archBase * sqrt(archBase); // smooth C1 arch^1.5 with zero pow()!

      // Human jaw ratio: upper vermilion lifts ~20%, mandible (lower lip + chin) drops ~80%
      float topGap = 0.0072 * openAmt * lipArch;
      float botGap = 0.0275 * openAmt * lipArch;

      float yTopInner = seamY - topGap;
      float yBotInner = seamY + botGap;

      if (abs(mNx) < 1.02 && p.y > yTopInner && p.y < yBotInner && (topGap + botGap) > 0.0005) {
        // Inside parted lips: sample upper teeth in SKULL-ANCHORED vertical coordinates!
        float skullDy = p.y - (seamY - topGap * 0.45);
        float fixedOralSpan = 0.029; // anatomical height of full open dental+tongue view
        float vSkull = clamp(skullDy / fixedOralSpan, 0.0, 1.0);
        // Blend slightly with lower tongue floor near bottom inner lip so tongue sits naturally above lower lip
        float vRel = (p.y - yTopInner) / max(0.0005, yBotInner - yTopInner);
        float atlasV = mix(vSkull, 0.88, smoothstep(0.65, 1.0, vRel) * 0.45);

        if (uHasMouthTex > 0.5) {
          vec2 mUv = vec2(0.5 + mNx * 0.46, clamp(atlasV, 0.03, 0.97));
          oralCol = texture(uMouthTex, mUv).rgb;
          // Natural shadow cast by upper & lower lips into oral cavity + dark buccal corners
          float topLipShadow = 0.54 + 0.46 * smoothstep(0.0, 0.0042, p.y - yTopInner);
          float botLipShadow = 0.68 + 0.32 * smoothstep(0.0, 0.0038, yBotInner - p.y);
          float cornerAO = 1.0 - 0.55 * sq(mNx);
          oralCol *= topLipShadow * botLipShadow * cornerAO;
        } else {
          oralCol = vec3(0.09, 0.04, 0.045);
        }

        float edgeDist = min(p.y - yTopInner, yBotInner - p.y);
        oralMix = smoothstep(0.0, 0.0020, edgeDist) * (1.0 - smoothstep(0.86, 1.01, abs(mNx)));
      } else {
        // Outside oral aperture: move upper vermilion slightly up & mandible (lower lip + chin) smoothly down!
        if (p.y <= yTopInner && abs(mNx) < 1.18) {
          float dUp = yTopInner - p.y;
          // Strictly confined to upper lip vermilion (zero philtrum/nose squash!)
          float upFalloff = exp(-sq(dUp / max(0.008, uUpperLipH * 1.15)));
          uvShift.y += topGap * upFalloff;
        } else if (p.y >= yBotInner) {
          // Solid anatomical mandible shift: carries lower lip AND chin pad smoothly down together,
          // tapering cleanly to zero at the jawline (uChinY) so neck/collar never stretches!
          float mandHoriz = exp(-0.5 * sq((p.x - uMouthCenter.x) / (effMW * 1.32)));
          float centerDrop = 0.0275 * openAmt;
          float localDrop = mix(centerDrop * mandHoriz, botGap, 1.0 - smoothstep(0.0, 0.022, p.y - yBotInner));
          float chinLo = min(uMouthCenter.y + uLowerLipH, uChinY - 0.01);
          float chinHi = max(chinLo + 0.02, uChinY + 0.018);
          float chinTaper = 1.0 - smoothstep(chinLo, chinHi, p.y);
          uvShift.y -= localDrop * chinTaper;

          float dBot = p.y - yBotInner;
          if (abs(mNx) < 0.95 && dBot < uLowerLipH * 0.85) {
            lowerLipSpec = exp(-sq((dBot - uLowerLipH * 0.28) / max(0.003, uLowerLipH * 0.25)))
                         * lipArch * min(1.0, openAmt * 2.2) * 0.042;
          }
        }
      }
    }

    col = samplePortrait(uvShift);
    col += vec3(lowerLipSpec);
    col = mix(col, oralCol, oralMix);
  }

  // ---------------- 5. Subtle Natural Expression Relighting ----------------
  col *= (1.0 - lidShade);
  col += vec3(0.96, 0.98, 1.0) * catchlight;

  if (uAu4 > 0.05 || uAu1 > 0.10) {
    vec2 glab = vec2(0.5 * (uLeftEye.x + uRightEye.x), 0.5 * (uLeftEye.y + uRightEye.y) - 0.026);
    float glabFold = exp(-sq((p.x - glab.x) / 0.010)) * exp(-sq((p.y - glab.y) / 0.025));
    col *= (1.0 - 0.072 * uAu4 * glabFold);
  }

  float smileL = clamp(uAu12 + uSmirk, 0.0, 1.0) * speechRelax;
  float smileR = clamp(uAu12 + 0.2 * uSmirk, 0.0, 1.0) * speechRelax;
  if (smileL > 0.05 || uAu6 > 0.05) {
    float appleL = gauss(p, uLeftEye + vec2(-0.012, 0.058), vec2(0.036, 0.026));
    float appleR = gauss(p, uRightEye + vec2(0.012, 0.058), vec2(0.036, 0.026));
    col *= 1.0 + 0.028 * (smileL * appleL + smileR * appleR + 0.35 * uAu6 * (appleL + appleR));

    vec2 nlfL = uMouthCenter + vec2(-effMW * 1.15, -0.015);
    vec2 nlfR = uMouthCenter + vec2(effMW * 1.15, -0.015);
    float foldL = gauss(p, nlfL, vec2(0.012, 0.030));
    float foldR = gauss(p, nlfR, vec2(0.012, 0.030));
    col *= 1.0 - 0.048 * (smileL * foldL + smileR * foldR);
  }

  if (uAging.x > 0.05 || uAging.w > 0.05) {
    vec3 blur = 0.25 * (
      samplePortrait(uvShift + vec2(0.0016, 0.0)) +
      samplePortrait(uvShift - vec2(0.0016, 0.0)) +
      samplePortrait(uvShift + vec2(0.0, 0.0020)) +
      samplePortrait(uvShift - vec2(0.0, 0.0020))
    );
    vec3 hiFreq = col - blur;
    float wrinkleZone = exp(-sq((p.y - 0.39) / 0.15)) * vHeadMask;
    col += hiFreq * (0.32 * uAging.x - 0.45 * uAging.w) * wrinkleZone;
  }

  float cheekL = gauss(p, uLeftEye + vec2(-0.012, 0.078), vec2(0.046, 0.040));
  float cheekR = gauss(p, uRightEye + vec2(0.012, 0.078), vec2(0.046, 0.040));
  float malar = clamp(cheekL + cheekR, 0.0, 1.0) * vHeadMask;
  col += vec3(0.036, -0.008, -0.010) * uFlush * malar;

  if (uPallor > 0.02) {
    float luma = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(col, vec3(luma * 1.01, luma * 1.02, luma * 1.03), 0.18 * uPallor * vHeadMask);
  }

  float vig = 1.0 - smoothstep(0.38, 1.15, length((p - vec2(0.5, 0.48)) * vec2(1.0, 0.9)));
  col *= mix(0.92, 1.01, vig);

  outColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

function compileShader(gl, type, src) {
  const sh = gl.createShader(type);
  gl.shaderSource(sh, src);
  gl.compileShader(sh);
  if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
    const info = gl.getShaderInfoLog(sh);
    gl.deleteShader(sh);
    throw new Error("Avatar shader compile error: " + info);
  }
  return sh;
}

let _manifestPromise = null;
const _imageCache = new Map();

async function loadManifest(url = DEFAULT_MANIFEST_URL) {
  if (!_manifestPromise) {
    _manifestPromise = fetch(url).then((r) => {
      if (!r.ok) throw new Error(`Avatar manifest ${r.status}`);
      return r.json();
    });
  }
  return _manifestPromise;
}

function loadImage(url) {
  if (_imageCache.has(url)) return _imageCache.get(url);
  const p = new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`Failed to load portrait ${url}`));
    img.src = url;
  });
  _imageCache.set(url, p);
  return p;
}

export class PatientAvatar {
  constructor(mount, options = {}) {
    this.mount = typeof mount === "string" ? document.querySelector(mount) : mount;
    if (!this.mount) throw new Error("PatientAvatar: mount element not found");

    this.options = options;
    this.manifestUrl = options.manifestUrl || DEFAULT_MANIFEST_URL;
    this.manifest = null;
    this.destroyed = false;
    this.listeners = new Set();

    const initPersona = typeof options.persona === "string"
      ? (PERSONA_PRESETS[options.persona] || PERSONA_PRESETS.downplayer)
      : { ...PERSONA_PRESETS.downplayer, ...(options.persona || {}) };

    this.identity = {
      name: options.identity?.name || options.name || "Thomas Berger",
      age: clamp(options.identity?.age ?? options.age ?? 58, 18, 92),
      gender: normalizeGender(options.identity?.gender ?? options.identity?.sex ?? options.gender ?? "male"),
      job: options.identity?.job || "",
    };
    this.persona = initPersona;
    this.morph = computeDemographicMorph(this.identity.age, this.identity.gender);
    this.state = options.initialState || computeClientAvatarState(this.persona, { trust: options.trust });

    this.cur = {
      au1: 0, au2: 0, au4: 0, au5: 0, au6: 0, au7: 0,
      au12: 0, smirk: 0, au14: 0, au15: 0, au17: 0, au23: 0,
      yaw: 0, pitch: 0, roll: 0, lean: 0,
      shoulderTension: 0.3, flush: 0, pallor: 0,
      gazeX: 0, gazeY: 0, headFollowX: 0, headFollowY: 0, blink: 0,
      mouthOpen: 0, mouthOpenVel: 0,
      mouthSpread: 0, mouthSpreadVel: 0,
      mouthPucker: 0, mouthPuckerVel: 0,
      speakingEnv: 0,
      sighBoost: 0, shrugL: 0, shrugR: 0, chestGuard: 0,
    };

    const now = performance.now();
    this.clock = {
      lastT: now,
      breathPhase: Math.random() * Math.PI * 2,
      lifePhase: Math.random() * 20,
      nextBlinkAt: now + 1500,
      blinkStart: -1,
      doubleBlinkPending: false,
      nextSaccadeAt: now + 800,
      saccadeTarget: [0, 0],
      socialTriIdx: 0,
      microUntil: 0,
      microKind: null,
      microPeak: 0,
      sighStart: -1,
      shrugStart: -1,
      shrugIntensity: 0,
      chestGuardUntil: 0,
      chestGuardPeak: 0,
      nextNodAt: now + 2400,
      nodStart: -1,
      nextSwallowAt: now + 7500,
      swallowStart: -1,
      synthStartAt: 0,
      synthSpeakingUntil: 0,
      synthSchedule: [],
    };

    this.audio = { ctx: null, analyser: null, freqBuf: null, floor: 0.02, connectedEl: new WeakMap() };

    this.canvas = document.createElement("canvas");
    const w = options.width || 896;
    const h = options.height || 672;
    this.canvas.width = w;
    this.canvas.height = h;
    this.canvas.className = "vip-avatar-canvas";
    this.canvas.setAttribute("role", "img");
    this.canvas.setAttribute("aria-label", `${this.identity.name}, ${this.identity.age}-year-old patient video call`);
    this.canvas.style.cssText = "width:100%;height:100%;display:block;object-fit:cover;background:#1b2436;";

    this.badge = document.createElement("div");
    this.badge.style.cssText = "position:absolute;top:10px;left:10px;display:flex;align-items:center;gap:6px;padding:3px 9px;border-radius:999px;background:rgba(11,16,32,0.62);backdrop-filter:blur(6px);color:#e8ecf8;font:600 11px/1.3 system-ui,sans-serif;pointer-events:none;border:1px solid rgba(255,255,255,0.12);";
    this.badgeDot = document.createElement("span");
    this.badgeDot.style.cssText = "width:7px;height:7px;border-radius:50%;background:#2ee6b6;box-shadow:0 0 6px #2ee6b6;";
    this.badgeText = document.createElement("span");
    this.badgeText.textContent = "GP Consultation · Live";
    this.badge.append(this.badgeDot, this.badgeText);

    if (getComputedStyle(this.mount).position === "static") {
      this.mount.style.position = "relative";
    }
    this.mount.replaceChildren(this.canvas, this.badge);

    this.gl = null;
    this.textures = new Map();
    try {
      this._initGL();
    } catch (err) {
      console.error("PatientAvatar WebGL init error:", err);
      this.gl = null;
      this.ctx2d = this.canvas.getContext("2d");
    }
  }

  _initGL() {
    const gl = this.canvas.getContext("webgl2", { alpha: false, antialias: true, premultipliedAlpha: false });
    if (!gl) {
      this.ctx2d = this.canvas.getContext("2d");
      return;
    }
    this.gl = gl;
    const vs = compileShader(gl, gl.VERTEX_SHADER, VERT_SRC);
    const fs = compileShader(gl, gl.FRAGMENT_SHADER, FRAG_SRC);
    const prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      throw new Error("Avatar program link failed: " + gl.getProgramInfoLog(prog));
    }
    this.prog = prog;
    gl.useProgram(prog);

    const N = 64;
    const verts = new Float32Array((N + 1) * (N + 1) * 2);
    let vi = 0;
    for (let y = 0; y <= N; y++) {
      for (let x = 0; x <= N; x++) {
        verts[vi++] = x / N;
        verts[vi++] = y / N;
      }
    }
    const idx = new Uint16Array(N * N * 6);
    let ii = 0;
    for (let y = 0; y < N; y++) {
      for (let x = 0; x < N; x++) {
        const i0 = y * (N + 1) + x;
        const i1 = i0 + 1;
        const i2 = i0 + (N + 1);
        const i3 = i2 + 1;
        idx[ii++] = i0; idx[ii++] = i2; idx[ii++] = i1;
        idx[ii++] = i1; idx[ii++] = i2; idx[ii++] = i3;
      }
    }
    this.indexCount = idx.length;

    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    this.vao = vao;

    const vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, verts, gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "aGrid");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);

    const ebo = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ebo);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, idx, gl.STATIC_DRAW);

    this.u = {};
    const count = gl.getProgramParameter(prog, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < count; i++) {
      const info = gl.getActiveUniform(prog, i);
      this.u[info.name] = gl.getUniformLocation(prog, info.name);
    }
    gl.uniform1i(this.u.uTexA, 0);
    gl.uniform1i(this.u.uTexB, 1);
    gl.uniform1i(this.u.uTalkTex, 2);
    gl.uniform1i(this.u.uMouthTex, 3);
  }

  _uploadTex(key, img) {
    if (!this.gl || this.textures.has(key)) return;
    const gl = this.gl;
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    gl.generateMipmap(gl.TEXTURE_2D);
    this.textures.set(key, tex);
  }

  async ready() {
    try {
      this.manifest = await loadManifest(this.manifestUrl);
      if (this.manifest.mouth_interior_url) {
        const mImg = await loadImage(this.manifest.mouth_interior_url);
        this._uploadTex("__mouth__", mImg);
      }
      await this._ensurePortraitsLoaded();
    } catch (err) {
      console.warn("PatientAvatar: falling back to 2D canvas mode:", err);
      this.gl = null;
      this.ctx2d = this.canvas.getContext("2d");
    }
    this._applyTargetInstant();
    if (!this._raf) this._loop();
    return this;
  }

  async _ensurePortraitsLoaded() {
    if (!this.manifest) return;
    const keys = new Set([this.morph.primary, this.morph.secondary]);
    await Promise.all([...keys].map(async (k) => {
      const entry = this.manifest.portraits[k];
      if (!entry) return;
      const img = await loadImage(entry.url);
      this._uploadTex(k, img);
      entry._img = img;
      if (entry.talk_url) {
        const tImg = await loadImage(entry.talk_url);
        this._uploadTex(`${k}__talk`, tImg);
      }
    }));
  }

  _applyTargetInstant() {
    const f = this.state?.facs || {};
    const nv = this.state?.nonverbal || {};
    const hp = nv.head_pose || {};
    this.cur.au1 = f.au1_inner_brow_raise || 0;
    this.cur.au2 = f.au2_outer_brow_raise || 0;
    this.cur.au4 = f.au4_brow_lowerer || 0;
    this.cur.au5 = f.au5_upper_lid_raiser || 0;
    this.cur.au6 = f.au6_cheek_raiser || 0;
    this.cur.au7 = f.au7_lid_tightener || 0;
    this.cur.au12 = f.au12_lip_corner_puller || 0;
    this.cur.smirk = f.au12_asymmetric_smirk || 0;
    this.cur.au14 = f.au14_dimpler || 0;
    this.cur.au15 = f.au15_lip_corner_depressor || 0;
    this.cur.au17 = f.au17_chin_raiser || 0;
    this.cur.au23 = f.au23_lip_tightener || 0;
    this.cur.yaw = hp.yaw || 0;
    this.cur.pitch = hp.pitch || 0;
    this.cur.roll = hp.roll || 0;
    this.cur.lean = hp.lean || 0;
    this.cur.shoulderTension = nv.shoulder_tension ?? 0.3;
    this.cur.flush = nv.skin_flush || 0;
    this.cur.pallor = nv.skin_pallor || 0;
  }

  async setIdentity(identity = {}) {
    const nextAge = clamp(identity.age ?? this.identity.age, 18, 92);
    const nextGender = normalizeGender(identity.gender ?? identity.sex ?? this.identity.gender);
    const nextName = identity.name ?? this.identity.name;
    const changed = nextAge !== this.identity.age || nextGender !== this.identity.gender || nextName !== this.identity.name;
    this.identity = {
      ...this.identity,
      ...identity,
      name: nextName,
      age: nextAge,
      gender: nextGender,
    };
    if (!changed && this.textures.has(this.morph.primary) && this.textures.has(this.morph.secondary)) {
      return this;
    }
    this.morph = computeDemographicMorph(this.identity.age, this.identity.gender);
    this.canvas.setAttribute("aria-label", `${this.identity.name}, ${this.identity.age}-year-old patient video call`);
    await this._ensurePortraitsLoaded();
    this._emit();
    return this;
  }

  setPersona(persona, resetTrust = true) {
    const next = typeof persona === "string"
      ? (PERSONA_PRESETS[persona] || PERSONA_PRESETS.downplayer)
      : { ...this.persona, ...(persona || {}) };
    this.persona = next;
    const trust = resetTrust ? next.trust_start : this.state?.trust;
    this.state = computeClientAvatarState(this.persona, { trust });
    this._emit();
    return this;
  }

  applyServerSpec(specOrState) {
    if (!specOrState) return this;
    if (specOrState.identity && specOrState.state) {
      this.identity = { ...this.identity, ...specOrState.identity };
      this.morph = specOrState.morph || computeDemographicMorph(this.identity.age, this.identity.gender);
      if (specOrState.persona) this.persona = { ...this.persona, ...specOrState.persona };
      this.state = specOrState.state;
      this._ensurePortraitsLoaded();
    } else if (specOrState.facs && specOrState.nonverbal) {
      this.state = specOrState;
    }
    this._triggerTurnImpulses(this.state);
    this._emit();
    return this;
  }

  update(turnOrState = {}, options = {}) {
    if (turnOrState.facs && turnOrState.nonverbal) {
      return this.applyServerSpec(turnOrState);
    }
    const trustPart = {
      trust: turnOrState.trust ?? this.state?.trust,
      trust_vector: turnOrState.trust_vector || turnOrState.trustVector || this.state?.trust_vector,
    };
    this.state = computeClientAvatarState(this.persona, trustPart, turnOrState);
    if (options.impulses !== false) {
      this._triggerTurnImpulses(this.state);
    }
    this._emit();
    return this;
  }

  updateConversation(payload) { return this.update(payload); }

  async applyEngineTurn({ identity, vector, state, turn } = {}) {
    if (identity) await this.setIdentity(identity);
    if (vector) this.persona = { ...this.persona, ...vector };
    return this.update({ ...(state || {}), ...(turn || {}) });
  }

  /** Trigger an explicit upper-body/arm gesture ("shrug" | "chest_touch" | "sigh"). */
  triggerGesture(kind = "shrug", intensity = 0.75) {
    const now = performance.now();
    if (kind === "shrug") {
      this.clock.shrugStart = now;
      this.clock.shrugIntensity = clamp(intensity, 0.2, 1.0);
    } else if (kind === "chest_touch") {
      this.clock.chestGuardUntil = now + 3200;
      this.clock.chestGuardPeak = clamp(intensity, 0.3, 1.0);
    } else if (kind === "sigh") {
      this.clock.sighStart = now;
    }
    return this;
  }

  setPhase(phase) {
    if (!this.state?.nonverbal) return this;
    this.state.nonverbal.phase = phase;
    if (phase === "interrupted") {
      this.clock.blinkStart = performance.now();
      this.clock.synthSpeakingUntil = 0;
    } else if (phase === "thinking") {
      this.clock.saccadeTarget = [0.28, -0.15];
      this.clock.nextSaccadeAt = performance.now() + 750;
    }
    this._updateBadge(phase);
    this._emit();
    return this;
  }

  _updateBadge(phase) {
    if (!this.badgeDot || !this.badgeText) return;
    if (phase === "speaking") {
      this.badgeDot.style.background = "#2ee6b6";
      this.badgeText.textContent = `${this.identity.name.split(" ")[0]} · Speaking`;
    } else if (phase === "listening") {
      this.badgeDot.style.background = "#5aa2ff";
      this.badgeText.textContent = `${this.identity.name.split(" ")[0]} · Listening`;
    } else if (phase === "thinking") {
      this.badgeDot.style.background = "#ffcf5a";
      this.badgeText.textContent = `${this.identity.name.split(" ")[0]} · Thinking…`;
    } else {
      this.badgeDot.style.background = "#2ee6b6";
      this.badgeText.textContent = "GP Consultation · Live";
    }
  }

  _triggerTurnImpulses(st) {
    const now = performance.now();
    if (st?.micro_expression) {
      this.clock.microKind = st.micro_expression.kind;
      this.clock.microPeak = st.micro_expression.intensity || 0.7;
      this.clock.microUntil = now + (st.micro_expression.duration_ms || 280);
    }
    if (st?.nonverbal?.opener === "sigh") {
      this.clock.sighStart = now;
    }
    if (st?.gesture?.kind === "shrug") {
      this.clock.shrugStart = now;
      this.clock.shrugIntensity = st.gesture.intensity || 0.65;
    } else if (st?.gesture?.kind === "chest_touch") {
      this.clock.chestGuardUntil = now + (st.gesture.duration_ms || 3200);
      this.clock.chestGuardPeak = st.gesture.intensity || 0.7;
    }
    this._updateBadge(st?.nonverbal?.phase || "idle");
  }

  // ---------------- Smooth Audio Formant & Coarticulated Speech Lip-Sync ----------------
  _ensureAudioAnalyser() {
    if (!this.audio.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      const ctx = new AC();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      analyser.smoothingTimeConstant = 0.74; // Smooth acoustic envelope, prevents 60fps FFT chatter
      this.audio.ctx = ctx;
      this.audio.analyser = analyser;
      this.audio.freqBuf = new Uint8Array(analyser.frequencyBinCount);
    }
    if (this.audio.ctx.state === "suspended") {
      this.audio.ctx.resume().catch(() => {});
    }
    return this.audio.analyser;
  }

  connectAudioStream(mediaStream) {
    if (!mediaStream) return this;
    const analyser = this._ensureAudioAnalyser();
    if (!analyser) return this;
    try { if (this.audio.streamSrc) this.audio.streamSrc.disconnect(); } catch {}
    const src = this.audio.ctx.createMediaStreamSource(mediaStream);
    src.connect(analyser);
    this.audio.streamSrc = src;
    return this;
  }

  connectAudioElement(audioEl) {
    if (!audioEl) return this;
    const analyser = this._ensureAudioAnalyser();
    if (!analyser) return this;
    let src = this.audio.connectedEl.get(audioEl);
    if (!src) {
      src = this.audio.ctx.createMediaElementSource(audioEl);
      src.connect(analyser);
      analyser.connect(this.audio.ctx.destination);
      this.audio.connectedEl.set(audioEl, src);
    }
    return this;
  }

  notifySpeechSynthesis(utterance, text = "") {
    const rawText = String(text || utterance?.text || "Well, honestly it is probably nothing.").trim();
    const words = Math.max(1, rawText.split(/\s+/).length);
    const rate = utterance?.rate || 1.0;
    const estMs = Math.min(22000, Math.max(700, (words * 340 + 260) / Math.max(0.65, rate)));
    const schedule = buildSyllableSchedule(rawText, estMs);

    const start = () => {
      const t0 = performance.now();
      this.clock.synthStartAt = t0;
      this.clock.synthSpeakingUntil = t0 + estMs;
      this.clock.synthSchedule = schedule;
      this.setPhase("speaking");
    };
    const end = () => {
      this.clock.synthSpeakingUntil = 0;
      if (this.state?.nonverbal?.phase === "speaking") this.setPhase("idle");
    };

    if (utterance && typeof utterance.addEventListener === "function") {
      utterance.addEventListener("start", start);
      utterance.addEventListener("end", end);
      utterance.addEventListener("error", end);
    } else {
      start();
    }
    return this;
  }

  /** Pin a manual mouth/viseme state (or pass null to resume automatic audio/speech visemes). */
  setMouthOverride(viseme = null) {
    this.mouthOverride = viseme;
    if (viseme && Number.isFinite(+viseme.open)) {
      this.cur.mouthOpen = clamp(+viseme.open, 0, 0.85);
      this.cur.mouthOpenVel = 0;
      this.cur.mouthSpread = clamp(+(viseme.spread ?? 0.1), 0, 1);
      this.cur.mouthPucker = clamp(+(viseme.pucker ?? 0.05), 0, 1);
    }
    return this;
  }

  simulateSpeech(durationMs = 2800, text = "Honestly, it's probably nothing. My wife made me come.") {
    const t0 = performance.now();
    this.clock.synthStartAt = t0;
    this.clock.synthSpeakingUntil = t0 + durationMs;
    this.clock.synthSchedule = buildSyllableSchedule(text, durationMs);
    this.setPhase("speaking");
    setTimeout(() => {
      if (performance.now() >= this.clock.synthSpeakingUntil - 20) this.setPhase("idle");
    }, durationMs + 40);
    return this;
  }

  onChange(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  _emit() {
    for (const fn of this.listeners) {
      try { fn(this.getSnapshot()); } catch {}
    }
  }

  getSnapshot() {
    return {
      identity: { ...this.identity },
      morph: { ...this.morph },
      persona: { ...this.persona },
      state: this.state,
    };
  }

  destroy() {
    this.destroyed = true;
    if (this._raf) cancelAnimationFrame(this._raf);
    if (this.audio.ctx) this.audio.ctx.close().catch(() => {});
  }

  // ---------------- 60 FPS Smooth Human Biomechanics ----------------

  _sampleVisemes(now) {
    if (this.mouthOverride) {
      const o = clamp(this.mouthOverride.open ?? 0, 0, 0.85);
      return {
        open: o,
        spread: clamp(this.mouthOverride.spread ?? 0.1, 0, 0.7),
        pucker: clamp(this.mouthOverride.pucker ?? 0.05, 0, 0.7),
        speaking: o > 0.04,
      };
    }

    let open = 0, spread = 0, pucker = 0, speaking = false;

    // 1. Live WebRTC / TTS audio formant envelope
    if (this.audio.analyser && this.audio.freqBuf) {
      this.audio.analyser.getByteFrequencyData(this.audio.freqBuf);
      const b = this.audio.freqBuf;
      let low = 0, mid = 0, hi = 0;
      for (let i = 2; i <= 8; i++) low += b[i];
      for (let i = 9; i <= 26; i++) mid += b[i];
      for (let i = 27; i <= 60; i++) hi += b[i];
      low /= (7 * 255);
      mid /= (18 * 255);
      hi /= (34 * 255);

      const rawEnergy = low * 0.62 + mid * 0.38;
      this.audio.floor = Math.min(0.06, this.audio.floor * 0.995 + (rawEnergy < this.audio.floor * 1.8 ? rawEnergy * 0.005 : 0));
      const cleanE = Math.max(0, rawEnergy - Math.max(0.035, this.audio.floor * 1.6));

      if (cleanE > 0.008) {
        speaking = true;
        // Natural conversational aperture (softly compressed so loud syllables never over-stretch!)
        open = clamp(Math.pow(cleanE * 2.1, 0.85) * 0.64, 0, 0.62);
        spread = clamp((mid - low * 0.62) * 1.4, 0, 0.48);
        pucker = clamp((low - mid * 1.15) * 1.25, 0, 0.45);
        if (hi > 0.18 && low < 0.20) {
          open = Math.min(open, 0.18);
          spread = Math.max(spread, 0.24);
        }
      }
    }

    // 2. Smooth pre-parsed syllable coarticulation schedule (browser SpeechSynthesis / simulateSpeech)
    if (!speaking && now < this.clock.synthSpeakingUntil && this.clock.synthSchedule.length) {
      speaking = true;
      const elapsed = Math.max(0, now - this.clock.synthStartAt);
      const sched = this.clock.synthSchedule;
      let curSyl = sched[sched.length - 1];
      let idx = sched.length - 1;
      for (let i = 0; i < sched.length; i++) {
        if (elapsed <= sched[i].t1) {
          curSyl = sched[i];
          idx = i;
          break;
        }
      }
      const prevSyl = sched[Math.max(0, idx - 1)];
      const nextSyl = sched[Math.min(sched.length - 1, idx + 1)];
      const span = Math.max(1, curSyl.t1 - curSyl.t0);
      const u = clamp((elapsed - curSyl.t0) / span, 0, 1);

      if (curSyl.pause) {
        open = 0.015;
        spread = lerp(prevSyl.spread, nextSyl.spread, u) * 0.4;
        pucker = lerp(prevSyl.pucker, nextSyl.pucker, u) * 0.4;
      } else {
        // Raised-cosine syllable bell: smooth closure on bilabial [m/b/p] onset, gentle coarticulation between vowels
        const minDip = curSyl.bilabial ? 0.0 : 0.34 * Math.min(prevSyl.open, curSyl.open);
        const bell = Math.sin(u * Math.PI);
        open = lerp(minDip, curSyl.open, bell);
        // Smooth cosine vowel-shape coarticulation across adjacent syllables
        const shapeMix = 0.5 - 0.5 * Math.cos(u * Math.PI);
        spread = lerp(prevSyl.spread, curSyl.spread, shapeMix);
        pucker = lerp(prevSyl.pucker, curSyl.pucker, shapeMix);
      }
    }

    if (this.cur.sighBoost > 0.12) {
      open = Math.max(open, 0.20 * this.cur.sighBoost);
      pucker = Math.max(pucker, 0.18 * this.cur.sighBoost);
    }

    return { open, spread, pucker, speaking };
  }

  _stepPhysics(now) {
    const dt = Math.min(0.05, Math.max(0.001, (now - this.clock.lastT) * 0.001));
    this.clock.lastT = now;

    const st = this.state || {};
    const f = st.facs || {};
    const nv = st.nonverbal || {};
    const hp = nv.head_pose || {};

    this.clock.lifePhase += dt;
    const lp = this.clock.lifePhase;

    // 1. Calm physiological breathing & audible sigh
    const bpm = nv.breath_rate_per_min || 14;
    this.clock.breathPhase += dt * (bpm / 60) * Math.PI * 2;
    let sigh = 0;
    if (this.clock.sighStart > 0) {
      const el = (now - this.clock.sighStart) * 0.001;
      if (el < 0.55) sigh = Math.sin((el / 0.55) * Math.PI * 0.5);
      else if (el < 1.65) sigh = Math.cos(((el - 0.55) / 1.1) * Math.PI * 0.5) - 0.28;
      else this.clock.sighStart = -1;
    }
    this.cur.sighBoost = Math.max(0, sigh);
    this.breathVal = Math.sin(this.clock.breathPhase) * (nv.breath_depth ?? 0.35) + sigh * 0.80;

    // 2. Smooth shoulder shrug & somatic chest-guarding gestures
    let targetShrugL = 0, targetShrugR = 0;
    if (this.clock.shrugStart > 0) {
      const se = (now - this.clock.shrugStart) * 0.001;
      if (se < 1.20) {
        const env = Math.sin((se / 1.20) * Math.PI) * this.clock.shrugIntensity;
        targetShrugL = env * 0.90;
        targetShrugR = env * 0.58;
      } else {
        this.clock.shrugStart = -1;
      }
    }
    const targetGuard = now < this.clock.chestGuardUntil ? this.clock.chestGuardPeak : 0;
    const bodyRate = 1 - Math.exp(-dt * 5.0);
    this.cur.shrugL = lerp(this.cur.shrugL, targetShrugL, bodyRate);
    this.cur.shrugR = lerp(this.cur.shrugR, targetShrugR, bodyRate);
    this.cur.chestGuard = lerp(this.cur.chestGuard, targetGuard, 1 - Math.exp(-dt * 3.0));

    // 3. Ekman micro-expression flash
    let microAu1 = 0, microAu4 = 0, microAu5 = 0;
    if (now < this.clock.microUntil) {
      const rem = (this.clock.microUntil - now) / 280;
      const env = Math.sin(clamp(rem) * Math.PI) * this.clock.microPeak;
      if (this.clock.microKind === "suppressed_worry") {
        microAu1 = 0.65 * env;
        microAu4 = 0.52 * env;
        microAu5 = 0.35 * env;
      } else {
        microAu4 = 0.58 * env;
      }
    }

    // 4. Subtle swallow micro-habit when idle
    if (this.clock.swallowStart < 0 && now >= this.clock.nextSwallowAt && this.cur.mouthOpen < 0.03) {
      this.clock.swallowStart = now;
      this.clock.nextSwallowAt = now + 8000 + Math.random() * 6000;
    }
    let swallowLip = 0;
    if (this.clock.swallowStart > 0) {
      const sw = (now - this.clock.swallowStart) * 0.001;
      if (sw < 0.44) swallowLip = 0.24 * Math.sin((sw / 0.44) * Math.PI);
      else this.clock.swallowStart = -1;
    }

    // 5. Listening backchannel nods
    let nodPitch = 0;
    if (nv.phase === "listening" && now >= this.clock.nextNodAt) {
      this.clock.nodStart = now;
      this.clock.nextNodAt = now + 2400 + Math.random() * 2200;
    }
    if (this.clock.nodStart > 0) {
      const ne = (now - this.clock.nodStart) * 0.001;
      if (ne < 0.72) nodPitch = -3.0 * Math.sin((ne / 0.36) * Math.PI) * Math.exp(-ne * 1.4) * (0.45 + 0.55 * (st.trust ?? 0.5));
      else this.clock.nodStart = -1;
    }

    // 6. Social-triangle eye tracking + delayed head follow-through
    if (now >= this.clock.nextSaccadeAt) {
      const ecProb = nv.eye_contact ?? 0.65;
      const lookDirect = Math.random() < ecProb;
      const bias = nv.gaze_bias || [0, 0];
      if (lookDirect) {
        const tri = [[-0.07, -0.04], [0.07, -0.04], [0.0, 0.07]];
        this.clock.socialTriIdx = (this.clock.socialTriIdx + 1) % 3;
        const base = tri[this.clock.socialTriIdx];
        this.clock.saccadeTarget = [base[0] + (Math.random() - 0.5) * 0.04, base[1] + (Math.random() - 0.5) * 0.03];
      } else {
        this.clock.saccadeTarget = [
          clamp(bias[0] + (Math.random() - 0.5) * 0.26, -0.68, 0.68),
          clamp(bias[1] + (Math.random() - 0.5) * 0.20, -0.50, 0.50),
        ];
      }
      const rate = nv.saccade_rate || 1.0;
      this.clock.nextSaccadeAt = now + (1000 + Math.random() * 1800) / rate;
    }
    const gazeRate = 1 - Math.exp(-dt * 16.0);
    this.cur.gazeX = lerp(this.cur.gazeX, this.clock.saccadeTarget[0], gazeRate);
    this.cur.gazeY = lerp(this.cur.gazeY, this.clock.saccadeTarget[1], gazeRate);

    const headFollowRate = 1 - Math.exp(-dt * 2.6);
    this.cur.headFollowX = lerp(this.cur.headFollowX, this.cur.gazeX * 3.0, headFollowRate);
    this.cur.headFollowY = lerp(this.cur.headFollowY, -this.cur.gazeY * 2.2, headFollowRate);

    // 7. Critically-damped jaw/lip spring-damper + slow phrase-level conversational presence
    const vis = this._sampleVisemes(now);
    if (this.mouthOverride) {
      this.cur.mouthOpen = vis.open;
      this.cur.mouthSpread = vis.spread;
      this.cur.mouthPucker = vis.pucker;
    } else {
      [this.cur.mouthOpen, this.cur.mouthOpenVel] = springStep(
        this.cur.mouthOpen, this.cur.mouthOpenVel, vis.open, 19.5, dt
      );
      [this.cur.mouthSpread, this.cur.mouthSpreadVel] = springStep(
        this.cur.mouthSpread, this.cur.mouthSpreadVel, vis.spread, 10.5, dt
      );
      [this.cur.mouthPucker, this.cur.mouthPuckerVel] = springStep(
        this.cur.mouthPucker, this.cur.mouthPuckerVel, vis.pucker, 10.5, dt
      );
      this.cur.mouthOpen = clamp(this.cur.mouthOpen, 0, 0.78);
      this.cur.mouthSpread = clamp(this.cur.mouthSpread, 0, 0.65);
      this.cur.mouthPucker = clamp(this.cur.mouthPucker, 0, 0.65);
    }

    // Slow phrase-level speaking envelope (tau ~ 0.45s: head NEVER jitters per syllable!)
    const isSpeaking = vis.speaking || nv.phase === "speaking";
    this.cur.speakingEnv = lerp(this.cur.speakingEnv, isSpeaking ? 1.0 : 0.0, 1 - Math.exp(-dt * 2.2));
    const spkEnv = this.cur.speakingEnv;

    const prosodyBrow = 0.10 * spkEnv * (0.5 + 0.5 * Math.sin(lp * 2.1));
    const prosodyPitch = Math.sin(lp * 2.3) * 0.85 * spkEnv;
    const prosodyRoll = Math.cos(lp * 1.6) * 0.75 * spkEnv;

    const organicBrowDrift = 0.04 * Math.sin(lp * 0.75) + 0.025 * Math.cos(lp * 1.6);
    const swayYaw = Math.sin(lp * 0.46) * 1.05 + Math.sin(lp * 1.1) * 0.35;
    const swayPitch = Math.cos(lp * 0.39) * 0.75 + nodPitch + prosodyPitch;
    const swayRoll = Math.sin(lp * 0.33 + 1.1) * 1.10 + prosodyRoll + (this.cur.shrugL - this.cur.shrugR) * 4.2;

    this.chairShift = [
      Math.sin(lp * 0.25) * 0.0022 + Math.cos(lp * 0.55) * 0.0009,
      Math.cos(lp * 0.30) * 0.0012,
    ];
    this.camDrift = [Math.sin(lp * 0.38) * 0.0008, Math.cos(lp * 0.49) * 0.0006];

    const muscleRate = 1 - Math.exp(-dt * 6.5);
    const poseRate = 1 - Math.exp(-dt * 3.0);

    this.cur.au1 = lerp(this.cur.au1, clamp((f.au1_inner_brow_raise || 0) + microAu1 + organicBrowDrift), muscleRate);
    this.cur.au2 = lerp(this.cur.au2, clamp((f.au2_outer_brow_raise || 0) + prosodyBrow + 0.20 * this.cur.shrugL), muscleRate);
    this.cur.au4 = lerp(this.cur.au4, clamp((f.au4_brow_lowerer || 0) + microAu4 - organicBrowDrift * 0.4), muscleRate);
    this.cur.au5 = lerp(this.cur.au5, clamp((f.au5_upper_lid_raiser || 0) + microAu5), muscleRate);
    this.cur.au6 = lerp(this.cur.au6, f.au6_cheek_raiser || 0, muscleRate);
    this.cur.au7 = lerp(this.cur.au7, f.au7_lid_tightener || 0, muscleRate);
    this.cur.au12 = lerp(this.cur.au12, f.au12_lip_corner_puller || 0, muscleRate);
    const smirkTarget = now < this.clock.microUntil ? 0 : (f.au12_asymmetric_smirk || 0);
    this.cur.smirk = lerp(this.cur.smirk, smirkTarget, muscleRate);
    this.cur.au14 = lerp(this.cur.au14, f.au14_dimpler || 0, muscleRate);
    this.cur.au15 = lerp(this.cur.au15, f.au15_lip_corner_depressor || 0, muscleRate);
    this.cur.au17 = lerp(this.cur.au17, clamp((f.au17_chin_raiser || 0) + swallowLip), muscleRate);
    this.cur.au23 = lerp(this.cur.au23, clamp((f.au23_lip_tightener || 0) + swallowLip), muscleRate);

    const guardedCounterGaze = (st.trust ?? 0.5) < 0.38 ? 0.18 * (1 - (st.trust ?? 0.5) * 2) : 0;
    const chestLookDown = this.cur.chestGuard > 0.25 ? -2.8 * this.cur.chestGuard : 0;

    this.cur.yaw = lerp(this.cur.yaw, (hp.yaw || 0) + swayYaw + this.cur.headFollowX - guardedCounterGaze * 6.5, poseRate);
    this.cur.pitch = lerp(this.cur.pitch, (hp.pitch || 0) + swayPitch + this.cur.headFollowY + chestLookDown, poseRate);
    this.cur.roll = lerp(this.cur.roll, (hp.roll || 0) + swayRoll + this.cur.headFollowX * 0.22, poseRate);
    this.cur.lean = lerp(this.cur.lean, (hp.lean || 0) + 0.14 * this.cur.chestGuard, poseRate);
    this.cur.shoulderTension = lerp(this.cur.shoulderTension, nv.shoulder_tension ?? 0.3, poseRate);
    this.cur.flush = lerp(this.cur.flush, nv.skin_flush || 0, poseRate * 0.5);
    this.cur.pallor = lerp(this.cur.pallor, nv.skin_pallor || 0, poseRate * 0.5);

    // 8. Natural blinking
    if (this.clock.blinkStart < 0 && now >= this.clock.nextBlinkAt) {
      this.clock.blinkStart = now;
      const bRate = nv.blink_rate_per_min || 16;
      const meanGap = 60000 / Math.max(6, bRate);
      if (this.clock.doubleBlinkPending) {
        this.clock.doubleBlinkPending = false;
        this.clock.nextBlinkAt = now + meanGap * (0.55 + Math.random() * 0.85);
      } else if (Math.random() < 0.15 + 0.16 * (this.persona.anxiety || 0.3)) {
        this.clock.doubleBlinkPending = true;
        this.clock.nextBlinkAt = now + 280;
      } else {
        this.clock.nextBlinkAt = now + meanGap * (0.55 + Math.random() * 0.90);
      }
    }
    if (this.clock.blinkStart > 0) {
      const be = now - this.clock.blinkStart;
      if (be < 78) this.cur.blink = be / 78;
      else if (be < 230) this.cur.blink = 1 - (be - 78) / 152;
      else { this.cur.blink = 0; this.clock.blinkStart = -1; }
    } else {
      this.cur.blink = 0;
    }
  }

  _renderGL() {
    const gl = this.gl;
    if (!gl || !this.manifest) return;

    const pA = this.manifest.portraits[this.morph.primary];
    const pB = this.manifest.portraits[this.morph.secondary] || pA;
    const texA = this.textures.get(this.morph.primary);
    const texB = this.textures.get(this.morph.secondary) || texA;
    if (!pA || !texA) return;

    const talkTex = this.textures.get(`${this.morph.primary}__talk`);
    const mouthTex = this.textures.get("__mouth__");

    const blend = texB === texA ? 0 : (this.morph.blend || 0);
    const lmA = pA.landmarks;
    const lmB = pB.landmarks;
    const lm = blendLandmarks(lmA, lmB, blend);
    const tm = pA.talk_meta || { upper_lift: 0.0086, lower_drop: 0.0235, chin_drop: 0.021 };

    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.clearColor(27 / 255, 36 / 255, 54 / 255, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);

    gl.useProgram(this.prog);
    gl.bindVertexArray(this.vao);

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, texA);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, texB);
    gl.activeTexture(gl.TEXTURE2);
    gl.bindTexture(gl.TEXTURE_2D, talkTex || texA);
    gl.activeTexture(gl.TEXTURE3);
    gl.bindTexture(gl.TEXTURE_2D, mouthTex || texA);

    const u = this.u;
    const c = this.cur;

    gl.uniform1f(u.uMorphBlend, blend);
    gl.uniform1f(u.uHasTalkTex, talkTex && blend <= 0.01 ? 1.0 : 0.0);
    gl.uniform1f(u.uHasMouthTex, mouthTex ? 1.0 : 0.0);
    gl.uniform3f(u.uTalkMeta, tm.upper_lift, tm.lower_drop, tm.chin_drop);

    gl.uniform2fv(u.uLeftEye, lm.left_eye.center);
    gl.uniform4f(u.uLeftEyeBounds, lm.left_eye.inner[0], lm.left_eye.outer[0], lm.left_eye.upper_lid, lm.left_eye.lower_lid);
    gl.uniform2fv(u.uRightEye, lm.right_eye.center);
    gl.uniform4f(u.uRightEyeBounds, lm.right_eye.inner[0], lm.right_eye.outer[0], lm.right_eye.upper_lid, lm.right_eye.lower_lid);
    gl.uniform1f(u.uIrisR, lm.left_eye.iris_r);

    gl.uniform2fv(u.uBrowInnerL, lm.brows.left_inner);
    gl.uniform2fv(u.uBrowArchL, lm.brows.left_arch);
    gl.uniform2fv(u.uBrowOuterL, lm.brows.left_outer);
    gl.uniform2fv(u.uBrowInnerR, lm.brows.right_inner);
    gl.uniform2fv(u.uBrowArchR, lm.brows.right_arch);
    gl.uniform2fv(u.uBrowOuterR, lm.brows.right_outer);

    gl.uniform2fv(u.uNoseTip, lm.nose.tip);
    gl.uniform2fv(u.uMouthCenter, lm.mouth.center);
    gl.uniform1f(u.uMouthHalfW, lm.mouth.half_w);
    gl.uniform1f(u.uUpperLipH, lm.mouth.upper_lip_h);
    gl.uniform1f(u.uLowerLipH, lm.mouth.lower_lip_h);
    gl.uniform1f(u.uChinY, lm.head.chin_y);
    gl.uniform1f(u.uNeckY, lm.head.neck_y);
    gl.uniform1f(u.uHeadHalfW, lm.head.head_half_w || 0.16);

    gl.uniform2f(u.uMouthDeltaA, lmA.mouth.center[0] - lm.mouth.center[0], lmA.mouth.center[1] - lm.mouth.center[1]);
    gl.uniform2f(u.uMouthDeltaB, lmB.mouth.center[0] - lm.mouth.center[0], lmB.mouth.center[1] - lm.mouth.center[1]);
    gl.uniform2f(u.uNoseDeltaA, lmA.nose.tip[0] - lm.nose.tip[0], lmA.nose.tip[1] - lm.nose.tip[1]);
    gl.uniform2f(u.uNoseDeltaB, lmB.nose.tip[0] - lm.nose.tip[0], lmB.nose.tip[1] - lm.nose.tip[1]);
    gl.uniform1f(u.uChinDeltaA, lmA.head.chin_y - lm.head.chin_y);
    gl.uniform1f(u.uChinDeltaB, lmB.head.chin_y - lm.head.chin_y);
    gl.uniform2f(u.uEyeLDeltaA, lmA.left_eye.center[0] - lm.left_eye.center[0], lmA.left_eye.center[1] - lm.left_eye.center[1]);
    gl.uniform2f(u.uEyeLDeltaB, lmB.left_eye.center[0] - lm.left_eye.center[0], lmB.left_eye.center[1] - lm.left_eye.center[1]);
    gl.uniform2f(u.uEyeRDeltaA, lmA.right_eye.center[0] - lm.right_eye.center[0], lmA.right_eye.center[1] - lm.right_eye.center[1]);
    gl.uniform2f(u.uEyeRDeltaB, lmB.right_eye.center[0] - lm.right_eye.center[0], lmB.right_eye.center[1] - lm.right_eye.center[1]);

    gl.uniform4f(u.uHeadPose, c.yaw, c.pitch, c.roll, c.lean);
    gl.uniform2fv(u.uChairShift, this.chairShift || [0, 0]);
    gl.uniform2fv(u.uCamDrift, this.camDrift || [0, 0]);
    gl.uniform1f(u.uBreath, this.breathVal || 0);
    gl.uniform1f(u.uShoulderTension, c.shoulderTension);
    gl.uniform2f(u.uShrugLR, c.shrugL, c.shrugR);
    gl.uniform1f(u.uChestGuard, c.chestGuard);

    gl.uniform1f(u.uAu1, c.au1);
    gl.uniform1f(u.uAu2, c.au2);
    gl.uniform1f(u.uAu4, c.au4);
    gl.uniform1f(u.uAu5, c.au5);
    gl.uniform1f(u.uAu6, c.au6);
    gl.uniform1f(u.uAu7, c.au7);
    gl.uniform1f(u.uAu12, c.au12);
    gl.uniform1f(u.uSmirk, c.smirk);
    gl.uniform1f(u.uAu14, c.au14);
    gl.uniform1f(u.uAu15, c.au15);
    gl.uniform1f(u.uAu17, c.au17);
    gl.uniform1f(u.uAu23, c.au23);

    gl.uniform1f(u.uMouthOpen, c.mouthOpen);
    gl.uniform1f(u.uMouthSpread, c.mouthSpread);
    gl.uniform1f(u.uMouthPucker, c.mouthPucker);
    gl.uniform2f(u.uGaze, c.gazeX, c.gazeY);
    gl.uniform1f(u.uBlink, c.blink);
    gl.uniform1f(u.uFlush, c.flush);
    gl.uniform1f(u.uPallor, c.pallor);
    gl.uniform4f(u.uAging, this.morph.skin_creases || 0, this.morph.hair_silver || 0, this.morph.under_eye || 0, this.morph.youth_smooth || 0);

    gl.drawElements(gl.TRIANGLES, this.indexCount, gl.UNSIGNED_SHORT, 0);
  }

  _render2DFallback() {
    const ctx = this.ctx2d;
    if (!ctx) return;
    const w = this.canvas.width, h = this.canvas.height;
    ctx.fillStyle = "#1b2436";
    ctx.fillRect(0, 0, w, h);
    const pA = this.manifest?.portraits?.[this.morph.primary];
    if (pA?._img) ctx.drawImage(pA._img, 0, 0, w, h);
  }

  _loop = () => {
    if (this.destroyed) return;
    const now = performance.now();
    this._stepPhysics(now);
    if (this.gl && this.manifest) this._renderGL();
    else this._render2DFallback();
    this._raf = requestAnimationFrame(this._loop);
  };
}

export async function createPatientAvatar(mount, options = {}) {
  const avatar = new PatientAvatar(mount, options);
  return avatar.ready();
}

export class PatientAvatarElement extends HTMLElement {
  static get observedAttributes() {
    return ["age", "gender", "name", "persona", "trust", "emotion", "phase"];
  }

  connectedCallback() {
    this.style.display = this.style.display || "block";
    createPatientAvatar(this, {
      identity: {
        name: this.getAttribute("name") || "Patient",
        age: +(this.getAttribute("age") || 58),
        gender: this.getAttribute("gender") || "male",
      },
      persona: this.getAttribute("persona") || "downplayer",
      trust: this.hasAttribute("trust") ? +this.getAttribute("trust") : undefined,
    }).then((av) => { this.avatar = av; });
  }

  attributeChangedCallback(name, oldVal, newVal) {
    if (oldVal === newVal || !this.avatar) return;
    if (name === "age" || name === "gender" || name === "name") {
      this.avatar.setIdentity({ [name]: name === "age" ? +newVal : newVal });
    } else if (name === "persona") {
      this.avatar.setPersona(newVal);
    } else if (name === "trust") {
      this.avatar.update({ trust: +newVal });
    } else if (name === "emotion") {
      this.avatar.update({ emotion: newVal });
    } else if (name === "phase") {
      this.avatar.setPhase(newVal);
    }
  }

  disconnectedCallback() {
    this.avatar?.destroy();
  }
}

if (typeof window !== "undefined") {
  if (!customElements.get("patient-avatar")) {
    customElements.define("patient-avatar", PatientAvatarElement);
  }
  window.PatientAvatarSDK = {
    PatientAvatar,
    createPatientAvatar,
    PERSONA_PRESETS,
    computeDemographicMorph,
    computeClientAvatarState,
  };
}
