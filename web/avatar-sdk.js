/**
 * VIP Human Patient Video-Call Avatar & Real-Time Emotion SDK (`web/avatar-sdk.js`)
 *
 * Engineered for lifelike GP consultation telehealth presence with:
 * - 16 rich clinical & human expressions (`attentive`, `guarded`, `wry_deflecting`, `anxious`,
 *   `puzzled`, `skeptical`, `in_pain`, `frustrated`, `surprised`, `exhausted`, `tearful`,
 *   `ashamed`, `vulnerable`, `relieved`, `warm_laugh`, `thinking`).
 * - Full expression flexibility: multi-emotion blending (`setExpression({ in_pain: 0.7, wry_deflecting: 0.5 })`),
 *   global expressiveness scaling (`setExpressionIntensity(0.2..1.8)`), direct per-channel muscle overrides
 *   (`setFacsOverride({ ... })`), and momentary Ekman micro-expression leaks (`flashMicroExpression(...)`).
 * - 100% NaN-free WebGL2 shaders on Windows ANGLE/D3D11, Metal, Vulkan & OpenGL (strictly `sq()` and `lo < hi`).
 * - Per-pixel anatomical articulation (`896x672` precision, zero rubber-sheet vertex stretching):
 *   asymmetric left/right brows masked above upper eyelids, wide-to-droopy eyelids (`AU5`/`AU43`),
 *   crow's-feet & glabellar "11" creases, paranasal pain wince (`AU9`/`AU38`), wet tear meniscus,
 *   mentalis chin tension (`AU17`), and skull-anchored dental arch + critically-damped lip-sync springs.
 */

const DEFAULT_MANIFEST_URL = "/static/avatars/manifest.json";

import { Real3DAvatarRenderer, AVATAR_3D_MODELS, pickModel3D, buildVisemeTimeline, textToVisemeUnits, OCULUS_VISEMES } from "/static/avatar-3d.js";
export { AVATAR_3D_MODELS, OCULUS_VISEMES, buildVisemeTimeline };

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

export const EXPRESSION_PROTOTYPES = {
  attentive: {
    label: "Attentive",
    au1: 0.05, au2: 0.08, au4: 0.04, au5: 0.06, au6: 0.10, au7: 0.04,
    au9: 0.0, au12: 0.12, smirk: 0.0, au14: 0.0, au15: 0.0, au17: 0.0,
    au18: 0.0, au20: 0.0, au23: 0.0, au26: 0.0, au38: 0.0, au43: 0.0,
    brow_asym: 0.0, tear_film: 0.0, yaw: 0.0, pitch: 0.5, roll: 0.8, gaze: [0.0, 0.0],
  },
  guarded: {
    label: "Guarded",
    au1: 0.06, au2: 0.0, au4: 0.46, au5: 0.0, au6: 0.0, au7: 0.36,
    au9: 0.0, au12: 0.0, smirk: 0.08, au14: 0.32, au15: 0.12, au17: 0.35,
    au18: 0.0, au20: 0.0, au23: 0.58, au26: 0.0, au38: 0.0, au43: 0.08,
    brow_asym: -0.15, tear_film: 0.0, yaw: -4.5, pitch: -1.8, roll: -1.2, gaze: [-0.14, -0.06],
  },
  wry_deflecting: {
    label: "Wry Smirk",
    au1: 0.14, au2: 0.28, au4: 0.12, au5: 0.0, au6: 0.38, au7: 0.18,
    au9: 0.0, au12: 0.18, smirk: 0.82, au14: 0.52, au15: 0.0, au17: 0.28,
    au18: 0.0, au20: 0.0, au23: 0.12, au26: 0.0, au38: 0.0, au43: 0.06,
    brow_asym: -0.52, tear_film: 0.0, yaw: -2.5, pitch: 2.2, roll: 3.8, gaze: [-0.18, -0.08],
  },
  anxious: {
    label: "Anxious",
    au1: 0.76, au2: 0.18, au4: 0.56, au5: 0.46, au6: 0.0, au7: 0.22,
    au9: 0.0, au12: 0.0, smirk: 0.0, au14: 0.0, au15: 0.26, au17: 0.24,
    au18: 0.0, au20: 0.24, au23: 0.18, au26: 0.06, au38: 0.28, au43: 0.0,
    brow_asym: 0.08, tear_film: 0.28, yaw: -1.2, pitch: -1.5, roll: -1.8, gaze: [0.06, -0.04],
  },
  puzzled: {
    label: "Puzzled",
    au1: 0.12, au2: 0.32, au4: 0.74, au5: 0.0, au6: 0.08, au7: 0.64,
    au9: 0.08, au12: 0.0, smirk: 0.0, au14: 0.0, au15: 0.08, au17: 0.16,
    au18: 0.22, au20: 0.0, au23: 0.0, au26: 0.08, au38: 0.0, au43: 0.0,
    brow_asym: 0.46, tear_film: 0.0, yaw: 1.2, pitch: 0.8, roll: 6.4, gaze: [0.06, 0.04],
  },
  skeptical: {
    label: "Skeptical",
    au1: 0.10, au2: 0.56, au4: 0.48, au5: 0.0, au6: 0.12, au7: 0.44,
    au9: 0.06, au12: 0.0, smirk: 0.44, au14: 0.42, au15: 0.14, au17: 0.34,
    au18: 0.15, au20: 0.0, au23: 0.36, au26: 0.0, au38: 0.0, au43: 0.14,
    brow_asym: 0.85, tear_film: 0.0, yaw: -3.6, pitch: 2.6, roll: -3.4, gaze: [0.22, -0.04],
  },
  in_pain: {
    label: "In Pain (Wince)",
    au1: 0.48, au2: 0.0, au4: 0.82, au5: 0.0, au6: 0.58, au7: 0.78,
    au9: 0.68, au12: 0.0, smirk: 0.0, au14: 0.0, au15: 0.28, au17: 0.22,
    au18: 0.0, au20: 0.64, au23: 0.0, au26: 0.18, au38: 0.58, au43: 0.24,
    brow_asym: -0.12, tear_film: 0.32, yaw: -1.8, pitch: -3.6, roll: -2.8, gaze: [-0.08, 0.12],
  },
  frustrated: {
    label: "Frustrated",
    au1: 0.0, au2: 0.0, au4: 0.80, au5: 0.18, au6: 0.10, au7: 0.66,
    au9: 0.34, au12: 0.0, smirk: 0.0, au14: 0.25, au15: 0.22, au17: 0.42,
    au18: 0.0, au20: 0.18, au23: 0.74, au26: 0.0, au38: 0.52, au43: 0.0,
    brow_asym: -0.20, tear_film: 0.0, yaw: -2.4, pitch: -1.4, roll: -1.6, gaze: [0.0, -0.04],
  },
  surprised: {
    label: "Surprised",
    au1: 0.78, au2: 0.82, au4: 0.0, au5: 0.76, au6: 0.0, au7: 0.0,
    au9: 0.0, au12: 0.06, smirk: 0.0, au14: 0.0, au15: 0.0, au17: 0.0,
    au18: 0.14, au20: 0.0, au23: 0.0, au26: 0.34, au38: 0.22, au43: 0.0,
    brow_asym: 0.06, tear_film: 0.0, yaw: 0.0, pitch: 2.4, roll: 0.6, gaze: [0.0, -0.05],
  },
  exhausted: {
    label: "Exhausted",
    au1: 0.22, au2: 0.0, au4: 0.18, au5: 0.0, au6: 0.0, au7: 0.08,
    au9: 0.0, au12: 0.0, smirk: 0.0, au14: 0.0, au15: 0.28, au17: 0.0,
    au18: 0.0, au20: 0.0, au23: 0.0, au26: 0.10, au38: 0.0, au43: 0.56,
    brow_asym: -0.08, tear_film: 0.12, yaw: -1.0, pitch: -3.8, roll: 2.2, gaze: [-0.06, 0.16],
  },
  tearful: {
    label: "Tearful / Grief",
    au1: 0.86, au2: 0.06, au4: 0.58, au5: 0.12, au6: 0.24, au7: 0.34,
    au9: 0.14, au12: 0.0, smirk: 0.0, au14: 0.0, au15: 0.72, au17: 0.68,
    au18: 0.0, au20: 0.22, au23: 0.18, au26: 0.06, au38: 0.26, au43: 0.16,
    brow_asym: 0.06, tear_film: 0.88, yaw: -1.6, pitch: -4.2, roll: 2.6, gaze: [-0.14, 0.14],
  },
  ashamed: {
    label: "Ashamed",
    au1: 0.32, au2: 0.0, au4: 0.28, au5: 0.0, au6: 0.0, au7: 0.18,
    au9: 0.0, au12: 0.0, smirk: 0.0, au14: 0.28, au15: 0.48, au17: 0.44,
    au18: 0.0, au20: 0.0, au23: 0.52, au26: 0.0, au38: 0.0, au43: 0.32,
    brow_asym: -0.10, tear_film: 0.22, yaw: -4.2, pitch: -5.2, roll: -2.0, gaze: [-0.36, -0.26],
  },
  vulnerable: {
    label: "Vulnerable",
    au1: 0.80, au2: 0.10, au4: 0.44, au5: 0.18, au6: 0.12, au7: 0.20,
    au9: 0.0, au12: 0.0, smirk: 0.0, au14: 0.0, au15: 0.62, au17: 0.38,
    au18: 0.0, au20: 0.10, au23: 0.08, au26: 0.04, au38: 0.14, au43: 0.08,
    brow_asym: 0.05, tear_film: 0.65, yaw: -1.0, pitch: -3.0, roll: 2.4, gaze: [-0.06, 0.06],
  },
  relieved: {
    label: "Relieved",
    au1: 0.08, au2: 0.18, au4: 0.0, au5: 0.06, au6: 0.66, au7: 0.08,
    au9: 0.0, au12: 0.64, smirk: 0.06, au14: 0.0, au15: 0.0, au17: 0.0,
    au18: 0.0, au20: 0.0, au23: 0.0, au26: 0.0, au38: 0.0, au43: 0.06,
    brow_asym: 0.0, tear_film: 0.08, yaw: 0.0, pitch: 1.8, roll: 2.4, gaze: [0.0, 0.0],
  },
  warm_laugh: {
    label: "Warm Laugh",
    au1: 0.12, au2: 0.26, au4: 0.0, au5: 0.0, au6: 0.84, au7: 0.24,
    au9: 0.08, au12: 0.82, smirk: 0.08, au14: 0.0, au15: 0.0, au17: 0.0,
    au18: 0.0, au20: 0.0, au23: 0.0, au26: 0.36, au38: 0.12, au43: 0.08,
    brow_asym: -0.08, tear_film: 0.14, yaw: 0.8, pitch: 2.6, roll: 3.2, gaze: [0.0, 0.0],
  },
  thinking: {
    label: "Thinking",
    au1: 0.14, au2: 0.34, au4: 0.36, au5: 0.08, au6: 0.0, au7: 0.26,
    au9: 0.0, au12: 0.0, smirk: 0.10, au14: 0.22, au15: 0.0, au17: 0.24,
    au18: 0.46, au20: 0.0, au23: 0.22, au26: 0.0, au38: 0.0, au43: 0.06,
    brow_asym: 0.42, tear_film: 0.0, yaw: 2.8, pitch: 2.2, roll: 3.6, gaze: [0.30, -0.20],
  },
};

const MALE_ANCHORS = [[26, "male_26"], [58, "male_58"], [76, "male_76"]];
const FEMALE_ANCHORS = [[26, "female_26"], [45, "female_45"], [76, "female_76"]];

/** Build 9-band 2nd-order Spherical Harmonics RGB coefficients from directional key light (azimuthDeg, elevDeg) + ambient. */
export function buildDirectionalSH(azimuthDeg = -38, elevDeg = 22, keyRGB = [1.12, 1.06, 0.98], ambRGB = [0.64, 0.66, 0.70]) {
  const az = (azimuthDeg * Math.PI) / 180;
  const el = (elevDeg * Math.PI) / 180;
  const lx = Math.sin(az) * Math.cos(el);
  const ly = -Math.sin(el);
  const lz = Math.cos(az) * Math.cos(el);
  // Clamped-cosine Lambertian zonal harmonics: A0=pi, A1=2*pi/3, A2=pi/4 (normalized to unit peak)
  const c0 = 0.282095;
  const c1 = 0.488603 * 0.6667;
  const c2 = 0.25;
  const b = [
    c0,
    c1 * ly,
    c1 * lz,
    c1 * lx,
    1.092548 * c2 * lx * ly,
    1.092548 * c2 * ly * lz,
    0.315392 * c2 * (3 * lz * lz - 1),
    1.092548 * c2 * lx * lz,
    0.546274 * c2 * (lx * lx - ly * ly),
  ];
  const out = [];
  for (let i = 0; i < 9; i++) {
    const amb = i === 0 ? 1.0 / 0.282095 : 0.0;
    out.push([
      +(amb * ambRGB[0] + b[i] * keyRGB[0] * 3.1).toFixed(4),
      +(amb * ambRGB[1] + b[i] * keyRGB[1] * 3.1).toFixed(4),
      +(amb * ambRGB[2] + b[i] * keyRGB[2] * 3.1).toFixed(4),
    ]);
  }
  return out;
}

export const SH_LIGHT_PRESETS = {
  fitted: null, // Uses exact Analysis-by-Synthesis fitted GP office SH from manifest.json!
  left_window: buildDirectionalSH(-58, 18, [1.28, 1.22, 1.12], [0.42, 0.45, 0.50]),
  right_rim: buildDirectionalSH(62, 16, [1.18, 1.14, 1.20], [0.38, 0.40, 0.46]),
  warm_lamp: buildDirectionalSH(-34, 28, [1.32, 1.04, 0.78], [0.48, 0.44, 0.40]),
  cool_clinic: buildDirectionalSH(10, 38, [0.96, 1.08, 1.24], [0.56, 0.60, 0.66]),
  overhead: buildDirectionalSH(0, 68, [1.26, 1.22, 1.16], [0.36, 0.38, 0.42]),
};

const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, Number.isFinite(+v) ? +v : lo));
const lerp = (a, b, t) => a + (b - a) * t;

/** Critically-damped 2nd-order spring-damper step (`omega` in rad/s). Guarantees C1 smooth velocity with zero jitter. */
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

/** Build a smooth, coarticulated syllable viseme schedule from text. */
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

function blendPrototypes(mix) {
  const entries = Object.entries(mix || {}).filter(([k, w]) => EXPRESSION_PROTOTYPES[k] && +w > 0.001);
  if (!entries.length) return null;
  const sum = entries.reduce((acc, [, w]) => acc + +w, 0);
  const norm = Math.max(1.0, sum);
  const out = {};
  const keys = Object.keys(EXPRESSION_PROTOTYPES.attentive).filter((k) => k !== "label" && k !== "gaze");
  for (const fk of keys) {
    out[fk] = entries.reduce((acc, [ek, w]) => acc + EXPRESSION_PROTOTYPES[ek][fk] * (+w / norm), 0);
  }
  out.gaze = [
    entries.reduce((acc, [ek, w]) => acc + EXPRESSION_PROTOTYPES[ek].gaze[0] * (+w / norm), 0),
    entries.reduce((acc, [ek, w]) => acc + EXPRESSION_PROTOTYPES[ek].gaze[1] * (+w / norm), 0),
  ];
  return out;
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
  const intensity = clamp(turn.expression_intensity ?? turn.expressionIntensity ?? 1.0, 0.2, 1.8);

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

  const guardedW = clamp((1 - tVal) * (0.65 + 0.55 * p.bluff - 0.35 * p.openness));
  const anxiousW = clamp(p.anxiety * (0.65 + (turn.sensitive ? 0.35 : 0) - 0.20 * safety));
  const wryW = clamp(p.humour * p.bluff * ((opener === "deflect" || opener === "laugh" || isBluffing) ? 1.25 : 0.35));
  const puzzledW = jargonConfused ? 0.88 : (opener === "echo" ? 0.25 : 0);
  const ashamedW = clamp(((shameTopic || isBluffing) ? 0.75 : 0) * (1 - safety) + (turn.judgemental ? 0.35 : 0));
  const vulnerableW = clamp(deepFear ? 0.88 : (turn.sensitive && tVal >= (+theta[3] || 0.70) ? 0.45 : 0));
  const relievedW = clamp((turn.empathy ? 0.72 : 0) * (0.5 + 0.5 * tVal));
  const attentiveW = clamp(0.30 + 0.55 * tVal * (1 - 0.5 * p.anxiety));
  const inPainW = clamp((chestPain ? 0.75 : 0) * (1 - 0.35 * p.bluff));
  const skepticalW = clamp((turn.skeptical ? 0.85 : 0) + (!jargonConfused ? 0.25 * p.bluff * (1 - clinical) : 0));
  const frustratedW = clamp((turn.frustrated ? 0.85 : 0) + (turn.judgemental && p.anxiety < 0.45 ? 0.42 : 0));
  const surprisedW = clamp((turn.surprised ? 0.85 : 0) + (opener === "oh" ? 0.52 : 0));
  const exhaustedW = clamp((turn.exhausted ? 0.82 : 0) + (opener === "sigh" && p.anxiety < 0.5 ? 0.26 : 0));
  const tearfulW = clamp(turn.tearful ? 0.88 : (facts.has("family_hx") && p.anxiety > 0.55 ? 0.84 : 0));
  const warmLaughW = clamp(turn.warmLaugh ? 0.88 : (opener === "laugh" && tVal >= 0.55 && p.openness >= 0.45 ? 0.80 : 0));
  const thinkingW = clamp(phase === "thinking" && !jargonConfused && !deepFear ? 0.70 : 0);

  const weights = {
    puzzled: puzzledW,
    vulnerable: vulnerableW,
    tearful: tearfulW,
    in_pain: inPainW,
    skeptical: skepticalW,
    frustrated: frustratedW,
    surprised: surprisedW,
    exhausted: exhaustedW,
    warm_laugh: warmLaughW,
    thinking: thinkingW,
    wry_deflecting: wryW,
    relieved: relievedW,
    ashamed: ashamedW,
    anxious: anxiousW,
    guarded: guardedW,
    attentive: attentiveW,
  };

  const explicitMix = { ...(turn.emotion_mix || turn.emotionMix || {}) };
  if (turn.emotion && turn.emotion !== "auto" && EXPRESSION_PROTOTYPES[turn.emotion]) {
    explicitMix[turn.emotion] = Math.max(explicitMix[turn.emotion] || 0, 1.0);
  }
  const hasExplicit = Object.values(explicitMix).some((v) => +v > 0.001);

  let emotion = "attentive";
  if (hasExplicit) {
    let best = -1;
    for (const [k, v] of Object.entries(explicitMix)) {
      if (EXPRESSION_PROTOTYPES[k] && +v > best) { best = +v; emotion = k; }
    }
    for (const k of Object.keys(weights)) {
      weights[k] = clamp(explicitMix[k] ?? weights[k] * 0.18, 0, 1);
    }
  } else {
    let best = -1;
    for (const [k, v] of Object.entries(weights)) {
      if (v > best) { best = v; emotion = k; }
    }
  }

  let au1 = clamp(0.72 * anxiousW + 0.82 * vulnerableW + 0.85 * tearfulW + 0.75 * surprisedW + 0.45 * inPainW + 0.25 * ashamedW + (opener === "sigh" ? 0.30 : 0));
  let au2 = clamp(0.80 * surprisedW + 0.55 * skepticalW + (opener === "oh" ? 0.55 : 0) + 0.30 * thinkingW + 0.22 * puzzledW + 0.18 * p.openness * tVal);
  let au4 = clamp(0.82 * inPainW + 0.78 * frustratedW + 0.68 * puzzledW + 0.52 * anxiousW + 0.42 * guardedW + 0.45 * vulnerableW + 0.45 * skepticalW + (chestPain ? 0.30 : 0) - 0.30 * relievedW);
  let au5 = clamp(0.76 * surprisedW + 0.48 * anxiousW + (opener === "oh" ? 0.35 : 0) - 0.25 * guardedW);
  let au6 = clamp(0.84 * warmLaughW + 0.65 * relievedW + 0.56 * inPainW + 0.35 * wryW + 0.28 * tVal * p.openness);
  let au7 = clamp(0.78 * inPainW + 0.65 * frustratedW + 0.62 * puzzledW + 0.42 * skepticalW + 0.35 * guardedW + (chestPain ? 0.32 : 0));
  let au9 = clamp(0.68 * inPainW + 0.34 * frustratedW + (chestPain && !isBluffing ? 0.28 : 0));
  let au12 = clamp(0.82 * warmLaughW + 0.52 * relievedW + 0.22 * tVal * p.openness + (opener === "laugh" && p.anxiety > 0.5 ? 0.28 : 0));
  let smirk = clamp(0.78 * wryW + 0.42 * skepticalW + (opener === "deflect" ? 0.25 : 0));
  let au14 = clamp((isBluffing ? 0.65 : 0) + 0.45 * wryW + 0.40 * skepticalW + 0.30 * guardedW);
  let au15 = clamp(0.72 * tearfulW + 0.68 * vulnerableW + 0.42 * ashamedW + 0.26 * exhaustedW + (chestPain ? 0.20 : 0) - 0.35 * wryW);
  let au17 = clamp(0.68 * tearfulW + (isBluffing ? 0.48 : 0) + 0.40 * frustratedW + 0.38 * guardedW + 0.30 * ashamedW);
  let au18 = clamp(0.46 * thinkingW + 0.22 * puzzledW + (opener === "sigh" ? 0.24 : 0));
  let au20 = clamp(0.64 * inPainW + 0.24 * anxiousW + 0.22 * tearfulW);
  let au23 = clamp(0.72 * frustratedW + 0.58 * guardedW + 0.45 * ashamedW + 0.35 * skepticalW + (turn.judgemental ? 0.30 : 0) - 0.35 * p.openness);
  let au26 = clamp(0.36 * warmLaughW + 0.34 * surprisedW + 0.16 * inPainW);
  let au38 = clamp(0.58 * inPainW + 0.52 * frustratedW + 0.28 * anxiousW + (chestPain ? 0.25 : 0));
  let au43 = clamp(0.56 * exhaustedW + 0.30 * ashamedW + 0.18 * inPainW);
  let browAsym = clamp(0.85 * skepticalW + 0.44 * puzzledW + 0.40 * thinkingW - 0.50 * wryW, -1, 1);
  let tearFilm = clamp(0.88 * tearfulW + 0.62 * vulnerableW + 0.30 * inPainW + 0.25 * anxiousW);

  let yaw = (-5.0 * guardedW - 4.0 * (isBluffing ? 1 : 0) - 3.4 * skepticalW + 2.6 * thinkingW) * (1 - 0.5 * tVal);
  let pitch = -5.5 * ashamedW - 4.0 * tearfulW - 3.6 * exhaustedW - 3.4 * inPainW - 3.2 * vulnerableW + 2.5 * wryW + 2.4 * skepticalW + 2.2 * surprisedW + (tVal > 0.65 ? 2.2 : -1.5 * guardedW);
  let roll = (puzzledW > 0.5 ? 6.4 : 0) + (opener === "deflect" ? 3.5 : 0) + 2.6 * relievedW + 3.4 * thinkingW - 3.2 * skepticalW - 2.6 * inPainW;
  let gazeBias = (ashamedW > 0.45 || isBluffing)
    ? [-0.34, -0.22]
    : skepticalW > 0.5 ? [0.22, -0.04]
      : puzzledW > 0.5 ? [0.05, 0.03]
        : thinkingW > 0.45 ? [0.28, -0.18] : [0, 0];

  if (hasExplicit) {
    const proto = blendPrototypes(explicitMix);
    if (proto) {
      ({ au1, au2, au4, au5, au6, au7, au9, au12, smirk, au14, au15, au17, au18, au20, au23, au26, au38, au43, yaw, pitch, roll } = proto);
      browAsym = proto.brow_asym;
      tearFilm = proto.tear_film;
      gazeBias = proto.gaze;
    }
  }

  const sc = (v, hi = 1.0) => clamp(v * intensity, 0, hi);
  const facs = {
    au1_inner_brow_raise: sc(au1),
    au2_outer_brow_raise: sc(au2),
    au4_brow_lowerer: sc(au4),
    au5_upper_lid_raiser: sc(au5),
    au6_cheek_raiser: sc(au6),
    au7_lid_tightener: sc(au7),
    au9_nose_wrinkler: sc(au9),
    au12_lip_corner_puller: sc(au12),
    au12_asymmetric_smirk: sc(smirk),
    au14_dimpler: sc(au14),
    au15_lip_corner_depressor: sc(au15),
    au17_chin_raiser: sc(au17),
    au18_lip_pucker: sc(au18),
    au20_lip_stretcher: sc(au20),
    au23_lip_tightener: sc(au23),
    au26_jaw_drop: sc(au26, 0.65),
    au38_nostril_dilator: sc(au38),
    au43_lid_droop: sc(au43, 0.85),
    brow_asymmetry: clamp(browAsym * intensity, -1, 1),
    tear_film: sc(tearFilm),
  };

  let gesture = turn.gesture || { kind: "none", intensity: 0, duration_ms: 0 };
  if (!turn.gesture) {
    if (chestPain || deepFear || emotion === "in_pain") gesture = { kind: "chest_touch", intensity: clamp(0.60 + 0.35 * (anxiousW + vulnerableW + inPainW)), duration_ms: 3400 };
    else if (isBluffing || opener === "deflect" || opener === "well" || emotion === "skeptical") gesture = { kind: "shrug", intensity: clamp(0.50 + 0.42 * p.bluff), duration_ms: 1700 };
    else if (jargonConfused || opener === "um" || opener === "echo" || emotion === "puzzled") gesture = { kind: "head_tilt_inquire", intensity: 0.75, duration_ms: 2200 };
  }

  const eyeContact = clamp(0.42 + 0.46 * tVal + 0.14 * p.openness - 0.28 * ashamedW - (isBluffing ? 0.22 : 0) - 0.12 * anxiousW - 0.15 * thinkingW, 0.18, 0.95);
  const micro = (p.bluff >= 0.5 && (turn.sensitive || deepFear) && wryW >= 0.25)
    ? { kind: "suppressed_worry", duration_ms: 280, intensity: clamp(0.48 + 0.42 * p.bluff) }
    : turn.judgemental ? { kind: "guarded_flinch", duration_ms: 240, intensity: 0.65 } : null;

  return {
    emotion,
    emotion_weights: weights,
    expression_intensity: +intensity.toFixed(2),
    blendshapes: {
      worry: clamp(0.78 * anxiousW + 0.85 * vulnerableW + 0.75 * inPainW + 0.42 * puzzledW - 0.35 * relievedW),
      warm_wry: clamp(0.85 * warmLaughW + 0.72 * wryW + 0.78 * relievedW),
    },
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
    facs,
    nonverbal: {
      eye_contact: eyeContact,
      gaze_bias: gazeBias,
      saccade_rate: 0.72 + 1.25 * anxiousW,
      blink_rate_per_min: Math.max(6, 13.5 + 15.0 * anxiousW + 8.0 * tearfulW + (isBluffing ? 5 : 0) - 4.0 * exhaustedW),
      breath_rate_per_min: Math.max(8, 12.5 + 9.0 * anxiousW + 5.0 * inPainW + (chestPain ? 3 : 0) - 1.5 * relievedW - 2.0 * exhaustedW),
      breath_depth: clamp(0.34 + 0.26 * anxiousW + 0.22 * inPainW + (opener === "sigh" ? 0.45 : 0)),
      head_pose: {
        yaw,
        pitch,
        roll,
        lean: clamp((tVal - 0.45) * 0.75 + 0.18 * p.openness - 0.22 * surprisedW - (turn.judgemental ? 0.30 : 0), -0.45, 0.55),
      },
      shoulder_tension: clamp(0.25 + 0.48 * anxiousW + 0.45 * inPainW + 0.40 * frustratedW + 0.28 * guardedW - 0.32 * relievedW - 0.22 * tVal),
      skin_flush: clamp(0.42 * anxiousW + 0.50 * ashamedW + 0.48 * tearfulW + 0.30 * frustratedW),
      skin_pallor: clamp((chestPain ? 0.38 : 0) + 0.45 * inPainW + 0.25 * vulnerableW),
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

// ---------------- WebGL2 3D Parametric Face Shaders: P = (alpha, beta, delta, gamma, R, t) ----------------
const VERT_SRC = `#version 300 es
precision highp float;

in vec2 aGrid;

uniform vec2 uLeftEye;
uniform vec2 uRightEye;
uniform vec2 uBrowArchL;
uniform vec2 uBrowArchR;
uniform vec2 uNoseTip;
uniform float uNoseBaseY;
uniform float uNoseHalfW;
uniform vec2 uMouthCenter;
uniform float uMouthHalfW;
uniform float uUpperLipH;
uniform float uLowerLipH;
uniform float uCrownY;
uniform float uChinY;
uniform float uNeckY;
uniform float uHeadHalfW;
uniform float uJawHalfW;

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

// 3DMM Parametric Controls: alpha (identity shape), delta (3D expression), R,t (3D pose)
uniform vec4 uAlpha;       // (faceWidth, jawStrength, noseProminence, cheekFullness)
uniform vec4 uHeadPose;    // yaw(deg), pitch(deg), roll(deg), lean(Z)
uniform vec2 uChairShift;
uniform float uBreath;
uniform float uShoulderTension;
uniform vec2 uShrugLR;
uniform float uChestGuard;
uniform vec2 uCamDrift;

uniform float uAu1;
uniform float uAu2;
uniform float uAu4;
uniform float uAu6;
uniform float uAu9;
uniform float uAu12;
uniform float uAu18;
uniform float uBrowAsym;
uniform float uMouthOpen;

out vec2 vCanon;
out vec2 vUvA;
out vec2 vUvB;
out float vHeadMask;
out float vFaceMask;
out float vTorsoMask;
out vec3 vNormal0;
out vec3 vNormal;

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

// Parametric 3D craniofacial surface Z(u, v; alpha, delta) — matches scripts/fit_3dmm.py!
vec2 evalFaceDepth(vec2 p, vec4 alpha, float applyDelta) {
  float cx = 0.5 * (uLeftEye.x + uRightEye.x);
  float ey = 0.5 * (uLeftEye.y + uRightEye.y);
  float hw = max(0.12, uHeadHalfW) * (1.0 + 0.10 * alpha.x);
  float jhw = max(0.095, uJawHalfW) * (1.0 + 0.12 * alpha.y);

  float faceCy = 0.5 * (uCrownY + uChinY);
  float faceHy = max(0.18, 0.5 * (uChinY - uCrownY));
  float jawT = clamp((p.y - ey) / max(0.05, uChinY - ey), 0.0, 1.0);
  float localHw = hw * (1.0 - 0.30 * jawT * sqrt(jawT)) + (jhw - hw * 0.78) * jawT;

  float rxN = (p.x - cx) / max(0.08, localHw);
  float ryN = (p.y - faceCy) / faceHy;
  float r2 = rxN * rxN + ryN * ryN;
  float headDome = sqrt(max(0.0, 1.0 - min(1.0, r2))) * 0.145;
  float faceMask = clamp(1.0 - clamp((r2 - 0.72) / 0.30, 0.0, 1.0), 0.0, 1.0);

  float browY = 0.5 * (uBrowArchL.y + uBrowArchR.y);
  float browRidge = 0.018 * (gauss(p, vec2(uLeftEye.x, browY), vec2(0.048, 0.018))
                           + gauss(p, vec2(uRightEye.x, browY), vec2(0.048, 0.018)));
  float eyeSocket = -0.020 * (gauss(p, uLeftEye, vec2(0.032, 0.020)) + gauss(p, uRightEye, vec2(0.032, 0.020)));
  float eyeball = 0.015 * (gauss(p, uLeftEye, vec2(0.016, 0.014)) + gauss(p, uRightEye, vec2(0.016, 0.014)));

  float noseScale = 1.0 + 0.18 * alpha.z;
  float noseBridge = 0.034 * noseScale * gauss(p, vec2(uNoseTip.x, 0.5 * (ey + uNoseTip.y)), vec2(uNoseHalfW * 0.62, max(0.03, (uNoseTip.y - ey) * 0.65)));
  float noseTip = 0.052 * noseScale * gauss(p, uNoseTip, vec2(uNoseHalfW * 0.72, 0.024));
  float alar = 0.018 * noseScale * (gauss(p, vec2(uNoseTip.x - uNoseHalfW * 0.85, uNoseBaseY - 0.006), vec2(0.016, 0.014))
                                  + gauss(p, vec2(uNoseTip.x + uNoseHalfW * 0.85, uNoseBaseY - 0.006), vec2(0.016, 0.014)));

  float cheekScale = 1.0 + 0.22 * alpha.w;
  float cheeks = 0.022 * cheekScale * (gauss(p, uLeftEye + vec2(-0.025, 0.075), vec2(0.055, 0.048))
                                     + gauss(p, uRightEye + vec2(0.025, 0.075), vec2(0.055, 0.048)));

  float upperLip = 0.016 * gauss(p, uMouthCenter + vec2(0.0, -uUpperLipH * 0.6), vec2(uMouthHalfW * 0.78, 0.012));
  float lowerLip = 0.018 * gauss(p, uMouthCenter + vec2(0.0, uLowerLipH * 0.65), vec2(uMouthHalfW * 0.72, 0.014));
  float lipGroove = -0.009 * gauss(p, uMouthCenter, vec2(uMouthHalfW * 0.90, 0.0045));
  float chinBoss = (0.024 + 0.008 * alpha.y) * gauss(p, vec2(uMouthCenter.x, uChinY - 0.025), vec2(0.045, 0.030));

  float z = headDome + browRidge + eyeSocket + eyeball + noseBridge + noseTip + alar
          + cheeks + upperLip + lowerLip + lipGroove + chinBoss;

  // 3D Expression Basis E_exp * delta: physical 3D volume change (cheeks bulge, brow ridge knits, lips protrude!)
  if (applyDelta > 0.5) {
    float cBulge = 0.015 * (0.75 * uAu6 + 0.45 * uAu12) * (gauss(p, uLeftEye + vec2(-0.014, 0.062), vec2(0.044, 0.034))
                                                         + gauss(p, uRightEye + vec2(0.014, 0.062), vec2(0.044, 0.034)));
    float glabPinch = -0.010 * uAu4 * gauss(p, vec2(cx, browY + 0.004), vec2(0.020, 0.022));
    float browBump = 0.009 * (uAu1 + 0.5 * uAu2) * (gauss(p, uBrowArchL, vec2(0.036, 0.018))
                                                  + gauss(p, uBrowArchR, vec2(0.036, 0.018)));
    float lipPout = 0.012 * uAu18 * gauss(p, uMouthCenter, vec2(uMouthHalfW * 0.85, 0.022));
    float painScrunch = 0.010 * uAu9 * (gauss(p, vec2(uNoseTip.x - uNoseHalfW, uNoseBaseY - 0.015), vec2(0.022, 0.022))
                                      + gauss(p, vec2(uNoseTip.x + uNoseHalfW, uNoseBaseY - 0.015), vec2(0.022, 0.022)));
    // Subtle 3D mandible recess on jaw open
    float mandOpen = -0.014 * uMouthOpen * smoothstep(uMouthCenter.y, uMouthCenter.y + 0.035, p.y)
                   * gauss(p, vec2(uMouthCenter.x, mix(uMouthCenter.y, uChinY, 0.5)), vec2(uMouthHalfW * 1.35, 0.065));
    z += cBulge + glabPinch + browBump + lipPout + painScrunch + mandOpen;
  }

  return vec2(z * clamp(faceMask + 0.15, 0.0, 1.0), faceMask);
}

mat3 rot3D(float yawRad, float pitchRad, float rollRad) {
  float cy = cos(yawRad), sy = sin(yawRad);
  float cp = cos(pitchRad), sp = sin(pitchRad);
  float cr = cos(rollRad), sr = sin(rollRad);
  mat3 ry = mat3(cy, 0.0, sy,  0.0, 1.0, 0.0,  -sy, 0.0, cy);
  mat3 rx = mat3(1.0, 0.0, 0.0,  0.0, cp, -sp,  0.0, sp, cp);
  mat3 rz = mat3(cr, -sr, 0.0,  sr, cr, 0.0,  0.0, 0.0, 1.0);
  return rz * ry * rx;
}

void main() {
  vec2 p = aGrid;
  vCanon = p;

  vUvA = p + corrOffset(p, uEyeLDeltaA, uEyeRDeltaA, uNoseDeltaA, uMouthDeltaA, uChinDeltaA);
  vUvB = p + corrOffset(p, uEyeLDeltaB, uEyeRDeltaB, uNoseDeltaB, uMouthDeltaB, uChinDeltaB);

  float edgePin = smoothstep(0.02, 0.16, p.x) * (1.0 - smoothstep(0.84, 0.98, p.x))
                * smoothstep(0.02, 0.10, p.y);

  // 1. Evaluate 3D parametric surface Z(u, v) and exact 3D surface normals (rest & deformed)
  float eps = 0.0045;
  vec2 zf0 = evalFaceDepth(p, vec4(0.0), 0.0);
  float z0x = evalFaceDepth(p + vec2(eps, 0.0), vec4(0.0), 0.0).x - evalFaceDepth(p - vec2(eps, 0.0), vec4(0.0), 0.0).x;
  float z0y = evalFaceDepth(p + vec2(0.0, eps), vec4(0.0), 0.0).x - evalFaceDepth(p - vec2(0.0, eps), vec4(0.0), 0.0).x;
  vec3 nRest = normalize(vec3(-z0x / (2.0 * eps), -(z0y / (2.0 * eps)) * 0.75, 1.0));

  vec2 zf1 = evalFaceDepth(p, uAlpha, 1.0);
  float z1x = evalFaceDepth(p + vec2(eps, 0.0), uAlpha, 1.0).x - evalFaceDepth(p - vec2(eps, 0.0), uAlpha, 1.0).x;
  float z1y = evalFaceDepth(p + vec2(0.0, eps), uAlpha, 1.0).x - evalFaceDepth(p - vec2(0.0, eps), uAlpha, 1.0).x;
  vec3 nDef = normalize(vec3(-z1x / (2.0 * eps), -(z1y / (2.0 * eps)) * 0.75, 1.0));

  float faceMask = zf1.y * edgePin;
  float hw = max(0.145, uHeadHalfW * 1.08);
  vec2 hc = (p - vec2(0.50, 0.36)) / vec2(hw, 0.255);
  float headMask = exp(-0.5 * dot(hc, hc) * 1.25) * edgePin;

  float bx = (p.x - 0.50) / 0.235;
  float bx2 = bx * bx;
  float bodyX = exp(-0.5 * bx2 * (1.0 + 0.35 * bx2));
  float torsoMask = smoothstep(0.58, 0.74, p.y) * bodyX * edgePin;
  float subjectMask = clamp(headMask + torsoMask * 0.90, 0.0, 1.0);

  vHeadMask = headMask;
  vFaceMask = faceMask;
  vTorsoMask = torsoMask;
  vNormal0 = nRest;

  // 2. 3D Identity Shape alpha lateral/jaw sculpting on the mesh
  vec2 disp = vec2(0.0);
  float cx = 0.5 * (uLeftEye.x + uRightEye.x);
  disp.x += (p.x - cx) * (0.085 * uAlpha.x * faceMask + 0.095 * uAlpha.y * smoothstep(uNoseBaseY, uChinY, p.y) * faceMask);

  // Subtle chair sway, breathing, shoulder shrug & protective chest guard
  disp += uChairShift * subjectMask;
  disp.y -= (0.0036 * uBreath + 0.0052 * uShoulderTension) * torsoMask;
  disp.x += (p.x - 0.50) * (0.0028 * uBreath) * torsoMask;
  disp.y -= 0.0012 * uBreath * headMask;

  float shL = gauss(p, vec2(0.34, 0.79), vec2(0.105, 0.13)) * torsoMask;
  float shR = gauss(p, vec2(0.66, 0.79), vec2(0.105, 0.13)) * torsoMask;
  disp.y -= 0.015 * uShrugLR.x * shL + 0.012 * uShrugLR.y * shR;
  disp.x += -0.004 * uShrugLR.x * shL + 0.004 * uShrugLR.y * shR;

  float guardZone = gauss(p, vec2(0.38, 0.84), vec2(0.115, 0.13)) * torsoMask;
  disp.x += 0.016 * uChestGuard * guardZone;
  disp.y -= 0.015 * uChestGuard * guardZone;

  // 3. True 3D Rigid Rotation R(yaw, pitch, roll) + Perspective Projection around 3D neck pivot!
  float yawRad = radians(clamp(uHeadPose.x, -16.0, 16.0)) * headMask;
  float pitchRad = radians(clamp(uHeadPose.y, -13.0, 13.0)) * headMask;
  float rollRad = radians(clamp(uHeadPose.z, -10.0, 10.0)) * (headMask * 0.90 + 0.10 * torsoMask);
  mat3 R = rot3D(yawRad, pitchRad, rollRad);

  // Rotate surface normals into live 3D camera frame for physically accurate 9-band SH relighting!
  vNormal = normalize(R * nDef);

  vec2 p2 = p + disp;
  vec3 pivot3 = vec3(0.50, uNeckY, -0.03);
  vec3 pos3 = vec3(p2.x, p2.y, zf1.x * headMask);
  // Convert to isotropic 3D space (aspect 4:3 -> scale y by 0.75 before 3D rotation, then restore)
  vec3 rel3 = vec3(pos3.x - pivot3.x, (pos3.y - pivot3.y) * 0.75, pos3.z - pivot3.z);
  vec3 rot3 = R * rel3;
  float zWorld = rot3.z + pivot3.z + 0.045 * clamp(uHeadPose.w, -0.5, 0.6) * subjectMask;

  // True 3D perspective camera projection (camDist = 2.6)
  float camDist = 2.60;
  float persp = camDist / max(1.2, camDist - zWorld);
  vec2 posed = vec2(pivot3.x + rot3.x * persp, pivot3.y + (rot3.y / 0.75) * persp);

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
in float vFaceMask;
in float vTorsoMask;
in vec3 vNormal0;
in vec3 vNormal;

uniform sampler2D uTexA;
uniform sampler2D uTexB;
uniform sampler2D uTalkTex;
uniform sampler2D uMouthTex;
uniform float uMorphBlend;
uniform float uHasTalkTex;
uniform float uHasMouthTex;
uniform vec3 uTalkMeta;
uniform vec3 uSHRest[9];
uniform vec3 uSHLive[9];
uniform int uRenderMode; // 0=photo, 1=clay 3DMM, 2=3D normals, 3=Analysis-by-Synthesis split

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

uniform vec2 uNoseTip;
uniform float uNoseBaseY;
uniform float uNoseHalfW;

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
uniform float uAu9;
uniform float uAu12;
uniform float uSmirk;
uniform float uAu14;
uniform float uAu15;
uniform float uAu17;
uniform float uAu18;
uniform float uAu20;
uniform float uAu23;
uniform float uAu38;
uniform float uAu43;
uniform float uBrowAsym;
uniform float uTearFilm;

uniform float uMouthOpen;
uniform float uMouthSpread;
uniform float uMouthPucker;
uniform float uFlush;
uniform float uPallor;
uniform vec4 uAging;

out vec4 outColor;

float sq(float x) { return x * x; }

vec3 evalSH(vec3 n, vec3 sh[9]) {
  vec3 r = sh[0] * 0.282095;
  r += sh[1] * (0.488603 * n.y);
  r += sh[2] * (0.488603 * n.z);
  r += sh[3] * (0.488603 * n.x);
  r += sh[4] * (1.092548 * n.x * n.y);
  r += sh[5] * (1.092548 * n.y * n.z);
  r += sh[6] * (0.315392 * (3.0 * n.z * n.z - 1.0));
  r += sh[7] * (1.092548 * n.x * n.z);
  r += sh[8] * (0.546274 * (n.x * n.x - n.y * n.y));
  return max(r, vec3(0.08));
}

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
  float closeAmt, float wideAmt, float tearGlint,
  inout vec2 uvShift, inout float lidShade, inout float catchlight
) {
  float cx = 0.5 * (xMin + xMax);
  float hw = 0.5 * abs(xMax - xMin) * 1.10;
  float nx = (p.x - cx) / max(0.001, hw);
  if (abs(nx) >= 1.14) return;

  float arch = max(0.0, 1.0 - nx * nx);
  // AU5 (wide surprise/alarm) gently elevates the upper lid fold; AU43/blink sweeps it downward!
  float wideLift = 0.0046 * wideAmt * arch * (1.0 - closeAmt);
  float yTopOpen = mix(ec.y + 0.0015, ulOpen - wideLift, arch);
  float yBotOpen = mix(ec.y + 0.0032, llOpen, arch);

  float lidSweep = clamp(closeAmt, 0.0, 1.0);
  float yTopCur = mix(yTopOpen, yBotOpen + 0.0008, lidSweep * 0.90);
  // AU6 (genuine smile/laugh) & AU7 (pain wince/squint) visibly lift the lower lid!
  float yBotCur = mix(yBotOpen, yTopOpen, lidSweep * 0.12 + 0.25 * uAu6 + 0.22 * uAu7);

  float hMask = 1.0 - smoothstep(0.76, 1.12, abs(nx));

  // Wide-eye upper-lid fold retraction (AU5)
  if (wideAmt > 0.04 && lidSweep < 0.25 && p.y >= yTopOpen - 0.012 && p.y <= yTopOpen + 0.006) {
    float wFold = exp(-sq((p.y - yTopOpen) / 0.0055)) * hMask * (1.0 - lidSweep);
    uvShift.y += 0.0038 * wideAmt * wFold;
  }

  // Upper-eyelid sweep for blink, heavy fatigue ptosis (AU43), or pain wince
  if (lidSweep > 0.015 && p.y >= yTopOpen - 0.004 && p.y <= yTopCur + 0.003) {
    float span = max(0.002, yTopCur - (yTopOpen - 0.012));
    float tLid = clamp((p.y - (yTopOpen - 0.012)) / span, 0.0, 1.0);
    float srcY = mix(yTopOpen - 0.014, yTopOpen - 0.003, tLid);
    float cover = (1.0 - smoothstep(yTopCur - 0.0018, yTopCur + 0.0022, p.y)) * hMask;
    uvShift.y += (srcY - p.y) * cover;

    float lashCrease = exp(-sq((p.y - yTopCur) / 0.0024)) * hMask * lidSweep;
    float orbitalFold = exp(-sq((p.y - (yTopOpen - 0.002)) / 0.003)) * hMask * lidSweep;
    lidShade += (0.44 * lashCrease + 0.12 * orbitalFold);
  }

  // Open eye interior: iris saccade + corneal catchlight + emotional wet tear meniscus
  if (p.y > yTopCur && p.y < yBotCur) {
    float openMask = smoothstep(0.0, 0.0026, p.y - yTopCur)
                   * smoothstep(0.0, 0.0026, yBotCur - p.y)
                   * hMask;
    uvShift -= uGaze * vec2(0.0062, 0.0040) * openMask;

    vec2 irisPos = ec + uGaze * vec2(0.0056, 0.0036);
    vec2 specPos = irisPos + vec2(-uIrisR * 0.30, -uIrisR * 0.26);
    float dSpec = length((p - specPos) / vec2(1.0, 1.25));
    float spec = exp(-sq(dSpec / max(0.0005, uIrisR * 0.21))) * openMask * (1.0 - lidSweep * 0.85);

    float meniscus = exp(-sq((p.y - (yBotCur - 0.0016)) / 0.0016))
                   * (1.0 - smoothstep(0.08, 0.72, abs(nx))) * tearGlint * (1.0 - lidSweep * 0.7);
    float tearSheen = openMask * tearGlint * 0.045 * (1.0 - lidSweep);

    catchlight = max(catchlight, spec * (0.18 + 0.08 * wideAmt) + meniscus * 0.20 + tearSheen);
  }
}

void main() {
  vec2 p = vCanon;
  vec2 uvShift = vec2(0.0);
  float lidShade = 0.0;
  float catchlight = 0.0;

  // ---------------- 1. Asymmetric Supraorbital Brow Articulation (Eyes 100% Protected!) ----------------
  float eyeTopY = min(uLeftEyeBounds.z, uRightEyeBounds.z);
  float browShield = 1.0 - smoothstep(eyeTopY - 0.014, eyeTopY - 0.002, p.y);

  // Independent left/right arch & knit driven by uBrowAsym (-1 = left brow arched, +1 = right brow arched)
  float au2L = clamp(uAu2 + 0.78 * max(0.0, -uBrowAsym) - 0.25 * max(0.0, uBrowAsym), 0.0, 1.35);
  float au2R = clamp(uAu2 + 0.78 * max(0.0, uBrowAsym) - 0.25 * max(0.0, -uBrowAsym), 0.0, 1.35);
  float au4L = clamp(uAu4 + 0.32 * max(0.0, uBrowAsym) - 0.35 * max(0.0, -uBrowAsym), 0.0, 1.25);
  float au4R = clamp(uAu4 + 0.32 * max(0.0, -uBrowAsym) - 0.35 * max(0.0, uBrowAsym), 0.0, 1.25);

  if (browShield > 0.005) {
    float wBiL = gauss(p, uBrowInnerL, vec2(0.030, 0.019)) * browShield;
    float wBiR = gauss(p, uBrowInnerR, vec2(0.030, 0.019)) * browShield;
    float wBoL = (gauss(p, uBrowArchL, vec2(0.034, 0.018)) + 0.65 * gauss(p, uBrowOuterL, vec2(0.028, 0.017))) * browShield;
    float wBoR = (gauss(p, uBrowArchR, vec2(0.034, 0.018)) + 0.65 * gauss(p, uBrowOuterR, vec2(0.028, 0.017))) * browShield;

    uvShift.y += 0.0092 * uAu1 * (wBiL + wBiR) + 0.0085 * (au2L * wBoL + au2R * wBoR);
    uvShift.y -= 0.0064 * (au4L * (wBiL + 0.35 * wBoL) + au4R * (wBiR + 0.35 * wBoR));
    uvShift.x -= 0.0050 * (au4L * wBiL - au4R * wBiR);
  }

  // ---------------- 2. Zygomatic Cheek Lift, Paranasal Pain Wince (AU9) & Nostril Flare (AU38) ----------------
  float eyeBotY = max(uLeftEyeBounds.w, uRightEyeBounds.w);
  float cheekShield = smoothstep(eyeBotY + 0.003, eyeBotY + 0.017, p.y);
  if (uAu6 > 0.02 && cheekShield > 0.01) {
    float cL = gauss(p, uLeftEye + vec2(-0.008, 0.052), vec2(0.044, 0.036)) * cheekShield;
    float cR = gauss(p, uRightEye + vec2(0.008, 0.052), vec2(0.044, 0.036)) * cheekShield;
    uvShift.y += 0.0058 * uAu6 * (cL + cR);
  }

  // AU9 nose wrinkle / levator labii lift (signature of acute pain wince & discomfort)
  if (uAu9 > 0.02) {
    float pnL = gauss(p, vec2(uNoseTip.x - uNoseHalfW * 1.15, uNoseBaseY - 0.010), vec2(0.024, 0.026));
    float pnR = gauss(p, vec2(uNoseTip.x + uNoseHalfW * 1.15, uNoseBaseY - 0.010), vec2(0.024, 0.026));
    uvShift.y += 0.0062 * uAu9 * (pnL + pnR);
  }

  // AU38 nostril alar flare (breathlessness, pain, frustration)
  if (uAu38 > 0.02) {
    float alarL = gauss(p, vec2(uNoseTip.x - uNoseHalfW * 0.92, uNoseBaseY - 0.004), vec2(0.016, 0.015));
    float alarR = gauss(p, vec2(uNoseTip.x + uNoseHalfW * 0.92, uNoseBaseY - 0.004), vec2(0.016, 0.015));
    uvShift.x += 0.0042 * uAu38 * (alarL - alarR);
  }

  // ---------------- 3. Per-Pixel Mouth & Chin Expression (Smile, Smirk, Sad, Pain Grimace, Purse) ----------------
  float speechRelax = 1.0 - 0.68 * clamp(uMouthOpen * 1.8, 0.0, 1.0);
  float effSpread = clamp(uMouthSpread + 0.34 * uAu20, 0.0, 0.85);
  float effPucker = clamp(uMouthPucker + 0.42 * uAu18, 0.0, 0.85);
  float effMW = uMouthHalfW * (1.0 + 0.085 * effSpread - 0.105 * effPucker);

  vec2 mCornerL = uMouthCenter + vec2(-uMouthHalfW, 0.0);
  vec2 mCornerR = uMouthCenter + vec2(uMouthHalfW, 0.0);
  float wCL = gauss(p, mCornerL, vec2(0.030, 0.025));
  float wCR = gauss(p, mCornerR, vec2(0.030, 0.025));

  float liftL = (0.0082 * uAu12 + 0.0085 * uSmirk - 0.0064 * uAu15 - 0.0022 * uAu20) * speechRelax;
  float liftR = (0.0082 * uAu12 + 0.0014 * uSmirk - 0.0064 * uAu15 - 0.0022 * uAu20) * speechRelax;
  float pullOutL = (0.0056 * uAu12 + 0.0062 * uSmirk + 0.0065 * uAu20 - 0.0042 * uAu18) * speechRelax;
  float pullOutR = (0.0056 * uAu12 + 0.0010 * uSmirk + 0.0065 * uAu20 - 0.0042 * uAu18) * speechRelax;

  uvShift.y += liftL * wCL + liftR * wCR;
  uvShift.x += pullOutL * wCL - pullOutR * wCR;

  // Mentalis chin boss lift (AU17 — holding back tears, frustration, guarded bluff)
  if (uAu17 > 0.03 && uMouthOpen < 0.12) {
    float wChinBoss = gauss(p, vec2(uMouthCenter.x, mix(uMouthCenter.y, uChinY, 0.48)), vec2(0.036, 0.024));
    uvShift.y += 0.0050 * uAu17 * wChinBoss * (1.0 - uMouthOpen * 6.0);
  }

  float widthRatio = effMW / max(0.01, uMouthHalfW);
  float wMouthBand = gauss(p, uMouthCenter, vec2(uMouthHalfW * 1.35, 0.032));
  uvShift.x += (p.x - uMouthCenter.x) * (1.0 / widthRatio - 1.0) * wMouthBand * 0.68;
  if (uAu23 > 0.02 && uMouthOpen < 0.05) {
    float wLipPress = gauss(p, uMouthCenter, vec2(uMouthHalfW * 0.96, 0.018));
    uvShift.y -= (p.y - uMouthCenter.y) * 0.28 * uAu23 * wLipPress;
  }

  // ---------------- 4. Eyelids, Blink, Wide-Eyed & Fatigue Ptosis ----------------
  float closeAmt = clamp(uBlink + 0.48 * uAu43 + 0.22 * uAu7 - 0.18 * uAu5, 0.0, 1.0);
  float wideAmt = clamp(uAu5 * (1.0 - 0.7 * uAu43), 0.0, 1.0);
  float tearGlint = clamp(uTearFilm + 0.40 * uAu1 + 0.25 * uFlush, 0.0, 1.0);

  evalEye(
    p, uLeftEye,
    min(uLeftEyeBounds.x, uLeftEyeBounds.y), max(uLeftEyeBounds.x, uLeftEyeBounds.y),
    uLeftEyeBounds.z, uLeftEyeBounds.w,
    closeAmt, wideAmt, tearGlint, uvShift, lidShade, catchlight
  );
  evalEye(
    p, uRightEye,
    min(uRightEyeBounds.x, uRightEyeBounds.y), max(uRightEyeBounds.x, uRightEyeBounds.y),
    uRightEyeBounds.z, uRightEyeBounds.w,
    closeAmt, wideAmt, tearGlint, uvShift, lidShade, catchlight
  );

  // ---------------- 5. Anatomically Grounded Speech & Non-Speech Mouth Parting ----------------
  float mNx = (p.x - uMouthCenter.x) / max(0.001, effMW);
  vec3 col;

  if (uHasTalkTex > 0.5 && uMorphBlend <= 0.01) {
    float openAmt = clamp(uMouthOpen, 0.0, 0.85);
    vec2 closedUv = vUvA + uvShift;
    vec2 talkUv = vUvA + uvShift;

    float refOpen = 0.58;
    float frac = clamp(openAmt / refOpen, 0.0, 1.18);
    float upperLiftRef = uTalkMeta.x;
    float lowerDropRef = uTalkMeta.y;

    float mandX = exp(-0.5 * sq((p.x - uMouthCenter.x) / (effMW * 1.45)));
    float mandY = smoothstep(uMouthCenter.y - 0.005, uMouthCenter.y + 0.016, p.y)
                * (1.0 - smoothstep(uChinY - 0.032, uChinY + 0.018, p.y));
    float mandMask = mandX * mandY;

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
    float openAmt = clamp(uMouthOpen, 0.0, 0.80);
    float oralMix = 0.0;
    vec3 oralCol = vec3(0.0);
    float lowerLipSpec = 0.0;

    float cornerCurve = -0.5 * (liftL * (1.0 - clamp(mNx + 1.0, 0.0, 2.0) * 0.5)
                              + liftR * clamp(mNx + 1.0, 0.0, 2.0) * 0.5) * max(0.0, mNx * mNx);
    float seamY = uMouthCenter.y + cornerCurve;

    if (openAmt > 0.005) {
      float archBase = max(0.0, 1.0 - mNx * mNx);
      float lipArch = archBase * sqrt(archBase);

      float topGap = 0.0072 * openAmt * lipArch;
      float botGap = 0.0275 * openAmt * lipArch;

      float yTopInner = seamY - topGap;
      float yBotInner = seamY + botGap;

      if (abs(mNx) < 1.02 && p.y > yTopInner && p.y < yBotInner && (topGap + botGap) > 0.0005) {
        float skullDy = p.y - (seamY - topGap * 0.45);
        float fixedOralSpan = 0.029;
        float vSkull = clamp(skullDy / fixedOralSpan, 0.0, 1.0);
        float vRel = (p.y - yTopInner) / max(0.0005, yBotInner - yTopInner);
        float atlasV = mix(vSkull, 0.88, smoothstep(0.65, 1.0, vRel) * 0.45);

        if (uHasMouthTex > 0.5) {
          vec2 mUv = vec2(0.5 + mNx * 0.46, clamp(atlasV, 0.03, 0.97));
          oralCol = texture(uMouthTex, mUv).rgb;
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
        if (p.y <= yTopInner && abs(mNx) < 1.18) {
          float dUp = yTopInner - p.y;
          float upFalloff = exp(-sq(dUp / max(0.008, uUpperLipH * 1.15)));
          uvShift.y += topGap * upFalloff;
        } else if (p.y >= yBotInner) {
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

  // ---------------- 6. Physically-Based Dermal Crease & Expression Micro-Shading ----------------
  col *= (1.0 - lidShade);
  col += vec3(0.96, 0.98, 1.0) * catchlight;

  // Twin vertical glabellar "11" frown creases (AU4 — puzzled, in_pain, frustrated)
  if (uAu4 > 0.06) {
    vec2 glab = vec2(0.5 * (uLeftEye.x + uRightEye.x), 0.5 * (uLeftEye.y + uRightEye.y) - 0.028);
    float creaseL = exp(-sq((p.x - (glab.x - 0.011)) / 0.0042)) * exp(-sq((p.y - glab.y) / 0.022));
    float creaseR = exp(-sq((p.x - (glab.x + 0.011)) / 0.0042)) * exp(-sq((p.y - glab.y) / 0.022));
    float glabAO = exp(-sq((p.x - glab.x) / 0.018)) * exp(-sq((p.y - glab.y) / 0.024));
    col *= (1.0 - (0.095 * (creaseL + creaseR) + 0.045 * glabAO) * uAu4);
  }

  // Horizontal forehead creases above raised brow(s) (AU1 + AU2 — surprised, anxious, skeptical, tearful)
  float fhLift = max(uAu1, 0.65 * max(au2L, au2R));
  if (fhLift > 0.14) {
    vec2 fhC = vec2(0.5 * (uLeftEye.x + uRightEye.x), uBrowInnerL.y - 0.042);
    float fhSideW = mix(1.0, (p.x < fhC.x ? clamp(au2L, 0.2, 1.2) : clamp(au2R, 0.2, 1.2)), clamp(abs(uBrowAsym), 0.0, 1.0));
    float fhZone = exp(-sq((p.x - fhC.x) / 0.072)) * exp(-sq((p.y - fhC.y) / 0.024)) * fhSideW;
    float fhWave = max(0.0, sin((p.y - fhC.y) * 330.0));
    col *= (1.0 - 0.036 * fhLift * fhZone * fhWave);
  }

  // Outer-canthus crow's-feet & orbital squeeze shadow (AU6 + AU7 — genuine laugh/relieved & pain wince!)
  float crowsAmt = clamp(uAu6 + 0.55 * uAu7, 0.0, 1.1);
  if (crowsAmt > 0.18) {
    vec2 cfL = vec2(min(uLeftEyeBounds.x, uLeftEyeBounds.y) - 0.012, uLeftEye.y + 0.004);
    vec2 cfR = vec2(max(uRightEyeBounds.x, uRightEyeBounds.y) + 0.012, uRightEye.y + 0.004);
    float zL = gauss(p, cfL, vec2(0.018, 0.014));
    float zR = gauss(p, cfR, vec2(0.018, 0.014));
    float fan = 0.5 + 0.5 * sin((p.y - uLeftEye.y) * 420.0);
    col *= (1.0 - 0.055 * crowsAmt * (zL + zR) * fan);
  }

  // Paranasal bunny-line shadow (AU9 — pain wince)
  if (uAu9 > 0.08) {
    float bnL = gauss(p, vec2(uNoseTip.x - uNoseHalfW * 0.95, uNoseBaseY - 0.022), vec2(0.012, 0.020));
    float bnR = gauss(p, vec2(uNoseTip.x + uNoseHalfW * 0.95, uNoseBaseY - 0.022), vec2(0.012, 0.020));
    col *= (1.0 - 0.085 * uAu9 * (bnL + bnR));
  }

  // Smile / Wry / Pain Nasolabial sculpting + cheek apple highlight
  float smileL = clamp(uAu12 + uSmirk, 0.0, 1.1) * speechRelax;
  float smileR = clamp(uAu12 + 0.22 * uSmirk, 0.0, 1.1) * speechRelax;
  if (smileL > 0.05 || uAu6 > 0.05 || uAu9 > 0.08) {
    float appleL = gauss(p, uLeftEye + vec2(-0.012, 0.058), vec2(0.036, 0.026));
    float appleR = gauss(p, uRightEye + vec2(0.012, 0.058), vec2(0.036, 0.026));
    col *= 1.0 + 0.034 * (smileL * appleL + smileR * appleR + 0.42 * uAu6 * (appleL + appleR));

    vec2 nlfL = uMouthCenter + vec2(-effMW * 1.16, -0.016);
    vec2 nlfR = uMouthCenter + vec2(effMW * 1.16, -0.016);
    float foldL = gauss(p, nlfL, vec2(0.012, 0.032));
    float foldR = gauss(p, nlfR, vec2(0.012, 0.032));
    col *= 1.0 - 0.062 * ((smileL + 0.65 * uAu9) * foldL + (smileR + 0.65 * uAu9) * foldR);
  }

  // Marionette sadness corner shadow (AU15) & mentalis chin dimpling (AU17 — tearful / vulnerable)
  if (uAu15 > 0.10 || uAu17 > 0.15) {
    float sadL = gauss(p, mCornerL + vec2(-0.004, 0.014), vec2(0.012, 0.016));
    float sadR = gauss(p, mCornerR + vec2(0.004, 0.014), vec2(0.012, 0.016));
    float chinShadow = gauss(p, vec2(uMouthCenter.x, mix(uMouthCenter.y, uChinY, 0.36)), vec2(0.034, 0.010));
    col *= (1.0 - 0.065 * uAu15 * (sadL + sadR) - 0.055 * uAu17 * chinShadow);
  }

  // Exhaustion under-eye shadow emphasis (AU43)
  if (uAu43 > 0.15) {
    float ueL = gauss(p, uLeftEye + vec2(0.0, 0.026), vec2(0.030, 0.012));
    float ueR = gauss(p, uRightEye + vec2(0.0, 0.026), vec2(0.030, 0.012));
    col *= (1.0 - 0.075 * uAu43 * (ueL + ueR));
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
  col += vec3(0.042, -0.009, -0.011) * uFlush * malar;

  if (uPallor > 0.02) {
    float luma = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(col, vec3(luma * 1.01, luma * 1.02, luma * 1.03), 0.20 * uPallor * vHeadMask);
  }

  // ---------------- 7. Physically-Based 9-Band Spherical Harmonics Relighting & 3DMM Render Modes ----------------
  vec3 n0 = normalize(vNormal0);
  vec3 nLive = normalize(vNormal);
  vec3 shRest = evalSH(n0, uSHRest);
  vec3 shLive = evalSH(nLive, uSHLive);
  vec3 shRatio = clamp(shLive / max(shRest, vec3(0.22)), vec3(0.52), vec3(1.52));
  // Apply physical SH relighting ratio cleanly across the 3D face/head surface!
  col *= mix(vec3(1.0), shRatio, clamp(vFaceMask * 0.92 + vHeadMask * 0.18, 0.0, 1.0));

  float vig = 1.0 - smoothstep(0.38, 1.15, length((p - vec2(0.5, 0.48)) * vec2(1.0, 0.9)));
  col *= mix(0.92, 1.01, vig);

  if (uRenderMode == 1) {
    // 3DMM Matte Clay geometry view shaded purely by 9-band Spherical Harmonics SH(n, gamma)
    vec3 clay = vec3(0.76, 0.74, 0.72) * clamp(shLive * 0.85, vec3(0.08), vec3(1.45));
    col = mix(col * 0.25 + vec3(0.06, 0.09, 0.14), clay, smoothstep(0.04, 0.35, vFaceMask));
  } else if (uRenderMode == 2) {
    // RGB 3D Surface Normal Map view
    vec3 nVis = nLive * 0.5 + 0.5;
    col = mix(col * 0.25 + vec3(0.05, 0.07, 0.12), nVis, smoothstep(0.04, 0.35, vFaceMask));
  } else if (uRenderMode == 3) {
    // Analysis-by-Synthesis Split Screen (Left: Photorealistic | Right: Fitted 3DMM Clay + SH)
    vec3 clay = vec3(0.78, 0.75, 0.72) * clamp(shLive * 0.86, vec3(0.08), vec3(1.45));
    float splitMask = smoothstep(0.498, 0.502, p.x);
    vec3 rightCol = mix(col * 0.45, clay, smoothstep(0.05, 0.35, vFaceMask));
    col = mix(col, rightCol, splitMask);
    float seamLine = exp(-sq((p.x - 0.50) / 0.0022));
    col = mix(col, vec3(0.18, 0.90, 0.71), seamLine * 0.85);
  }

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
    this.expressionIntensity = clamp(options.expressionIntensity ?? 1.0, 0.2, 1.8);
    this.facsOverrides = null;
    this.shapeParams = { width: 0, jaw: 0, nose: 0, cheeks: 0 };
    this.lightingPreset = "fitted";
    this.customSH = null;
    this.pose3DOverride = null;
    this.renderMode = 0; // 0=photo, 1=clay, 2=normals, 3=split
    this.engineMode = options.engine || "3d"; // "3d" (Real 3D ARKit-52 + 15-Viseme GLB) | "photo" (2D/3DMM)
    this.explicitModel3D = options.model3d || null;
    this.renderer3d = null;
    this.visemeTimeline = [];
    this.visemeStartAt = 0;
    this.visemeOverride = null;
    // Live transcript -> viseme units, advanced by the audio that is actually playing (see _streamVisemes).
    this.speech = { units: [], pos: 0, pending: "", rate: 1, silentMs: 1e4, armed: false, lastT: 0 };
    this.state = options.initialState || computeClientAvatarState(this.persona, { trust: options.trust });

    this.cur = {
      au1: 0, au2: 0, au4: 0, au5: 0, au6: 0, au7: 0, au9: 0,
      au12: 0, smirk: 0, au14: 0, au15: 0, au17: 0, au18: 0,
      au20: 0, au23: 0, au26: 0, au38: 0, au43: 0, browAsym: 0, tearFilm: 0,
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
      microDuration: 280,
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
    if (options.showBadge === false) this.badge.style.display = "none";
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
    if (this.engineMode === "3d") {
      try {
        this.renderer3d = new Real3DAvatarRenderer(this.mount, { width: w, height: h, realism: options.realism });
        this.canvas = this.renderer3d.canvas;
        this.canvas.setAttribute("role", "img");
        this.canvas.setAttribute("aria-label", `${this.identity.name}, ${this.identity.age}-year-old 3D patient video call`);
        this.mount.replaceChildren(this.canvas, this.badge);
      } catch (err) {
        console.warn("PatientAvatar 3D init failed, falling back to 2D/3DMM:", err);
        this.engineMode = "photo";
      }
    }
    if (this.engineMode !== "3d") {
      try {
        this._initGL();
      } catch (err) {
        console.error("PatientAvatar WebGL init error:", err);
        this.gl = null;
        this.ctx2d = this.canvas.getContext("2d");
      }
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

    const N = 96;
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
      const baseName = info.name.replace(/\[0\]$/, "");
      this.u[baseName] = gl.getUniformLocation(prog, info.name);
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
    if (this.engineMode === "3d" && this.renderer3d) {
      try {
        const modelId = this.explicitModel3D || (await pickModel3D(this.identity));
        await this.renderer3d.loadModel(modelId);
      } catch (err) {
        console.warn("PatientAvatar: 3D GLB load failed, falling back to photo mode:", err);
        this.engineMode = "photo";
        this._switchToPhotoCanvas();
      }
    }
    if (this.engineMode !== "3d") {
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
    }
    this._applyTargetInstant();
    if (!this._raf) this._loop();
    return this;
  }

  _switchToPhotoCanvas() {
    const w = this.options.width || 896;
    const h = this.options.height || 672;
    this.canvas = document.createElement("canvas");
    this.canvas.width = w;
    this.canvas.height = h;
    this.canvas.className = "vip-avatar-canvas";
    this.canvas.style.cssText = "width:100%;height:100%;display:block;object-fit:cover;background:#1b2436;";
    this.mount.replaceChildren(this.canvas, this.badge);
    this.textures = new Map();
    try { this._initGL(); } catch { this.gl = null; this.ctx2d = this.canvas.getContext("2d"); }
  }

  /** Switch live between 3D ARKit-52 GLB models ("avaturn" | "avatarsdk" | "brunette") or "photo" mode. */
  async setAvatarModel(modelId = "avaturn") {
    if (modelId === "photo") {
      this.engineMode = "photo";
      this.explicitModel3D = null;
      if (!this.gl) this._switchToPhotoCanvas();
      this.manifest = await loadManifest(this.manifestUrl);
      if (this.manifest.mouth_interior_url) {
        const mImg = await loadImage(this.manifest.mouth_interior_url);
        this._uploadTex("__mouth__", mImg);
      }
      await this._ensurePortraitsLoaded();
      this._emit();
      return this;
    }
    this.engineMode = "3d";
    this.explicitModel3D = modelId;
    if (!this.renderer3d) {
      this.renderer3d = new Real3DAvatarRenderer(this.mount, {
        width: this.options.width || 896,
        height: this.options.height || 672,
        realism: this.options.realism,
      });
    }
    this.canvas = this.renderer3d.canvas;
    this.mount.replaceChildren(this.canvas, this.badge);
    await this.renderer3d.loadModel(modelId);
    this._emit();
    return this;
  }

  /** Photoreal 3D pipeline (IBL skin, procedural ageing, webcam look) on/off; on by default. */
  setRealism(on = true) {
    this.options.realism = !!on;
    if (this.renderer3d) this.renderer3d.setRealism(!!on);
    this._emit();
    return this;
  }

  /** Pin specific Oculus viseme weights (e.g. `{ viseme_TH: 1.0 }` or `{ viseme_FF: 1.0 }`), or `null` to clear. */
  setVisemeOverride(visemes = null) {
    this.visemeOverride = visemes;
    if (this.renderer3d) this.renderer3d.visemeOverride = visemes;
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
    this.cur.au9 = f.au9_nose_wrinkler || 0;
    this.cur.au12 = f.au12_lip_corner_puller || 0;
    this.cur.smirk = f.au12_asymmetric_smirk || 0;
    this.cur.au14 = f.au14_dimpler || 0;
    this.cur.au15 = f.au15_lip_corner_depressor || 0;
    this.cur.au17 = f.au17_chin_raiser || 0;
    this.cur.au18 = f.au18_lip_pucker || 0;
    this.cur.au20 = f.au20_lip_stretcher || 0;
    this.cur.au23 = f.au23_lip_tightener || 0;
    this.cur.au26 = f.au26_jaw_drop || 0;
    this.cur.au38 = f.au38_nostril_dilator || 0;
    this.cur.au43 = f.au43_lid_droop || 0;
    this.cur.browAsym = f.brow_asymmetry || 0;
    this.cur.tearFilm = f.tear_film || 0;
    this.cur.yaw = hp.yaw || 0;
    this.cur.pitch = hp.pitch || 0;
    this.cur.roll = hp.roll || 0;
    this.cur.lean = hp.lean || 0;
    this.cur.shoulderTension = nv.shoulder_tension ?? 0.3;
    this.cur.flush = nv.skin_flush || 0;
    this.cur.pallor = nv.skin_pallor || 0;
  }

  getAvailableExpressions() {
    return Object.entries(EXPRESSION_PROTOTYPES).map(([id, p]) => ({ id, label: p.label }));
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
    const nextModel = identity.avatar_model ?? identity.avatarModel;
    if (nextModel !== undefined) {
      this.identity.avatar_model = nextModel || undefined;
      this.explicitModel3D = null;
    }
    this.canvas.setAttribute("aria-label", `${this.identity.name}, ${this.identity.age}-year-old patient video call`);
    if (this.engineMode === "3d" && this.renderer3d && !this.explicitModel3D) {
      const targetModel = await pickModel3D(this.identity);
      if (this.renderer3d.currentModelId !== targetModel) {
        await this.renderer3d.loadModel(targetModel);
      }
      this.renderer3d.setIdentity(this.identity);
    } else if (this.engineMode !== "3d") {
      await this._ensurePortraitsLoaded();
    }
    this._emit();
    return this;
  }

  setPersona(persona, resetTrust = true) {
    const next = typeof persona === "string"
      ? (PERSONA_PRESETS[persona] || PERSONA_PRESETS.downplayer)
      : { ...this.persona, ...(persona || {}) };
    this.persona = next;
    const trust = resetTrust ? next.trust_start : this.state?.trust;
    this.state = computeClientAvatarState(this.persona, { trust }, { expressionIntensity: this.expressionIntensity });
    this._emit();
    return this;
  }

  /** Set a single named expression or a multi-emotion blend object (e.g. `{ in_pain: 0.7, wry_deflecting: 0.4 }`). */
  setExpression(nameOrMix, { intensity = this.expressionIntensity, impulses = true } = {}) {
    this.expressionIntensity = clamp(intensity, 0.2, 1.8);
    if (typeof nameOrMix === "string") {
      return this.update({ emotion: nameOrMix, expressionIntensity: this.expressionIntensity }, { impulses });
    }
    return this.update({ emotion: "auto", emotionMix: nameOrMix || {}, expressionIntensity: this.expressionIntensity }, { impulses });
  }

  blendExpressions(mix, options = {}) {
    return this.setExpression(mix, options);
  }

  setExpressionIntensity(scale = 1.0) {
    this.expressionIntensity = clamp(scale, 0.2, 1.8);
    return this;
  }

  /** Directly override individual FACS muscles & head pose (pass `null` to clear overrides). */
  setFacsOverride(overrides = null) {
    this.facsOverrides = overrides ? { ...(this.facsOverrides || {}), ...overrides } : null;
    this._emit();
    return this;
  }

  /** Set 3DMM Identity Shape parameters `alpha` ({ width, jaw, nose, cheeks } in [-1.5, +1.5]). */
  setShapeParams(alpha = {}) {
    this.shapeParams = {
      width: clamp(alpha.width ?? this.shapeParams.width, -1.5, 1.5),
      jaw: clamp(alpha.jaw ?? this.shapeParams.jaw, -1.5, 1.5),
      nose: clamp(alpha.nose ?? this.shapeParams.nose, -1.5, 1.5),
      cheeks: clamp(alpha.cheeks ?? this.shapeParams.cheeks, -1.5, 1.5),
    };
    this._emit();
    return this;
  }

  /** Set 9-band Spherical Harmonics illumination `gamma` by preset name or `{ azimuth, elevation }`. */
  setLightingSH(presetOrAngles = "fitted") {
    if (typeof presetOrAngles === "string") {
      this.lightingPreset = presetOrAngles;
      this.customSH = SH_LIGHT_PRESETS[presetOrAngles] || null;
      if (this.renderer3d) this.renderer3d.setLightingPreset(presetOrAngles);
    } else if (presetOrAngles && typeof presetOrAngles === "object") {
      this.lightingPreset = "custom";
      this.customSH = buildDirectionalSH(
        presetOrAngles.azimuth ?? -38,
        presetOrAngles.elevation ?? 22,
        presetOrAngles.keyRGB || [1.22, 1.16, 1.08],
        presetOrAngles.ambRGB || [0.46, 0.48, 0.52]
      );
      if (this.renderer3d) this.renderer3d.setLightingAngles(presetOrAngles.azimuth ?? -38, presetOrAngles.elevation ?? 22, true);
    }
    this._emit();
    return this;
  }

  /** Set direct 3D rigid pose `R, t` ({ yaw, pitch, roll, lean }) or pass `null` to resume automatic pose. */
  setPose3D(pose = null) {
    this.pose3DOverride = pose ? { ...(this.pose3DOverride || {}), ...pose } : null;
    this._emit();
    return this;
  }

  /** Switch 3DMM visualization mode: "photo" | "clay" | "normals" | "split". */
  setRenderMode(mode = "photo") {
    const map = { photo: 0, clay: 1, normals: 2, split: 3 };
    this.renderMode = map[mode] ?? 0;
    if (this.renderer3d) this.renderer3d.setRenderMode(mode);
    this._emit();
    return this;
  }

  /** Flash a brief Ekman micro-expression ("suppressed_worry" | "pain_twinge" | "skeptical_flash" | "guarded_flinch" | "wry_flicker"). */
  flashMicroExpression(kind = "suppressed_worry", intensity = 0.80, durationMs = 320) {
    this.clock.microKind = kind;
    this.clock.microPeak = clamp(intensity, 0.2, 1.0);
    this.clock.microDuration = Math.max(120, durationMs);
    this.clock.microUntil = performance.now() + this.clock.microDuration;
    return this;
  }

  applyServerSpec(specOrState) {
    if (!specOrState) return this;
    if (specOrState.identity && specOrState.state) {
      const nid = specOrState.identity;
      if (nid.age !== this.identity.age || nid.gender !== this.identity.gender || nid.name !== this.identity.name) {
        this.setIdentity(nid).catch(() => {}); // new patient: swap 3D head / face before overwriting identity
      }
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
    if (turnOrState.expressionIntensity != null || turnOrState.expression_intensity != null) {
      this.expressionIntensity = clamp(turnOrState.expressionIntensity ?? turnOrState.expression_intensity, 0.2, 1.8);
    }
    const trustPart = {
      trust: turnOrState.trust ?? this.state?.trust,
      trust_vector: turnOrState.trust_vector || turnOrState.trustVector || this.state?.trust_vector,
    };
    this.state = computeClientAvatarState(this.persona, trustPart, {
      expressionIntensity: this.expressionIntensity,
      ...turnOrState,
    });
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
      this.clock.saccadeTarget = [0.28, -0.16];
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
      this.flashMicroExpression(st.micro_expression.kind, st.micro_expression.intensity || 0.7, st.micro_expression.duration_ms || 280);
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
      analyser.smoothingTimeConstant = 0.74;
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
    const visTimeline = buildVisemeTimeline(rawText, estMs);

    const start = () => {
      const t0 = performance.now();
      this.clock.synthStartAt = t0;
      this.clock.synthSpeakingUntil = t0 + estMs;
      this.clock.synthSchedule = schedule;
      this.visemeStartAt = t0;
      this.visemeTimeline = visTimeline;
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

  /**
   * Feed the spoken transcript as it streams (e.g. Realtime `response.output_audio_transcript.delta`).
   * Words become viseme units; playback position is clocked by the live audio energy, so the lips form
   * the actual words (closing on M/B/P, teeth on F/V, rounding on O/U) instead of guessing from loudness.
   */
  pushSpeechText(delta = "") {
    const sp = this.speech;
    sp.pending += String(delta);
    const cut = Math.max(sp.pending.search(/[\s,.!?;:—–][^\s,.!?;:—–]*$/), -1);
    if (cut >= 0) {
      const ready = sp.pending.slice(0, cut + 1);
      sp.pending = sp.pending.slice(cut + 1);
      for (const u of textToVisemeUnits(ready)) sp.units.push(u);
    }
    return this;
  }

  /** The transcript is complete: flush the trailing word. */
  endSpeechText(fullText = null) {
    const sp = this.speech;
    if (fullText != null && !sp.units.length && !sp.pending) sp.pending = String(fullText);
    if (sp.pending) { for (const u of textToVisemeUnits(sp.pending)) sp.units.push(u); sp.pending = ""; }
    return this;
  }

  /** New reply or interruption: drop whatever is left. Keeps the learned speaking rate. */
  resetSpeechText() {
    const sp = this.speech;
    sp.units.length = 0; sp.pos = 0; sp.pending = ""; sp.silentMs = 1e4; sp.armed = false;
    return this;
  }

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
    this.visemeStartAt = t0;
    this.visemeTimeline = buildVisemeTimeline(text, durationMs);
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
      facsOverrides: this.facsOverrides ? { ...this.facsOverrides } : null,
      expressionIntensity: this.expressionIntensity,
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
        open = clamp(Math.pow(cleanE * 2.1, 0.85) * 0.64, 0, 0.62);
        spread = clamp((mid - low * 0.62) * 1.4, 0, 0.48);
        pucker = clamp((low - mid * 1.15) * 1.25, 0, 0.45);
        if (hi > 0.18 && low < 0.20) {
          open = Math.min(open, 0.18);
          spread = Math.max(spread, 0.24);
        }
      }
    }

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
        const minDip = curSyl.bilabial ? 0.0 : 0.34 * Math.min(prevSyl.open, curSyl.open);
        const bell = Math.sin(u * Math.PI);
        open = lerp(minDip, curSyl.open, bell);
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
    const ov = this.facsOverrides || {};
    const nv = st.nonverbal || {};
    const hp = nv.head_pose || {};

    this.clock.lifePhase += dt;
    const lp = this.clock.lifePhase;

    // 1. Breathing, deep sigh, and warm-laugh rhythmic chuckle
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
    const laughPulse = st.emotion === "warm_laugh" ? 0.35 * Math.sin(lp * 10.5) : 0;
    this.breathVal = Math.sin(this.clock.breathPhase) * (nv.breath_depth ?? 0.35) + sigh * 0.80 + laughPulse;

    // 2. Shoulder shrug & somatic chest-guarding gestures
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

    // 3. Ekman micro-expression flashes (5 distinct leak types)
    let microAu1 = 0, microAu4 = 0, microAu5 = 0, microAu9 = 0, microSmirk = 0, microBrowAsym = 0;
    if (now < this.clock.microUntil) {
      const rem = (this.clock.microUntil - now) / Math.max(120, this.clock.microDuration);
      const env = Math.sin(clamp(rem) * Math.PI) * this.clock.microPeak;
      if (this.clock.microKind === "suppressed_worry") {
        microAu1 = 0.65 * env; microAu4 = 0.52 * env; microAu5 = 0.35 * env;
      } else if (this.clock.microKind === "pain_twinge") {
        microAu4 = 0.72 * env; microAu9 = 0.65 * env;
      } else if (this.clock.microKind === "skeptical_flash") {
        microBrowAsym = 0.78 * env;
      } else if (this.clock.microKind === "wry_flicker") {
        microSmirk = 0.75 * env;
      } else {
        microAu4 = 0.58 * env;
      }
    }

    // 4. Subtle idle swallow micro-habit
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
      const strongBias = Math.hypot(bias[0], bias[1]) > 0.16;
      if (lookDirect && !strongBias) {
        const tri = [[-0.07, -0.04], [0.07, -0.04], [0.0, 0.07]];
        this.clock.socialTriIdx = (this.clock.socialTriIdx + 1) % 3;
        const base = tri[this.clock.socialTriIdx];
        this.clock.saccadeTarget = [base[0] + (Math.random() - 0.5) * 0.04, base[1] + (Math.random() - 0.5) * 0.03];
      } else {
        this.clock.saccadeTarget = [
          clamp(bias[0] + (Math.random() - 0.5) * 0.22, -0.68, 0.68),
          clamp(bias[1] + (Math.random() - 0.5) * 0.18, -0.50, 0.50),
        ];
      }
      const rate = nv.saccade_rate || 1.0;
      this.clock.nextSaccadeAt = now + (1000 + Math.random() * 1800) / rate;
    }
    const gazeRate = 1 - Math.exp(-dt * 16.0);
    this.cur.gazeX = lerp(this.cur.gazeX, this.clock.saccadeTarget[0], gazeRate);
    this.cur.gazeY = lerp(this.cur.gazeY, this.clock.saccadeTarget[1], gazeRate);

    const headFollowRate = 1 - Math.exp(-dt * 2.6);
    this.cur.headFollowX = lerp(this.cur.headFollowX, this.cur.gazeX * 2.8, headFollowRate);
    this.cur.headFollowY = lerp(this.cur.headFollowY, -this.cur.gazeY * 2.0, headFollowRate);

    // 7. Critically-damped jaw/lip spring-damper + non-speech jaw parting (AU26: surprise / warm_laugh / pain)
    const vis = this._sampleVisemes(now);
    const nonSpeechOpen = ov.au26_jaw_drop ?? f.au26_jaw_drop ?? 0;
    const laughMouthMod = st.emotion === "warm_laugh" ? 0.06 * (0.5 + 0.5 * Math.sin(lp * 10.5)) : 0;
    const targetOpen = this.mouthOverride ? vis.open : Math.max(vis.open, nonSpeechOpen + laughMouthMod);

    if (this.mouthOverride) {
      this.cur.mouthOpen = vis.open;
      this.cur.mouthSpread = vis.spread;
      this.cur.mouthPucker = vis.pucker;
    } else {
      [this.cur.mouthOpen, this.cur.mouthOpenVel] = springStep(
        this.cur.mouthOpen, this.cur.mouthOpenVel, targetOpen, 19.5, dt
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

    const isSpeaking = vis.speaking || nv.phase === "speaking";
    this.cur.speakingEnv = lerp(this.cur.speakingEnv, isSpeaking ? 1.0 : 0.0, 1 - Math.exp(-dt * 2.2));
    const spkEnv = this.cur.speakingEnv;

    const prosodyBrow = 0.10 * spkEnv * (0.5 + 0.5 * Math.sin(lp * 2.1));
    const prosodyPitch = Math.sin(lp * 2.3) * 0.85 * spkEnv;
    const prosodyRoll = Math.cos(lp * 1.6) * 0.75 * spkEnv;

    const organicBrowDrift = 0.035 * Math.sin(lp * 0.75) + 0.02 * Math.cos(lp * 1.6);
    const swayYaw = Math.sin(lp * 0.46) * 0.95 + Math.sin(lp * 1.1) * 0.30;
    const swayPitch = Math.cos(lp * 0.39) * 0.70 + nodPitch + prosodyPitch;
    const swayRoll = Math.sin(lp * 0.33 + 1.1) * 1.00 + prosodyRoll + (this.cur.shrugL - this.cur.shrugR) * 4.2;

    this.chairShift = [
      Math.sin(lp * 0.25) * 0.0022 + Math.cos(lp * 0.55) * 0.0009,
      Math.cos(lp * 0.30) * 0.0012,
    ];
    this.camDrift = [Math.sin(lp * 0.38) * 0.0008, Math.cos(lp * 0.49) * 0.0006];

    const muscleRate = 1 - Math.exp(-dt * 6.8);
    const poseRate = 1 - Math.exp(-dt * 3.2);
    const pick = (k, def = 0) => (ov[k] !== undefined ? ov[k] : (f[k] ?? def));
    const tearTremble = (pick("tear_film", 0) > 0.65 && this.cur.mouthOpen < 0.08) ? 0.08 * Math.sin(lp * 28.0) : 0;

    this.cur.au1 = lerp(this.cur.au1, clamp(pick("au1_inner_brow_raise") + microAu1 + organicBrowDrift, 0, 1.4), muscleRate);
    this.cur.au2 = lerp(this.cur.au2, clamp(pick("au2_outer_brow_raise") + prosodyBrow + 0.20 * this.cur.shrugL, 0, 1.4), muscleRate);
    this.cur.au4 = lerp(this.cur.au4, clamp(pick("au4_brow_lowerer") + microAu4 - organicBrowDrift * 0.4, 0, 1.4), muscleRate);
    this.cur.au5 = lerp(this.cur.au5, clamp(pick("au5_upper_lid_raiser") + microAu5, 0, 1.4), muscleRate);
    this.cur.au6 = lerp(this.cur.au6, clamp(pick("au6_cheek_raiser"), 0, 1.4), muscleRate);
    this.cur.au7 = lerp(this.cur.au7, clamp(pick("au7_lid_tightener"), 0, 1.4), muscleRate);
    this.cur.au9 = lerp(this.cur.au9, clamp(pick("au9_nose_wrinkler") + microAu9, 0, 1.4), muscleRate);
    this.cur.au12 = lerp(this.cur.au12, clamp(pick("au12_lip_corner_puller"), 0, 1.4), muscleRate);
    const smirkTarget = now < this.clock.microUntil && this.clock.microKind === "suppressed_worry"
      ? 0 : clamp(pick("au12_asymmetric_smirk") + microSmirk, 0, 1.4);
    this.cur.smirk = lerp(this.cur.smirk, smirkTarget, muscleRate);
    this.cur.au14 = lerp(this.cur.au14, clamp(pick("au14_dimpler"), 0, 1.4), muscleRate);
    this.cur.au15 = lerp(this.cur.au15, clamp(pick("au15_lip_corner_depressor"), 0, 1.4), muscleRate);
    this.cur.au17 = lerp(this.cur.au17, clamp(pick("au17_chin_raiser") + swallowLip + tearTremble, 0, 1.4), muscleRate);
    this.cur.au18 = lerp(this.cur.au18, clamp(pick("au18_lip_pucker"), 0, 1.4), muscleRate);
    this.cur.au20 = lerp(this.cur.au20, clamp(pick("au20_lip_stretcher"), 0, 1.4), muscleRate);
    this.cur.au23 = lerp(this.cur.au23, clamp(pick("au23_lip_tightener") + swallowLip, 0, 1.4), muscleRate);
    this.cur.au38 = lerp(this.cur.au38, clamp(pick("au38_nostril_dilator"), 0, 1.4), muscleRate);
    this.cur.au43 = lerp(this.cur.au43, clamp(pick("au43_lid_droop"), 0, 0.9), muscleRate);
    this.cur.browAsym = lerp(this.cur.browAsym, clamp(pick("brow_asymmetry") + microBrowAsym, -1.2, 1.2), muscleRate);
    this.cur.tearFilm = lerp(this.cur.tearFilm, clamp(pick("tear_film"), 0, 1.2), muscleRate);

    const guardedCounterGaze = (st.trust ?? 0.5) < 0.38 ? 0.16 * (1 - (st.trust ?? 0.5) * 2) : 0;
    const chestLookDown = this.cur.chestGuard > 0.25 ? -2.6 * this.cur.chestGuard : 0;

    const po = this.pose3DOverride || {};
    const targetYaw = po.yaw !== undefined ? po.yaw : ((ov.head_yaw ?? hp.yaw ?? 0) + swayYaw + this.cur.headFollowX - guardedCounterGaze * 6.0);
    const targetPitch = po.pitch !== undefined ? po.pitch : ((ov.head_pitch ?? hp.pitch ?? 0) + swayPitch + this.cur.headFollowY + chestLookDown);
    const targetRoll = po.roll !== undefined ? po.roll : ((ov.head_roll ?? hp.roll ?? 0) + swayRoll + this.cur.headFollowX * 0.22);

    this.cur.yaw = lerp(this.cur.yaw, targetYaw, poseRate);
    this.cur.pitch = lerp(this.cur.pitch, targetPitch, poseRate);
    this.cur.roll = lerp(this.cur.roll, targetRoll, poseRate);
    this.cur.lean = lerp(this.cur.lean, po.lean !== undefined ? po.lean : ((hp.lean || 0) + 0.14 * this.cur.chestGuard), poseRate);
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
    gl.uniform1f(u.uNoseBaseY, lm.nose.base_y);
    gl.uniform1f(u.uNoseHalfW, lm.nose.half_w);

    gl.uniform2fv(u.uMouthCenter, lm.mouth.center);
    gl.uniform1f(u.uMouthHalfW, lm.mouth.half_w);
    gl.uniform1f(u.uUpperLipH, lm.mouth.upper_lip_h);
    gl.uniform1f(u.uLowerLipH, lm.mouth.lower_lip_h);
    gl.uniform1f(u.uCrownY, lm.head.crown_y);
    gl.uniform1f(u.uChinY, lm.head.chin_y);
    gl.uniform1f(u.uNeckY, lm.head.neck_y);
    gl.uniform1f(u.uHeadHalfW, lm.head.head_half_w || 0.16);
    gl.uniform1f(u.uJawHalfW, lm.head.jaw_half_w || 0.13);

    // Upload fitted 9-band SH rest illumination & live 9-band SH target illumination (reused buffers)
    const defaultSH = SH_LIGHT_PRESETS.left_window;
    const shA = pA.model_3dmm?.sh_coeffs || defaultSH;
    const shB = pB.model_3dmm?.sh_coeffs || shA;
    const shRestFlat = this._shRestFlat || (this._shRestFlat = new Float32Array(27));
    const shLiveFlat = this._shLiveFlat || (this._shLiveFlat = new Float32Array(27));
    for (let i = 0; i < 9; i++) {
      for (let ch = 0; ch < 3; ch++) {
        const restV = lerp(shA[i][ch], shB[i][ch], blend);
        shRestFlat[i * 3 + ch] = restV;
        shLiveFlat[i * 3 + ch] = this.customSH ? this.customSH[i][ch] : restV;
      }
    }
    gl.uniform3fv(u.uSHRest, shRestFlat);
    gl.uniform3fv(u.uSHLive, shLiveFlat);
    gl.uniform1i(u.uRenderMode, this.renderMode || 0);
    gl.uniform4f(u.uAlpha, this.shapeParams.width, this.shapeParams.jaw, this.shapeParams.nose, this.shapeParams.cheeks);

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
    gl.uniform1f(u.uAu9, c.au9);
    gl.uniform1f(u.uAu12, c.au12);
    gl.uniform1f(u.uSmirk, c.smirk);
    gl.uniform1f(u.uAu14, c.au14);
    gl.uniform1f(u.uAu15, c.au15);
    gl.uniform1f(u.uAu17, c.au17);
    gl.uniform1f(u.uAu18, c.au18);
    gl.uniform1f(u.uAu20, c.au20);
    gl.uniform1f(u.uAu23, c.au23);
    gl.uniform1f(u.uAu38, c.au38);
    gl.uniform1f(u.uAu43, c.au43);
    gl.uniform1f(u.uBrowAsym, c.browAsym);
    gl.uniform1f(u.uTearFilm, c.tearFilm);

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

  /**
   * Audio-clocked transcript lip-sync. The transcript arrives ahead of (or alongside) the audio, so we keep a
   * cursor into its viseme units and advance it only while the voice is actually sounding. Pauses in the audio
   * are matched to punctuation (cursor snaps forward and the speaking rate adapts); reaching punctuation while
   * the voice keeps going means we ran ahead, so the rate slows. Returns false when there is nothing queued.
   */
  _streamVisemes(out, now, amp, voicedNow) {
    const sp = this.speech;
    const dtMs = sp.lastT ? clamp(now - sp.lastT, 0, 50) : 16;
    sp.lastT = now;
    if (voicedNow) { sp.silentMs = 0; sp.armed = true; } else sp.silentMs += dtMs;
    const U = sp.units;
    if (sp.pos >= U.length) {
      if (U.length > 400) { U.length = 0; sp.pos = 0; }
      return false;
    }
    const BASE = 82; // ms of voiced audio per unit of articulation weight at rate 1 (~160 wpm)
    const i0 = Math.floor(sp.pos);
    const unit = U[i0];
    const step = (w, k = 1) => dtMs * k / (Math.max(0.2, w) * BASE);
    if (voicedNow) {
      if (unit.kind === "punct") { sp.rate = Math.max(0.7, sp.rate * 0.985); sp.pos += step(unit.weight, 4); }
      else sp.pos += step(unit.weight, sp.rate);
    } else if (unit.kind === "gap" || unit.kind === "punct") {
      sp.pos += step(unit.weight, 1);                             // pauses are consumed by silence
    } else if (i0 === 0 || U[i0 - 1].kind === "gap" || U[i0 - 1].kind === "punct") {
      // At the start of a word: hold until the voice comes back (don't start words into silence).
    } else if (sp.armed && sp.silentMs < 110) {
      sp.pos += step(unit.weight, sp.rate);                       // stop closures (p, t, k) are silent: keep going
    } else if (sp.armed && sp.silentMs > 200) {
      // A real pause in the voice belongs at a phrase boundary: jump there if it is close, else to the word end.
      let j = i0, ahead = 0;
      while (j < U.length && U[j].kind !== "punct" && ahead < 5) { ahead += U[j].weight; j++; }
      if (j < U.length && U[j].kind === "punct") {          // at most ~0.4 s of speech skipped
        if (j - i0 > 2) sp.rate = Math.min(1.5, sp.rate * 1.05);
        sp.pos = j;
      } else {
        let k = i0;
        while (k < U.length && U[k].kind !== "gap") k++;
        sp.pos = k;
      }
      sp.armed = false;                                           // wait for the voice before moving again
    }

    const i = Math.min(U.length - 1, Math.floor(sp.pos));
    const u = sp.pos - i;
    const cur = U[i], nxt = U[i + 1];
    // Coarticulation: the next shape starts forming over the last 45% of the current one.
    const x = clamp((u - 0.55) / 0.45, 0, 1);
    const blend = x * x * (3 - 2 * x);
    const gate = clamp(1 - (sp.silentMs - 90) / 140, 0, 1);       // relax to rest during real silence
    const loud = clamp(0.6 + amp * 0.85, 0.6, 1.15);
    let jaw = 0, peak = 0;
    const add = (un, w) => {
      if (!un || un.amp <= 0 || w <= 0) return;
      const contact = un.viseme === "viseme_PP" || un.viseme === "viseme_FF" || un.viseme === "viseme_TH";
      const v = clamp(un.amp * w * gate * (contact ? 1 : loud), 0, 1);
      out[un.viseme] = Math.max(out[un.viseme] || 0, v);
      jaw += un.jaw * w * gate * loud;
      peak = Math.max(peak, v);
    };
    add(cur, 1 - blend);
    add(nxt, blend);
    out._speechEnergy = Math.max(peak, voicedNow ? amp : 0);
    out._jaw = clamp(jaw, 0, 0.55);
    out._pucker = (out.viseme_U || 0) * 0.62 + (out.viseme_O || 0) * 0.38;
    out._funnel = (out.viseme_O || 0) * 0.50 + (out.viseme_CH || 0) * 0.45;
    return true;
  }

  _sampleOculusVisemes(now) {
    const out = this._vis3d || (this._vis3d = Object.create(null));
    for (const k in out) out[k] = 0;
    out._speechEnergy = 0; out._jaw = 0; out._pucker = 0; out._funnel = 0;

    if (this.visemeOverride) {
      let maxV = 0;
      for (const [k, v] of Object.entries(this.visemeOverride)) {
        out[k] = clamp(v, 0, 1);
        maxV = Math.max(maxV, out[k]);
      }
      out._speechEnergy = maxV;
      out._jaw = (out.viseme_aa || 0) * 0.42 + (out.viseme_O || 0) * 0.34 + (out.viseme_E || 0) * 0.25 + (out.viseme_TH || 0) * 0.16;
      out._pucker = (out.viseme_U || 0) * 0.65 + (out.viseme_O || 0) * 0.40;
      out._funnel = (out.viseme_O || 0) * 0.55 + (out.viseme_CH || 0) * 0.45;
      return out;
    }

    // 1. Live audio: transcript visemes clocked by the audio energy; formant guess only while no text is queued
    if (this.audio.analyser && this.audio.freqBuf) {
      this.audio.analyser.getByteFrequencyData(this.audio.freqBuf);
      const b = this.audio.freqBuf;
      let f1 = 0, f2 = 0, hi = 0;
      for (let i = 2; i <= 8; i++) f1 += b[i];
      for (let i = 9; i <= 26; i++) f2 += b[i];
      for (let i = 27; i <= 62; i++) hi += b[i];
      f1 /= (7 * 255); f2 /= (18 * 255); hi /= (36 * 255);
      const rawE = f1 * 0.60 + f2 * 0.40;
      this.audio.floor = Math.min(0.06, this.audio.floor * 0.995 + (rawE < this.audio.floor * 1.8 ? rawE * 0.005 : 0));
      const cleanE = Math.max(0, rawE - Math.max(0.032, this.audio.floor * 1.5));
      const amp = clamp(cleanE * 2.4, 0, 0.95);
      // Voicing from time-domain RMS against a slowly decaying peak: the log-scaled spectrum above still
      // reads breaths and quiet gaps as sound, which let the transcript cursor run through real pauses.
      const an = this.audio.analyser;
      const tb = this.audio.timeBuf || (this.audio.timeBuf = new Float32Array(an.fftSize));
      an.getFloatTimeDomainData(tb);
      let sq = 0;
      for (let i = 0; i < tb.length; i++) sq += tb[i] * tb[i];
      const rms = Math.sqrt(sq / tb.length);
      this.audio.peak = Math.max(rms, (this.audio.peak || 0.05) * 0.9993, 0.02);
      const rel = rms / this.audio.peak;
      const voicedRms = rms > 0.004 && rel > 0.11;

      if (this._streamVisemes(out, now, clamp(rel * 1.1, 0, 1), voicedRms)) return out;

      if (cleanE > 0.008) {
        out._speechEnergy = amp;
        if (hi > 0.17 && f1 < 0.18) {
          out.viseme_SS = clamp(hi * 2.6, 0, 0.85);
          out.viseme_FF = clamp((hi - f2) * 1.6, 0, 0.55);
          out._jaw = 0.08;
        } else if (f1 > f2 * 1.45) {
          out.viseme_O = clamp(amp * 0.85, 0, 0.85);
          out.viseme_U = clamp((f1 - f2 * 1.4) * 1.5, 0, 0.65);
          out._jaw = amp * 0.34;
          out._pucker = 0.45;
          out._funnel = 0.50;
        } else if (f2 > f1 * 1.25) {
          out.viseme_I = clamp(amp * 0.78, 0, 0.80);
          out.viseme_E = clamp(amp * 0.50, 0, 0.60);
          out._jaw = amp * 0.24;
        } else {
          out.viseme_aa = clamp(amp * 0.88, 0, 0.88);
          out._jaw = amp * 0.40;
        }
        return out;
      }
    }

    // 2. Exact Grapheme-to-Phoneme -> 15 Oculus Visemes with coarticulation overlap
    if (now < this.clock.synthSpeakingUntil && this.visemeTimeline.length) {
      const el = Math.max(0, now - this.visemeStartAt);
      const tl = this.visemeTimeline;
      for (let i = 0; i < tl.length; i++) {
        const item = tl[i];
        const pad = (item.t1 - item.t0) * 0.28; // natural coarticulation overlap between adjacent phonemes!
        if (item.t0 - pad > el) break;
        if (el <= item.t1 + pad && item.amp > 0.01) {
          const span = Math.max(1, (item.t1 - item.t0) + 2 * pad);
          const u = clamp((el - (item.t0 - pad)) / span, 0, 1);
          const env = Math.sin(u * Math.PI);
          const w = item.amp * env;
          out[item.viseme] = Math.max(out[item.viseme] || 0, w);
          out._speechEnergy = Math.max(out._speechEnergy, w);
        }
      }
      out._jaw = (out.viseme_aa || 0) * 0.38 + (out.viseme_O || 0) * 0.30 + (out.viseme_E || 0) * 0.22
               + (out.viseme_I || 0) * 0.14 + (out.viseme_TH || 0) * 0.14 + (out.viseme_DD || 0) * 0.12;
      out._pucker = (out.viseme_U || 0) * 0.58 + (out.viseme_O || 0) * 0.36;
      out._funnel = (out.viseme_O || 0) * 0.50 + (out.viseme_CH || 0) * 0.42;
    }
    return out;
  }

  _loop = () => {
    if (this.destroyed) return;
    if (typeof document !== "undefined" && (document.hidden || window.VIP_PAUSE_3D)) {
      this.clock.lastT = performance.now();
      this._raf = requestAnimationFrame(this._loop);
      return;
    }
    const now = performance.now();
    const prevT = this.clock.lastT;
    const dt = Math.min(0.05, Math.max(0.001, (now - prevT) * 0.001));
    this._stepPhysics(now);
    if (this.engineMode === "3d" && this.renderer3d && this.renderer3d.avatarRoot) {
      const vis3d = this._sampleOculusVisemes(now);
      this.renderer3d.renderFrame(dt, this.cur, vis3d, this.breathVal, this.shapeParams, this.identity);
    } else if (this.gl && this.manifest) {
      this._renderGL();
    } else {
      this._render2DFallback();
    }
    this._raf = requestAnimationFrame(this._loop);
  };
}

export async function createPatientAvatar(mount, options = {}) {
  const avatar = new PatientAvatar(mount, options);
  return avatar.ready();
}

export class PatientAvatarElement extends HTMLElement {
  static get observedAttributes() {
    return ["age", "gender", "name", "persona", "trust", "emotion", "intensity", "phase"];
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
      expressionIntensity: this.hasAttribute("intensity") ? +this.getAttribute("intensity") : 1.0,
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
      this.avatar.setExpression(newVal);
    } else if (name === "intensity") {
      this.avatar.setExpressionIntensity(+newVal);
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
    EXPRESSION_PROTOTYPES,
    SH_LIGHT_PRESETS,
    buildDirectionalSH,
    computeDemographicMorph,
    computeClientAvatarState,
  };
}
