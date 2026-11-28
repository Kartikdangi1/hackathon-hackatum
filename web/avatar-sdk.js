/**
 * VIP Human Patient Avatar Generator & Real-Time Emotion SDK (`web/avatar-sdk.js`)
 *
 * Zero-dependency ES Module + Custom Element (<patient-avatar>) for lifelike clinical virtual patients.
 *
 * Features:
 * - WebGL2 Dual-Mesh Anatomical Portrait Rig (60 FPS) with Canvas2D fallback.
 * - Continuous demographic generation (`age` 18..92, `gender`: "male" | "female" | "nonbinary")
 *   using sub-pixel landmark-aligned dual-portrait GPU morphing + physiological skin/hair aging shaders.
 * - FACS Action Units (AU1, AU2, AU4, AU5, AU6, AU7, AU12, asymmetric smirk, AU14, AU15, AU17, AU23)
 *   driven by Persona Vectors (`trust_start`, `theta_by_tier`, `bluff`, `openness`, `anxiety`,
 *   `humour`, `vocabulary`) and 3D Adaptive Trust Vectors (`rapport`, `emotional_safety`,
 *   `clinical_confidence`).
 * - Ekman micro-expressions (e.g. ~260ms flash of suppressed worry before dry deflection when bluffing).
 * - Living eye gaze, micro-saccades, natural asymmetric blinking, breathing chest/shoulder mechanics,
 *   2.5D head pose parallax, listening backchannel nods, and formant-based WebAudio/TTS/SpeechSynthesis
 *   viseme lip-sync.
 *
 * Quickstart (3 lines):
 *   import { createPatientAvatar } from "/static/avatar-sdk.js";
 *   const avatar = await createPatientAvatar("#mount", { age: 58, gender: "male", persona: "downplayer" });
 *   avatar.connectAudioStream(remoteStream);
 *   avatar.update({ trust: 0.68, sensitive: true, opener: "sigh", phase: "speaking" });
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

export function normalizeGender(raw) {
  const s = String(raw || "male").trim().toLowerCase();
  if (["f", "female", "woman", "girl", "she", "her"].includes(s)) return "female";
  if (["nb", "nonbinary", "non-binary", "neutral", "other", "androgynous", "x"].includes(s)) return "nonbinary";
  return "male";
}

function bracketBlend(age, anchors) {
  if (age <= anchors[0][0]) return [anchors[0][1], anchors[0][1], 0];
  if (age >= anchors[anchors.length - 1][0]) {
    const last = anchors[anchors.length - 1][1];
    return [last, last, 0];
  }
  for (let i = 0; i < anchors.length - 1; i++) {
    const [a0, id0] = anchors[i];
    const [a1, id1] = anchors[i + 1];
    if (age >= a0 && age <= a1) {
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

/**
 * Pure client-side mirror of `vip/avatar.py:compute_avatar_state`, so the SDK works
 * both standalone in the browser (0 server calls needed) and with server-computed states.
 */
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

  const isBluffing = !!turn.bluffing || (p.bluff >= 0.55 && (turn.sensitive || shameTopic) && safety < (+theta[2] || 0.45) + 0.1);
  const jargonConfused = !!turn.jargon && p.vocabulary < 0.55;

  let guardedW = clamp((1 - tVal) * (0.65 + 0.55 * p.bluff - 0.35 * p.openness));
  let anxiousW = clamp(p.anxiety * (0.65 + (turn.sensitive ? 0.35 : 0) - 0.20 * safety));
  let wryW = clamp(p.humour * p.bluff * ((opener === "deflect" || opener === "laugh" || isBluffing) ? 1.25 : 0.35));
  let puzzledW = jargonConfused ? 0.88 : (opener === "echo" ? 0.25 : 0);
  let ashamedW = clamp(((shameTopic || isBluffing) ? 0.75 : 0) * (1 - safety) + (turn.judgemental ? 0.35 : 0));
  let vulnerableW = clamp(deepFear ? 0.88 : (turn.sensitive && tVal >= (+theta[3] || 0.68) ? 0.45 : 0));
  let relievedW = clamp((turn.empathy ? 0.72 : 0) * (0.5 + 0.5 * tVal));
  let attentiveW = clamp(0.30 + 0.55 * tVal * (1 - 0.5 * p.anxiety));

  // Explicit emotion override support for SDK playground / testing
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

  const eyeContact = clamp(0.42 + 0.46 * tVal + 0.14 * p.openness - 0.28 * ashamedW - (isBluffing ? 0.22 : 0) - 0.12 * anxiousW, 0.15, 0.95);
  const gazeBias = (ashamedW > 0.45 || isBluffing)
    ? [-0.34, -0.28]
    : puzzledW > 0.5 ? [0.08, 0.06] : phase === "thinking" ? [0.26, 0.18] : [0, 0];

  const micro = (p.bluff >= 0.5 && (turn.sensitive || deepFear) && wryW >= 0.25)
    ? { kind: "suppressed_worry", duration_ms: 260, intensity: clamp(0.45 + 0.45 * p.bluff) }
    : turn.judgemental ? { kind: "guarded_flinch", duration_ms: 220, intensity: 0.65 } : null;

  return {
    emotion,
    emotion_weights: weights,
    trust: +tVal.toFixed(3),
    trust_vector: {
      rapport: +rapport.toFixed(3),
      emotional_safety: +safety.toFixed(3),
      clinical_confidence: +clinical.toFixed(3),
    },
    unlocks: {
      tier_2: tVal >= (+theta[2] || 0.45),
      tier_3: tVal >= (+theta[3] || 0.68),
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
      saccade_rate: 0.7 + 1.4 * anxiousW,
      blink_rate_per_min: 13 + 16 * anxiousW + (isBluffing ? 5 : 0) + (puzzledW > 0.5 ? 4 : 0),
      breath_rate_per_min: 12.5 + 9.5 * anxiousW + (chestPain ? 3 : 0) - 1.5 * relievedW,
      breath_depth: clamp(0.32 + 0.28 * anxiousW + (opener === "sigh" ? 0.50 : 0)),
      head_pose: {
        yaw: (-4.5 * guardedW - 3.5 * (isBluffing ? 1 : 0)) * (1 - 0.6 * tVal),
        pitch: -5.5 * ashamedW - 3.0 * vulnerableW + 2.5 * wryW + (tVal > 0.65 ? 2.0 : -1.5 * guardedW),
        roll: (puzzledW > 0.5 ? 6.5 : 0) + (opener === "deflect" ? 3.2 : 0) + 2.2 * relievedW,
        lean: clamp((tVal - 0.45) * 0.85 + 0.20 * p.openness - (turn.judgemental ? 0.35 : 0), -0.5, 0.6),
      },
      shoulder_tension: clamp(0.25 + 0.52 * anxiousW + 0.32 * guardedW - 0.35 * relievedW - 0.25 * tVal),
      skin_flush: clamp(0.45 * anxiousW + 0.55 * ashamedW),
      skin_pallor: clamp((chestPain ? 0.42 : 0) + 0.28 * vulnerableW),
      opener,
      phase,
    },
    micro_expression: micro,
  };
}

// ---------------- Landmark Interpolation Helpers ----------------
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

// ---------------- WebGL2 Shaders ----------------
const VERT_SRC = `#version 300 es
precision highp float;

in vec2 aGrid; // canonical [0..1] x [0..1], y=0 top, y=1 bottom

uniform vec2 uLeftEye;
uniform vec2 uRightEye;
uniform vec2 uBrowInnerL;
uniform vec2 uBrowArchL;
uniform vec2 uBrowOuterL;
uniform vec2 uBrowInnerR;
uniform vec2 uBrowArchR;
uniform vec2 uBrowOuterR;
uniform vec2 uNoseTip;
uniform vec2 uMouthCenter;
uniform float uMouthHalfW;
uniform float uChinY;
uniform float uNeckY;

// Correspondence offsets from blended landmarks -> portrait A & portrait B landmarks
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

// Pose & Breathing
uniform vec4 uHeadPose;   // yaw(deg), pitch(deg), roll(deg), lean
uniform float uBreath;    // -1..1
uniform float uShoulderTension;

// FACS & Speech
uniform float uAu1;
uniform float uAu2;
uniform float uAu4;
uniform float uAu6;
uniform float uAu12;
uniform float uSmirk;
uniform float uAu14;
uniform float uAu15;
uniform float uAu17;
uniform float uAu23;
uniform float uJawOpen;
uniform float uMouthSpread;
uniform float uMouthPucker;

out vec2 vCanon;
out vec2 vUvA;
out vec2 vUvB;
out float vHeadMask;

float gauss(vec2 p, vec2 c, vec2 r) {
  vec2 d = (p - c) / r;
  return exp(-0.5 * dot(d, d));
}

vec2 corrOffset(vec2 p, vec2 dEyeL, vec2 dEyeR, vec2 dNose, vec2 dMouth, float dChin) {
  vec2 off = vec2(0.0);
  off += dEyeL * gauss(p, uLeftEye, vec2(0.075, 0.055));
  off += dEyeR * gauss(p, uRightEye, vec2(0.075, 0.055));
  off += dNose * gauss(p, uNoseTip, vec2(0.085, 0.075));
  off += dMouth * gauss(p, uMouthCenter, vec2(0.12, 0.075));
  off.y += dChin * gauss(p, vec2(uMouthCenter.x, uChinY), vec2(0.14, 0.075));
  return off;
}

void main() {
  vec2 p = aGrid;
  vCanon = p;

  // Dual-mesh correspondence UVs so morphing two portraits aligns every facial feature cleanly
  vUvA = p + corrOffset(p, uEyeLDeltaA, uEyeRDeltaA, uNoseDeltaA, uMouthDeltaA, uChinDeltaA);
  vUvB = p + corrOffset(p, uEyeLDeltaB, uEyeRDeltaB, uNoseDeltaB, uMouthDeltaB, uChinDeltaB);

  // Border pin: outer border stays glued to canvas edges so background never tears
  float edgePin = smoothstep(0.01, 0.10, p.x) * smoothstep(0.99, 0.90, p.x)
                * smoothstep(0.005, 0.06, p.y);

  // Subject silhouette weights
  vec2 hc = (p - vec2(0.50, 0.40)) / vec2(0.31, 0.38);
  float headMask = exp(-0.5 * dot(hc, hc) * 1.15) * edgePin;
  float torsoMask = smoothstep(0.62, 0.86, p.y) * smoothstep(0.02, 0.14, p.x) * smoothstep(0.98, 0.86, p.x);
  float subjectMask = clamp(headMask + torsoMask * 0.85, 0.0, 1.0);
  vHeadMask = headMask;

  vec2 disp = vec2(0.0);

  // 1. Breathing & shoulder tension
  disp.y -= (0.0048 * uBreath + 0.010 * uShoulderTension) * torsoMask;
  disp.x += (p.x - 0.5) * (0.0045 * uBreath) * torsoMask;
  disp.y -= 0.0016 * uBreath * headMask;

  // 2. FACS Action Units in canonical space
  // AU1: Inner brow raise (oblique worry/vulnerability)
  float wBiL = gauss(p, uBrowInnerL, vec2(0.048, 0.036));
  float wBiR = gauss(p, uBrowInnerR, vec2(0.048, 0.036));
  disp.y -= 0.0165 * uAu1 * (wBiL + wBiR);
  disp.x += 0.0032 * uAu1 * (wBiL - wBiR);

  // AU2: Outer/arch brow raise
  float wBoL = gauss(p, uBrowArchL, vec2(0.055, 0.034)) + 0.6 * gauss(p, uBrowOuterL, vec2(0.045, 0.032));
  float wBoR = gauss(p, uBrowArchR, vec2(0.055, 0.034)) + 0.6 * gauss(p, uBrowOuterR, vec2(0.045, 0.032));
  disp.y -= 0.0115 * uAu2 * (wBoL + wBoR);

  // AU4: Brow lowerer & glabellar knit (confusion / concentration / pain / guardedness)
  disp.y += 0.0105 * uAu4 * (wBiL + wBiR + 0.45 * (wBoL + wBoR));
  disp.x += 0.0072 * uAu4 * (wBiL - wBiR);

  // AU6: Cheek raiser (genuine warmth / Duchenne eye crinkle)
  float wChkL = gauss(p, uLeftEye + vec2(-0.01, 0.068), vec2(0.065, 0.052));
  float wChkR = gauss(p, uRightEye + vec2(0.01, 0.068), vec2(0.065, 0.052));
  disp.y -= 0.0095 * uAu6 * (wChkL + wChkR);

  // Mouth corner landmarks
  vec2 mL = uMouthCenter + vec2(-uMouthHalfW, 0.0);
  vec2 mR = uMouthCenter + vec2(uMouthHalfW, 0.0);
  float wML = gauss(p, mL, vec2(0.048, 0.042));
  float wMR = gauss(p, mR, vec2(0.048, 0.042));

  // AU12: Symmetric lip corner puller (warm/nervous smile)
  disp.x += (-0.0105 * wML + 0.0105 * wMR) * uAu12;
  disp.y -= 0.0125 * (wML + wMR) * uAu12;

  // Asymmetric dry smirk (downplayer persona signature tell)
  disp.x += (-0.0120 * wML + 0.0025 * wMR) * uSmirk;
  disp.y += (-0.0140 * wML + 0.0025 * wMR) * uSmirk;

  // AU14 + AU23: Dimpler & lip tightener (guarded / withholding)
  float wLipMid = gauss(p, uMouthCenter, vec2(uMouthHalfW * 1.15, 0.032));
  disp.x += (uMouthCenter.x - p.x) * 0.11 * (uAu23 + 0.4 * uAu14) * wLipMid;

  // AU15: Lip corner depressor (sadness / vulnerability / fear)
  disp.y += 0.0110 * (wML + wMR) * uAu15;

  // AU17: Chin raiser ("probably nothing" shrug / doubt)
  float wChin = gauss(p, vec2(uMouthCenter.x, (uMouthCenter.y + uChinY) * 0.54), vec2(0.075, 0.048));
  disp.y -= 0.0075 * uAu17 * wChin;

  // Viseme mouth width & jaw drop
  float widthDelta = 0.010 * uMouthSpread - 0.012 * uMouthPucker;
  disp.x += (-widthDelta * wML + widthDelta * wMR);

  float jawRegion = smoothstep(uMouthCenter.y - 0.010, uMouthCenter.y + 0.045, p.y)
                  * gauss(p, vec2(uMouthCenter.x, (uMouthCenter.y + uChinY) * 0.52), vec2(0.145, 0.125));
  disp.y += 0.030 * uJawOpen * jawRegion;

  // 3. 2.5D Head Pose: lean (zoom), roll around cervical pivot, yaw/pitch volumetric depth parallax
  vec2 posed = p + disp * edgePin;

  vec2 pivot = vec2(0.50, uNeckY);
  float leanScale = 1.0 + 0.032 * uHeadPose.w * subjectMask;
  posed = pivot + (posed - pivot) * leanScale;

  float rollRad = radians(uHeadPose.z) * headMask;
  float cr = cos(rollRad), sr = sin(rollRad);
  vec2 rel = posed - pivot;
  posed = pivot + vec2(rel.x * cr - rel.y * sr, rel.x * sr + rel.y * cr);

  // Volumetric pseudo-depth: nose tip sits forward (+1.0), eyes/mouth (+0.7), cheeks (+0.4), ears (-0.12)
  float noseDepth = 0.40 * gauss(p, uNoseTip, vec2(0.065, 0.075));
  float centerFace = 0.72 * gauss(p, vec2(0.50, 0.49), vec2(0.15, 0.19)) - 0.14;
  float depth = (centerFace + noseDepth) * headMask;
  posed.x += radians(uHeadPose.x) * 0.052 * depth;
  posed.y -= radians(uHeadPose.y) * 0.045 * depth;

  gl_Position = vec4(posed.x * 2.0 - 1.0, 1.0 - posed.y * 2.0, 0.0, 1.0);
}
`;

const FRAG_SRC = `#version 300 es
precision highp float;

in vec2 vCanon;
in vec2 vUvA;
in vec2 vUvB;
in float vHeadMask;

uniform sampler2D uTexA;
uniform sampler2D uTexB;
uniform float uMorphBlend;

// Eye & mouth landmarks in canonical [0..1] space
uniform vec2 uLeftEye;
uniform vec4 uLeftEyeBounds;   // innerX, outerX, upperLidY, lowerLidY
uniform vec2 uRightEye;
uniform vec4 uRightEyeBounds;  // innerX, outerX, upperLidY, lowerLidY
uniform float uIrisR;

uniform vec2 uMouthCenter;
uniform float uMouthHalfW;
uniform float uUpperLipH;
uniform float uLowerLipH;

// Dynamic animation uniforms
uniform vec2 uGaze;          // [-1..1]^2
uniform float uBlink;        // 0..1
uniform float uAu4;
uniform float uAu5;
uniform float uAu6;
uniform float uAu7;
uniform float uMouthOpen;    // 0..1
uniform float uMouthSpread;  // 0..1
uniform float uMouthPucker;  // 0..1
uniform float uFlush;        // 0..1 cheek/brow warmth
uniform float uPallor;       // 0..1 distress pallor
uniform vec4 uAging;         // creases, hairSilver, underEye, youthSmooth

out vec4 outColor;

vec3 sampleBlended(vec2 deltaUv) {
  vec3 a = texture(uTexA, clamp(vUvA + deltaUv, 0.001, 0.999)).rgb;
  if (uMorphBlend <= 0.001) return a;
  vec3 b = texture(uTexB, clamp(vUvB + deltaUv, 0.001, 0.999)).rgb;
  return mix(a, b, uMorphBlend);
}

// Compute eye blink skin sweep, iris gaze shift, and living corneal specular catchlight
void evalEye(
  vec2 p, vec2 ec, float xMin, float xMax, float ulOpen, float llOpen,
  float closeAmt, inout vec2 uvShift, inout float lashDarken, inout float catchlight
) {
  float cx = 0.5 * (xMin + xMax);
  float hw = 0.5 * abs(xMax - xMin) * 1.06;
  float nx = (p.x - cx) / max(0.001, hw);
  if (abs(nx) >= 1.08) return;

  float arch = max(0.0, 1.0 - nx * nx);
  float yTopOpen = mix(ec.y + 0.002, ulOpen, arch);
  float yBotOpen = mix(ec.y + 0.004, llOpen, arch);

  float lidSweep = clamp(closeAmt, 0.0, 1.0);
  float yTopCur = mix(yTopOpen, yBotOpen + 0.0015, lidSweep * 0.90);
  float yBotCur = mix(yBotOpen, yTopOpen, lidSweep * 0.12 + 0.18 * uAu6 + 0.14 * uAu7);

  float hMask = smoothstep(1.06, 0.78, abs(nx));

  // Descending upper eyelid skin occlusion during blink
  if (lidSweep > 0.015 && p.y >= yTopOpen - 0.004 && p.y <= yTopCur + 0.003) {
    float span = max(0.002, yTopCur - (yTopOpen - 0.014));
    float tLid = clamp((p.y - (yTopOpen - 0.014)) / span, 0.0, 1.0);
    float srcY = mix(yTopOpen - 0.016, yTopOpen - 0.003, tLid);
    float cover = smoothstep(yTopCur + 0.0025, yTopCur - 0.002, p.y) * hMask;
    uvShift.y += (srcY - p.y) * cover;
    // Soft eyelash crease along meeting line
    float crease = exp(-pow((p.y - yTopCur) / 0.0028, 2.0)) * hMask * lidSweep;
    lashDarken = max(lashDarken, crease * 0.52);
  }

  // Open eye interior: subtle iris/pupil gaze glide + wet corneal catchlight
  if (p.y > yTopCur && p.y < yBotCur) {
    float openMask = smoothstep(0.0, 0.0035, p.y - yTopCur)
                   * smoothstep(0.0, 0.0035, yBotCur - p.y)
                   * hMask;
    uvShift -= uGaze * vec2(0.0082, 0.0050) * openMask;

    vec2 irisPos = ec + uGaze * vec2(0.0075, 0.0045);
    vec2 specPos = irisPos + vec2(-uIrisR * 0.28, -uIrisR * 0.28);
    float dSpec = length((p - specPos) / vec2(1.0, 1.1));
    float spec = exp(-pow(dSpec / (uIrisR * 0.19), 2.0)) * openMask * (1.0 - lidSweep * 0.9);
    catchlight = max(catchlight, spec * 0.18);
  }
}

void main() {
  vec2 p = vCanon;
  vec2 uvShift = vec2(0.0);
  float lashDarken = 0.0;
  float catchlight = 0.0;

  float closeAmt = clamp(uBlink + 0.20 * uAu7 - 0.16 * uAu5, 0.0, 1.0);

  // Left eye: outer is smaller x, inner is larger x
  evalEye(
    p, uLeftEye,
    min(uLeftEyeBounds.x, uLeftEyeBounds.y), max(uLeftEyeBounds.x, uLeftEyeBounds.y),
    uLeftEyeBounds.z, uLeftEyeBounds.w,
    closeAmt, uvShift, lashDarken, catchlight
  );
  // Right eye
  evalEye(
    p, uRightEye,
    min(uRightEyeBounds.x, uRightEyeBounds.y), max(uRightEyeBounds.x, uRightEyeBounds.y),
    uRightEyeBounds.z, uRightEyeBounds.w,
    closeAmt, uvShift, lashDarken, catchlight
  );

  // Lip parting & oral cavity visemes when speaking
  float effMW = uMouthHalfW * (1.0 + 0.12 * uMouthSpread - 0.16 * uMouthPucker);
  float mNx = (p.x - uMouthCenter.x) / max(0.001, effMW);
  float oralMix = 0.0;
  vec3 oralCol = vec3(0.0);

  if (uMouthOpen > 0.004 && abs(mNx) < 1.02) {
    float lipArch = pow(max(0.0, 1.0 - mNx * mNx), 1.35);
    float halfGap = 0.020 * uMouthOpen * lipArch;
    float dy = p.y - uMouthCenter.y;

    if (abs(dy) >= halfGap) {
      // Displace upper lip upward and lower lip downward cleanly around the parted seam
      float distOut = abs(dy) - halfGap;
      float falloff = exp(-distOut / 0.026);
      uvShift.y -= sign(dy) * halfGap * falloff;
    } else if (halfGap > 0.0004) {
      // Inside parted lips: shaded anatomical oral cavity + subtle shadowed upper teeth & tongue
      float t = (dy + halfGap) / (2.0 * halfGap); // 0 = upper inner lip, 1 = lower inner lip
      vec3 cav = vec3(0.115, 0.044, 0.052);

      // Upper teeth hint with soft upper-lip ambient occlusion (never cartoon bright!)
      if (uMouthOpen > 0.07 && abs(mNx) < 0.76 && t < 0.34) {
        float toothMask = smoothstep(0.34, 0.18, t) * smoothstep(0.76, 0.56, abs(mNx));
        float lipAO = 0.46 + 0.54 * smoothstep(0.0, 0.22, t);
        float sep = 0.93 + 0.07 * cos(mNx * 22.0);
        vec3 teeth = vec3(0.75, 0.71, 0.67) * lipAO * sep * (1.0 - 0.35 * mNx * mNx);
        cav = mix(cav, teeth, toothMask * 0.85);
      }
      // Subtle warm lower tongue hint on open vowels
      if (uMouthOpen > 0.14 && abs(mNx) < 0.60 && t > 0.64) {
        float tongueMask = smoothstep(0.64, 0.86, t) * (1.0 - mNx * mNx);
        cav = mix(cav, vec3(0.35, 0.145, 0.165), tongueMask * 0.68);
      }

      oralCol = cav;
      // Soft mucosal blend at inner lip rims
      oralMix = smoothstep(0.0, 0.22, min(t, 1.0 - t)) * smoothstep(1.02, 0.86, abs(mNx));
    }
  }

  vec3 col = sampleBlended(uvShift);

  // Micro-contrast & silvering adjustments for continuous age morphing between anchor portraits
  if (uAging.x > 0.05 || uAging.w > 0.05) {
    vec3 blur = 0.25 * (
      sampleBlended(uvShift + vec2(0.0022, 0.0)) +
      sampleBlended(uvShift - vec2(0.0022, 0.0)) +
      sampleBlended(uvShift + vec2(0.0, 0.0022)) +
      sampleBlended(uvShift - vec2(0.0, 0.0022))
    );
    vec3 hiFreq = col - blur;
    float wrinkleZone = exp(-pow((p.y - 0.44) / 0.18, 2.0)) * vHeadMask;
    col += hiFreq * (0.42 * uAging.x - 0.55 * uAging.w) * wrinkleZone;
  }

  // Eyelash crease & corneal catchlight
  col *= (1.0 - lashDarken);
  col += vec3(0.95, 0.97, 1.0) * catchlight;

  // Glabellar furrow shadow on AU4 (brow knit in confusion, worry, or chest tightness)
  if (uAu4 > 0.05) {
    vec2 glab = vec2(0.5 * (uLeftEye.x + uRightEye.x), 0.5 * (uLeftEye.y + uRightEye.y) - 0.032);
    float furrow = exp(-pow((p.x - glab.x) / 0.014, 2.0)) * exp(-pow((p.y - glab.y) / 0.032, 2.0));
    col *= (1.0 - 0.11 * uAu4 * furrow);
  }

  // Physiological cheek warmth (flush on anxiety/shame) & distress pallor
  float cheekL = exp(-0.5 * dot((p - (uLeftEye + vec2(-0.015, 0.095))) / vec2(0.065, 0.050),
                                (p - (uLeftEye + vec2(-0.015, 0.095))) / vec2(0.065, 0.050)));
  float cheekR = exp(-0.5 * dot((p - (uRightEye + vec2(0.015, 0.095))) / vec2(0.065, 0.050),
                                (p - (uRightEye + vec2(0.015, 0.095))) / vec2(0.065, 0.050)));
  float malar = clamp(cheekL + cheekR, 0.0, 1.0) * vHeadMask;
  col += vec3(0.048, -0.012, -0.014) * uFlush * malar;

  if (uPallor > 0.02) {
    float luma = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(col, vec3(luma * 1.02, luma * 1.02, luma * 1.04), 0.24 * uPallor * vHeadMask);
  }

  // Blend oral cavity inside parted lips
  col = mix(col, oralCol, oralMix);

  // Subtle ambient clinical vignette framing the studio background (#1b2436)
  float vig = smoothstep(0.95, 0.35, length((p - vec2(0.5, 0.48)) * vec2(1.05, 1.0)));
  col *= mix(0.86, 1.02, vig);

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

// Shared manifest + decoded image cache across avatar instances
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

    // Live spring-damped animation variables
    this.cur = {
      au1: 0, au2: 0, au4: 0, au5: 0, au6: 0, au7: 0,
      au12: 0, smirk: 0, au14: 0, au15: 0, au17: 0, au23: 0,
      yaw: 0, pitch: 0, roll: 0, lean: 0,
      shoulderTension: 0.3, flush: 0, pallor: 0,
      gazeX: 0, gazeY: 0, blink: 0,
      mouthOpen: 0, jawOpen: 0, mouthSpread: 0, mouthPucker: 0,
      sighBoost: 0,
    };

    // Autonomous physiological timers (blinks, saccades, breathing, micro-expressions, nods)
    this.clock = {
      lastT: performance.now(),
      breathPhase: Math.random() * Math.PI * 2,
      swayPhase: Math.random() * 10,
      nextBlinkAt: performance.now() + 1800,
      blinkStart: -1,
      blinkDur: 230,
      doubleBlinkPending: false,
      nextSaccadeAt: performance.now() + 900,
      saccadeTarget: [0, 0],
      lookingAtDoctor: true,
      microUntil: 0,
      microKind: null,
      microPeak: 0,
      sighStart: -1,
      nextNodAt: performance.now() + 2600,
      nodStart: -1,
      synthSpeakingUntil: 0,
      synthTextEnergy: 0,
      synthPhase: 0,
    };

    // Audio formant lip-sync analyser state
    this.audio = { ctx: null, analyser: null, src: null, freqBuf: null, connectedEl: new WeakMap() };

    // Build DOM wrapper + canvas
    this.canvas = document.createElement("canvas");
    const res = options.resolution || 640;
    this.canvas.width = res;
    this.canvas.height = res;
    this.canvas.className = "vip-avatar-canvas";
    this.canvas.setAttribute("role", "img");
    this.canvas.setAttribute("aria-label", `${this.identity.name}, ${this.identity.age}-year-old patient avatar`);
    this.canvas.style.cssText = "width:100%;height:100%;display:block;border-radius:inherit;object-fit:cover;background:#1b2436;";
    this.mount.replaceChildren(this.canvas);

    this.gl = null;
    this.textures = new Map();
    this._initGL();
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

    // Build 64x64 dense smooth grid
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

    // Cache uniform locations
    this.u = {};
    const count = gl.getProgramParameter(prog, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < count; i++) {
      const info = gl.getActiveUniform(prog, i);
      this.u[info.name] = gl.getUniformLocation(prog, info.name);
    }
    gl.uniform1i(this.u.uTexA, 0);
    gl.uniform1i(this.u.uTexB, 1);
  }

  async ready() {
    try {
      this.manifest = await loadManifest(this.manifestUrl);
      await this._ensurePortraitsLoaded();
    } catch (err) {
      console.warn("PatientAvatar: falling back to procedural canvas mode:", err);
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
      if (this.gl && !this.textures.has(k)) {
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
        this.textures.set(k, tex);
      }
      entry._img = img;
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

  // ---------------- Public SDK API ----------------

  /** Change patient age, gender, or name dynamically (regenerates morph weights seamlessly). */
  async setIdentity(identity = {}) {
    this.identity = {
      ...this.identity,
      ...identity,
      age: clamp(identity.age ?? this.identity.age, 18, 92),
      gender: normalizeGender(identity.gender ?? identity.sex ?? this.identity.gender),
    };
    this.morph = computeDemographicMorph(this.identity.age, this.identity.gender);
    this.canvas.setAttribute("aria-label", `${this.identity.name}, ${this.identity.age}-year-old patient avatar`);
    await this._ensurePortraitsLoaded();
    this._emit();
    return this;
  }

  /** Switch persona preset ("downplayer" | "anxious" | ...) or pass a custom persona vector. */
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

  /** Apply a pre-computed spec/state block directly from `/api/config`, `/api/voice/plan`, `/api/patient_turn`, or `/api/avatar/spec`. */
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

  /**
   * High-level SDK update for live conversation & Patient Engine adaptive trust vectors.
   * Accepts `{ trust, trustVector, phase, opener, sensitive, empathy, jargon, bluffing, fact_ids, emotion }`.
   */
  update(turnOrState = {}) {
    if (turnOrState.facs && turnOrState.nonverbal) {
      return this.applyServerSpec(turnOrState);
    }
    const trustPart = {
      trust: turnOrState.trust ?? this.state?.trust,
      trust_vector: turnOrState.trust_vector || turnOrState.trustVector || this.state?.trust_vector,
    };
    this.state = computeClientAvatarState(this.persona, trustPart, turnOrState);
    this._triggerTurnImpulses(this.state);
    this._emit();
    return this;
  }

  /** Alias matching the documented Engine integration contract. */
  updateConversation(payload) { return this.update(payload); }

  /** Full single-call hook for Person B's future `vip/engine.py`. */
  async applyEngineTurn({ identity, vector, state, turn } = {}) {
    if (identity) await this.setIdentity(identity);
    if (vector) this.persona = { ...this.persona, ...vector };
    return this.update({ ...(state || {}), ...(turn || {}) });
  }

  /** Set current turn phase ("idle" | "listening" | "thinking" | "speaking" | "interrupted"). */
  setPhase(phase) {
    if (!this.state?.nonverbal) return this;
    this.state.nonverbal.phase = phase;
    if (phase === "interrupted") {
      // Immediate startled blink + mouth stop on barge-in
      this.clock.blinkStart = performance.now();
      this.clock.synthSpeakingUntil = 0;
      this.cur.mouthOpen *= 0.25;
      this.cur.jawOpen *= 0.25;
    } else if (phase === "thinking") {
      this.clock.saccadeTarget = [0.28, -0.16];
      this.clock.nextSaccadeAt = performance.now() + 650;
    }
    this._emit();
    return this;
  }

  _triggerTurnImpulses(st) {
    const now = performance.now();
    if (st?.micro_expression) {
      this.clock.microKind = st.micro_expression.kind;
      this.clock.microPeak = st.micro_expression.intensity || 0.7;
      this.clock.microUntil = now + (st.micro_expression.duration_ms || 260);
    }
    if (st?.nonverbal?.opener === "sigh") {
      this.clock.sighStart = now;
    }
  }

  // ---------------- Audio Lip-Sync Connectors ----------------

  _ensureAudioAnalyser() {
    if (!this.audio.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      const ctx = new AC();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      analyser.smoothingTimeConstant = 0.55;
      this.audio.ctx = ctx;
      this.audio.analyser = analyser;
      this.audio.freqBuf = new Uint8Array(analyser.frequencyBinCount);
    }
    if (this.audio.ctx.state === "suspended") {
      this.audio.ctx.resume().catch(() => {});
    }
    return this.audio.analyser;
  }

  /** Connect a WebRTC / MediaStream (e.g. OpenAI Realtime remote audio) for 60fps formant lip-sync. */
  connectAudioStream(mediaStream) {
    if (!mediaStream) return this;
    const analyser = this._ensureAudioAnalyser();
    if (!analyser) return this;
    try {
      if (this.audio.streamSrc) this.audio.streamSrc.disconnect();
    } catch {}
    const src = this.audio.ctx.createMediaStreamSource(mediaStream);
    src.connect(analyser);
    this.audio.streamSrc = src;
    return this;
  }

  /** Connect an HTMLAudioElement (e.g. `/api/tts` MP3 playback) for real-time formant lip-sync. */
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

  /** Drive syllable/viseme lip-sync during browser `speechSynthesis` (offline / keyless fallback). */
  notifySpeechSynthesis(utterance, text = "") {
    const words = Math.max(1, String(text || utterance?.text || "").trim().split(/\s+/).length);
    const estMs = Math.min(20000, words * 360 + 350);
    this.clock.synthText = String(text || utterance?.text || "");
    this.clock.synthCharIdx = 0;

    const start = () => {
      this.clock.synthSpeakingUntil = performance.now() + estMs;
      this.setPhase("speaking");
    };
    const end = () => {
      this.clock.synthSpeakingUntil = 0;
      if (this.state?.nonverbal?.phase === "speaking") this.setPhase("idle");
    };

    if (utterance && typeof utterance.addEventListener === "function") {
      utterance.addEventListener("start", start);
      utterance.addEventListener("boundary", (ev) => {
        this.clock.synthCharIdx = ev.charIndex || 0;
        this.clock.synthPulseAt = performance.now();
      });
      utterance.addEventListener("end", end);
      utterance.addEventListener("error", end);
    } else {
      start();
    }
    return this;
  }

  /** Trigger a short standalone simulated speech envelope (handy in SDK Studio demos). */
  simulateSpeech(durationMs = 2400, text = "Honestly, it is probably nothing, my wife made me come.") {
    this.clock.synthText = text;
    this.clock.synthSpeakingUntil = performance.now() + durationMs;
    this.setPhase("speaking");
    setTimeout(() => {
      if (performance.now() >= this.clock.synthSpeakingUntil - 20) this.setPhase("idle");
    }, durationMs + 30);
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

  // ---------------- 60 FPS Biomechanical & Shader Step ----------------

  _sampleVisemes(now) {
    let open = 0, jaw = 0, spread = 0, pucker = 0;

    // 1. WebAudio spectral formant energy (live WebRTC or TTS MP3)
    if (this.audio.analyser && this.audio.freqBuf) {
      this.audio.analyser.getByteFrequencyData(this.audio.freqBuf);
      const b = this.audio.freqBuf;
      // At 48kHz / 512 FFT -> ~93.75 Hz per bin:
      // Low (180..650 Hz: vowel F1 / jaw openness): bins 2..7
      // Mid (750..2300 Hz: front vowel F2 / spread 'ee'/'eh'): bins 8..24
      // High (2600..6000 Hz: sibilants/fricatives 's'/'f'): bins 28..64
      let low = 0, mid = 0, hi = 0;
      for (let i = 2; i <= 7; i++) low += b[i];
      for (let i = 8; i <= 24; i++) mid += b[i];
      for (let i = 28; i <= 64; i++) hi += b[i];
      low /= (6 * 255);
      mid /= (17 * 255);
      hi /= (37 * 255);

      const energy = Math.max(0, low * 0.65 + mid * 0.45 - 0.055);
      if (energy > 0.01) {
        open = clamp(energy * 2.15, 0, 0.92);
        jaw = clamp(low * 1.95 - 0.08, 0, 0.88);
        spread = clamp((mid - low * 0.55) * 2.2, 0, 0.85);
        pucker = clamp((low - mid * 1.15) * 1.8, 0, 0.75);
        if (hi > 0.18 && low < 0.22) {
          // Fricative / sibilant ('s', 'sh', 'f'): narrow lip aperture, slight spread
          open = Math.min(open, 0.24);
          spread = Math.max(spread, 0.35);
        }
      }
    }

    // 2. Browser SpeechSynthesis fallback envelope
    if (now < this.clock.synthSpeakingUntil && open < 0.03) {
      const t = now * 0.001;
      const syl = Math.max(0, Math.sin(t * 17.5) * 0.6 + Math.sin(t * 9.3 + 1.1) * 0.45);
      const ch = (this.clock.synthText || "a")[(Math.floor(t * 13)) % Math.max(1, (this.clock.synthText || "a").length)].toLowerCase();
      const closedCons = "mbp".includes(ch);
      open = closedCons ? 0.01 : clamp(syl * 0.72, 0, 0.78);
      jaw = open * 0.85;
      spread = "eiay".includes(ch) ? 0.52 : 0.1;
      pucker = "ouw".includes(ch) ? 0.55 : 0.05;
    }

    // 3. Audible sigh exhale parts lips softly even before words start
    if (this.cur.sighBoost > 0.15) {
      open = Math.max(open, 0.18 * this.cur.sighBoost);
      jaw = Math.max(jaw, 0.12 * this.cur.sighBoost);
    }

    return { open, jaw, spread, pucker };
  }

  _stepPhysics(now) {
    const dt = Math.min(0.05, Math.max(0.001, (now - this.clock.lastT) * 0.001));
    this.clock.lastT = now;

    const st = this.state || {};
    const f = st.facs || {};
    const nv = st.nonverbal || {};
    const hp = nv.head_pose || {};

    // Breathing & sigh impulse
    const bpm = nv.breath_rate_per_min || 14;
    this.clock.breathPhase += dt * (bpm / 60) * Math.PI * 2;
    let sigh = 0;
    if (this.clock.sighStart > 0) {
      const el = (now - this.clock.sighStart) * 0.001;
      if (el < 0.55) sigh = Math.sin((el / 0.55) * Math.PI * 0.5);           // deep inhale lift
      else if (el < 1.55) sigh = Math.cos(((el - 0.55) / 1.0) * Math.PI * 0.5) - 0.35; // shoulder drop exhale
      else this.clock.sighStart = -1;
    }
    this.cur.sighBoost = Math.max(0, sigh);
    this.breathVal = Math.sin(this.clock.breathPhase) * (nv.breath_depth ?? 0.38) + sigh * 0.85;

    // Ekman micro-expression transient override (~260ms flash before persona mask settles)
    let microAu1 = 0, microAu4 = 0, microAu5 = 0;
    if (now < this.clock.microUntil) {
      const rem = (this.clock.microUntil - now) / 260;
      const env = Math.sin(clamp(rem) * Math.PI) * this.clock.microPeak;
      if (this.clock.microKind === "suppressed_worry") {
        microAu1 = 0.72 * env;
        microAu4 = 0.58 * env;
        microAu5 = 0.42 * env;
      } else {
        microAu4 = 0.65 * env;
      }
    }

    // Listening backchannel micro-nods when doctor is speaking
    let nodPitch = 0;
    if (nv.phase === "listening" && now >= this.clock.nextNodAt) {
      this.clock.nodStart = now;
      this.clock.nextNodAt = now + 2600 + Math.random() * 2400;
    }
    if (this.clock.nodStart > 0) {
      const ne = (now - this.clock.nodStart) * 0.001;
      if (ne < 0.52) nodPitch = -3.2 * Math.sin((ne / 0.52) * Math.PI) * (0.45 + 0.55 * (st.trust ?? 0.5));
      else this.clock.nodStart = -1;
    }

    // Natural physiological head micro-sway so face never freezes like a photograph
    this.clock.swayPhase += dt;
    const swayYaw = Math.sin(this.clock.swayPhase * 0.9) * 0.55 + Math.sin(this.clock.swayPhase * 2.1) * 0.22;
    const swayPitch = Math.cos(this.clock.swayPhase * 0.75) * 0.42 + nodPitch;
    const swayRoll = Math.sin(this.clock.swayPhase * 0.62 + 1.3) * 0.38;

    // Smooth exponential spring damping for facial muscles & posture
    const muscleRate = 1 - Math.exp(-dt * 8.5);
    const poseRate = 1 - Math.exp(-dt * 4.2);

    this.cur.au1 = lerp(this.cur.au1, clamp((f.au1_inner_brow_raise || 0) + microAu1), muscleRate);
    this.cur.au2 = lerp(this.cur.au2, f.au2_outer_brow_raise || 0, muscleRate);
    this.cur.au4 = lerp(this.cur.au4, clamp((f.au4_brow_lowerer || 0) + microAu4), muscleRate);
    this.cur.au5 = lerp(this.cur.au5, clamp((f.au5_upper_lid_raiser || 0) + microAu5), muscleRate);
    this.cur.au6 = lerp(this.cur.au6, f.au6_cheek_raiser || 0, muscleRate);
    this.cur.au7 = lerp(this.cur.au7, f.au7_lid_tightener || 0, muscleRate);
    this.cur.au12 = lerp(this.cur.au12, f.au12_lip_corner_puller || 0, muscleRate);
    // Suppress smirk briefly while suppressed-worry micro-expression flashes!
    const smirkTarget = now < this.clock.microUntil ? 0 : (f.au12_asymmetric_smirk || 0);
    this.cur.smirk = lerp(this.cur.smirk, smirkTarget, muscleRate);
    this.cur.au14 = lerp(this.cur.au14, f.au14_dimpler || 0, muscleRate);
    this.cur.au15 = lerp(this.cur.au15, f.au15_lip_corner_depressor || 0, muscleRate);
    this.cur.au17 = lerp(this.cur.au17, f.au17_chin_raiser || 0, muscleRate);
    this.cur.au23 = lerp(this.cur.au23, f.au23_lip_tightener || 0, muscleRate);

    const speakEnergy = this.cur.mouthOpen;
    const speechHeadAccent = speakEnergy > 0.12 ? Math.sin(now * 0.011) * 1.1 * speakEnergy : 0;

    this.cur.yaw = lerp(this.cur.yaw, (hp.yaw || 0) + swayYaw, poseRate);
    this.cur.pitch = lerp(this.cur.pitch, (hp.pitch || 0) + swayPitch + speechHeadAccent, poseRate);
    this.cur.roll = lerp(this.cur.roll, (hp.roll || 0) + swayRoll, poseRate);
    this.cur.lean = lerp(this.cur.lean, hp.lean || 0, poseRate);
    this.cur.shoulderTension = lerp(this.cur.shoulderTension, nv.shoulder_tension ?? 0.3, poseRate);
    this.cur.flush = lerp(this.cur.flush, nv.skin_flush || 0, poseRate * 0.5);
    this.cur.pallor = lerp(this.cur.pallor, nv.skin_pallor || 0, poseRate * 0.5);

    // Saccadic eye gaze: alternates between direct eye contact with doctor and persona-driven gaze breaks
    if (now >= this.clock.nextSaccadeAt) {
      const ecProb = nv.eye_contact ?? 0.65;
      const lookDirect = Math.random() < ecProb;
      const bias = nv.gaze_bias || [0, 0];
      if (lookDirect) {
        this.clock.saccadeTarget = [(Math.random() - 0.5) * 0.10, (Math.random() - 0.5) * 0.08];
      } else {
        this.clock.saccadeTarget = [
          clamp(bias[0] + (Math.random() - 0.5) * 0.28, -0.75, 0.75),
          clamp(bias[1] + (Math.random() - 0.5) * 0.22, -0.60, 0.60),
        ];
      }
      const rate = nv.saccade_rate || 1.0;
      this.clock.nextSaccadeAt = now + (750 + Math.random() * 1650) / rate;
    }
    const gazeRate = 1 - Math.exp(-dt * 18.0); // human saccades are crisp & fast
    this.cur.gazeX = lerp(this.cur.gazeX, this.clock.saccadeTarget[0], gazeRate);
    this.cur.gazeY = lerp(this.cur.gazeY, this.clock.saccadeTarget[1], gazeRate);

    // Natural asymmetric blinking (fast 80ms close, 150ms open + occasional double-blink on anxiety)
    if (this.clock.blinkStart < 0 && now >= this.clock.nextBlinkAt) {
      this.clock.blinkStart = now;
      const bRate = nv.blink_rate_per_min || 16;
      const meanGap = 60000 / Math.max(6, bRate);
      if (this.clock.doubleBlinkPending) {
        this.clock.doubleBlinkPending = false;
        this.clock.nextBlinkAt = now + meanGap * (0.55 + Math.random() * 0.85);
      } else if (Math.random() < 0.16 + 0.18 * (this.persona.anxiety || 0.3)) {
        this.clock.doubleBlinkPending = true;
        this.clock.nextBlinkAt = now + 290;
      } else {
        this.clock.nextBlinkAt = now + meanGap * (0.55 + Math.random() * 0.90);
      }
    }
    if (this.clock.blinkStart > 0) {
      const be = now - this.clock.blinkStart;
      if (be < 80) this.cur.blink = be / 80;
      else if (be < 235) this.cur.blink = 1 - (be - 80) / 155;
      else { this.cur.blink = 0; this.clock.blinkStart = -1; }
    } else {
      this.cur.blink = 0;
    }

    // Audio / speech viseme smoothing (fast attack, smooth release)
    const vis = this._sampleVisemes(now);
    const lipAttack = 1 - Math.exp(-dt * 28.0);
    const lipRelease = 1 - Math.exp(-dt * 15.0);
    this.cur.mouthOpen = lerp(this.cur.mouthOpen, vis.open, vis.open > this.cur.mouthOpen ? lipAttack : lipRelease);
    this.cur.jawOpen = lerp(this.cur.jawOpen, vis.jaw, vis.jaw > this.cur.jawOpen ? lipAttack : lipRelease);
    this.cur.mouthSpread = lerp(this.cur.mouthSpread, vis.spread, lipRelease);
    this.cur.mouthPucker = lerp(this.cur.mouthPucker, vis.pucker, lipRelease);
  }

  _renderGL() {
    const gl = this.gl;
    if (!gl || !this.manifest) return;

    const pA = this.manifest.portraits[this.morph.primary];
    const pB = this.manifest.portraits[this.morph.secondary] || pA;
    const texA = this.textures.get(this.morph.primary);
    const texB = this.textures.get(this.morph.secondary) || texA;
    if (!pA || !texA) return;

    const blend = texB === texA ? 0 : (this.morph.blend || 0);
    const lmA = pA.landmarks;
    const lmB = pB.landmarks;
    const lm = blendLandmarks(lmA, lmB, blend);

    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.clearColor(27 / 255, 36 / 255, 54 / 255, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);

    gl.useProgram(this.prog);
    gl.bindVertexArray(this.vao);

    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, texA);
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, texB);

    const u = this.u;
    const c = this.cur;

    gl.uniform1f(u.uMorphBlend, blend);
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

    // Dual-portrait landmark correspondence deltas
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
    gl.uniform1f(u.uBreath, this.breathVal || 0);
    gl.uniform1f(u.uShoulderTension, c.shoulderTension);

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

    gl.uniform1f(u.uJawOpen, c.jawOpen);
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
    if (pA?._img) {
      ctx.save();
      ctx.translate(w * 0.5, h * 0.82);
      ctx.rotate((this.cur.roll * Math.PI) / 180);
      const sc = 1 + 0.03 * this.cur.lean;
      ctx.scale(sc, sc);
      ctx.drawImage(pA._img, -w * 0.5, -h * 0.82 - this.breathVal * 3, w, h);
      ctx.restore();
      return;
    }

    // Pure procedural fallback if offline with no image assets
    ctx.save();
    ctx.translate(w * 0.5, h * 0.46 - (this.breathVal || 0) * 3);
    ctx.fillStyle = "#d9ad92";
    ctx.beginPath();
    ctx.ellipse(0, 0, w * 0.21, h * 0.27, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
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

/** One-call factory for creating and awaiting a ready human patient avatar. */
export async function createPatientAvatar(mount, options = {}) {
  const avatar = new PatientAvatar(mount, options);
  return avatar.ready();
}

/** Custom Web Component: `<patient-avatar age="58" gender="male" persona="downplayer" trust="0.35"></patient-avatar>` */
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
