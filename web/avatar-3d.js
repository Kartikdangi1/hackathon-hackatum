/**
 * VIP Real-Time 3D Human Patient Avatar Engine (`web/avatar-3d.js`)
 *
 * Uses Three.js + real 3D photo-reconstructed human GLB rigs (`avaturn.glb`, `avatarsdk.glb`, `brunette.glb`)
 * with ALL 52 Apple ARKit facial blendshapes, ALL 15 Oculus Speech Visemes (`viseme_PP`, `viseme_FF`,
 * `viseme_TH`, `viseme_DD`, `viseme_nn`, `viseme_kk`, `viseme_CH`, `viseme_SS`, `viseme_RR`,
 * `viseme_aa`, `viseme_E`, `viseme_I`, `viseme_O`, `viseme_U`, `viseme_sil`), separate 3D eyeballs,
 * 3D teeth, 3D articulated tongue, and full 3D skeletal head/neck/shoulder/arm animation.
 *
 * Zero 2D pixel stretching. True anatomical phoneme articulation (lips close on M/B/P, upper teeth touch
 * lower lip on F/V, 3D tongue touches upper teeth on TH/T/D/N/L).
 */

import * as THREE from "/static/vendor/three/three.module.min.js";
import { GLTFLoader } from "/static/vendor/three/GLTFLoader.js";
// Rigs are meshopt-compressed + quantized + WebP (*.min.glb, ~6x smaller: 30.8 MB -> 5.8 MB for all three);
// the originals stay as *.glb sources for scripts/bake_face_textures.py. Decoder: meshoptimizer 0.22 (MIT).
import { MeshoptDecoder } from "/static/vendor/three/meshopt_decoder.module.js";

function newLoader() {
  return new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
}
import {
  createStudioEnvironment, createBlurredBackdrop, VideoCallPost, computeFaceLandmarks,
  createSkinUniforms, createSkinMaterial, createEyeMaterial, createHairMaterial, createGenericMaterial,
  bakeIdentityMaps,
} from "/static/avatar-realism.js";

const OFFICE_BG_URL = "/static/avatars/office_bg.webp";

const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, Number.isFinite(+v) ? +v : lo));
const lerp = (a, b, t) => a + (b - a) * t;

/** Critically-damped 2nd-order spring-damper step (`omega` in rad/s). */
function springStep(pos, vel, target, omega, dt) {
  const f = 1 + 2 * dt * omega;
  const oo = omega * omega;
  const hoo = dt * oo;
  const hhoo = dt * hoo;
  const detInv = 1 / (f + hhoo);
  return [
    (f * pos + dt * vel + hhoo * target) * detInv,
    (vel + hoo * (target - pos)) * detInv,
  ];
}

export const AVATAR_3D_MODELS = {
  avatarsdk: {
    id: "avatarsdk",
    label: "3D Realistic Male (AvatarSDK · 66 ARKit + Visemes)",
    url: "/static/avatars3d/avatarsdk.min.glb?v=2",
    gender: "male",
  },
  avaturn: {
    id: "avaturn",
    label: "3D Realistic Female (Avaturn · 72 Morphs + Tongue/Teeth)",
    url: "/static/avatars3d/avaturn.min.glb?v=2",
    gender: "female",
  },
  brunette: {
    id: "brunette",
    label: "3D Stylized Female (72 ARKit + Visemes)",
    url: "/static/avatars3d/brunette.min.glb?v=2",
    gender: "female",
  },
  // Photo-scan patients: a base rig + a head albedo baked offline from an AI-generated portrait
  // (web/avatars3d/photos/ -> scripts/bake_face_textures.py -> web/avatars3d/faces/). Blendshapes, eyes and
  // teeth stay the rig's; the real age is in the photo, so procedural ageing is skipped.
  male_26: {
    id: "male_26", label: "Young Man, 26 (photo scan)", base: "avatarsdk", url: "/static/avatars3d/avatarsdk.min.glb?v=2",
    faceMap: "/static/avatars3d/faces/male_26_albedo.png?v=3", gender: "male", age: 26, scanned: true, hairGrey: 0.0,
  },
  thomas_58: {
    id: "thomas_58", label: "Thomas Berger, 58 (photo scan)", base: "avatarsdk", url: "/static/avatars3d/avatarsdk.min.glb?v=2",
    faceMap: "/static/avatars3d/faces/thomas_58_albedo.png?v=3", gender: "male", age: 58, scanned: true, hairGrey: 0.20,
  },
  walter_58: {
    id: "walter_58", label: "Walter Brandt, 58 (photo scan)", base: "avatarsdk", url: "/static/avatars3d/avatarsdk.min.glb?v=2",
    faceMap: "/static/avatars3d/faces/walter_58_albedo.png?v=3", gender: "male", age: 58, scanned: true, hairGrey: 0.55,
  },
  male_74: {
    id: "male_74", label: "Arthur König, 74 (photo scan)", base: "avatarsdk", url: "/static/avatars3d/avatarsdk.min.glb?v=2",
    faceMap: "/static/avatars3d/faces/male_74_albedo.png?v=3", gender: "male", age: 74, scanned: true, hairGrey: 0.95,
  },
  female_29: {
    id: "female_29", label: "Nadia Patel, 29 (photo scan)", base: "avaturn", url: "/static/avatars3d/avaturn.min.glb?v=2",
    faceMap: "/static/avatars3d/faces/female_29_albedo.png?v=3", gender: "female", age: 29, scanned: true, hairTint: 0x26201c,
  },
  female_34: {
    id: "female_34", label: "Sofia Romano, 34 (photo scan)", base: "avaturn", url: "/static/avatars3d/avaturn.min.glb?v=2",
    faceMap: "/static/avatars3d/faces/female_34_albedo.png?v=3", gender: "female", age: 34, scanned: true, hairTint: 0x382820,
  },
  female_45: {
    id: "female_45", label: "Emma Lindqvist, 45 (photo scan)", base: "avaturn", url: "/static/avatars3d/avaturn.min.glb?v=2",
    faceMap: "/static/avatars3d/faces/female_45_albedo.png?v=3", gender: "female", age: 45, scanned: true, hairTint: 0x4a403a,
  },
  female_76: {
    id: "female_76", label: "Margarete Hoffmann, 76 (photo scan)", base: "avaturn", url: "/static/avatars3d/avaturn.min.glb?v=2",
    faceMap: "/static/avatars3d/faces/female_76_albedo.png?v=3", gender: "female", age: 76, scanned: true, hairGrey: 0.95,
  },
};

const _scanAvailable = new Map();
/** Best model for a persona: explicit avatar_model if valid, else the nearest-age photo scan of the same gender. */
export async function pickModel3D(identity = {}) {
  const explicit = identity.avatar_model || identity.avatarModel;
  if (explicit && AVATAR_3D_MODELS[explicit]) return explicit;
  const gender = identity.gender === "female" ? "female" : "male";
  const age = identity.age ?? 45;
  const scans = Object.values(AVATAR_3D_MODELS)
    .filter((m) => m.scanned && m.gender === gender)
    .sort((a, b) => Math.abs(a.age - age) - Math.abs(b.age - age));
  for (const m of scans) {
    if (!_scanAvailable.has(m.faceMap)) {
      _scanAvailable.set(m.faceMap, fetch(m.faceMap, { method: "HEAD" }).then((r) => r.ok).catch(() => false));
    }
    if (await _scanAvailable.get(m.faceMap)) return m.id;
  }
  return gender === "female" ? "avaturn" : "avatarsdk";
}

const _faceMapCache = new Map();
function loadFaceMap(url) {
  if (!_faceMapCache.has(url)) {
    _faceMapCache.set(url, new THREE.TextureLoader().loadAsync(url).then((tex) => {
      tex.flipY = false; // glTF UV convention
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.anisotropy = 4;
      return tex;
    }));
  }
  return _faceMapCache.get(url);
}

export const OCULUS_VISEMES = [
  "viseme_sil", "viseme_PP", "viseme_FF", "viseme_TH", "viseme_DD",
  "viseme_kk", "viseme_CH", "viseme_SS", "viseme_nn", "viseme_RR",
  "viseme_aa", "viseme_E", "viseme_I", "viseme_O", "viseme_U",
];

/**
 * English Grapheme-to-Phoneme -> 15 Oculus Viseme Timeline Builder.
 * Produces real consonant & vowel visemes with anatomical durations:
 * - PP: M/B/P (lips press closed)
 * - FF: F/V/PH (upper teeth touch lower lip)
 * - TH: TH (3D tongue tip touches upper teeth!)
 * - DD/nn: T/D/N/L (3D tongue rises to upper alveolar ridge!)
 * - SS/CH/kk/RR: sibilants, affricates, velars, rhotics
 * - aa/E/I/O/U: distinct open/spread/rounded vowel shapes
 */
// Per-viseme articulation: relative duration, peak weight, and how far the jaw drops.
// PP/FF/TH are visible lip/teeth/tongue contacts and must always reach full weight to read as speech.
const VISEME_SPEC = {
  viseme_PP: { dur: 0.80, amp: 1.00, jaw: 0.00 },
  viseme_FF: { dur: 0.85, amp: 0.95, jaw: 0.05 },
  viseme_TH: { dur: 0.90, amp: 0.90, jaw: 0.12 },
  viseme_DD: { dur: 0.70, amp: 0.80, jaw: 0.13 },
  viseme_nn: { dur: 0.75, amp: 0.80, jaw: 0.11 },
  viseme_kk: { dur: 0.70, amp: 0.70, jaw: 0.18 },
  viseme_CH: { dur: 0.90, amp: 0.90, jaw: 0.10 },
  viseme_SS: { dur: 0.85, amp: 0.85, jaw: 0.05 },
  viseme_RR: { dur: 0.85, amp: 0.80, jaw: 0.15 },
  viseme_aa: { dur: 1.25, amp: 0.90, jaw: 0.50 },
  viseme_E:  { dur: 1.10, amp: 0.82, jaw: 0.30 },
  viseme_I:  { dur: 1.00, amp: 0.80, jaw: 0.18 },
  viseme_O:  { dur: 1.20, amp: 0.88, jaw: 0.36 },
  viseme_U:  { dur: 1.05, amp: 0.88, jaw: 0.14 },
};
const VOWEL_VIS = new Set(["viseme_aa", "viseme_E", "viseme_I", "viseme_O", "viseme_U"]);
const CODE = { P: "viseme_PP", F: "viseme_FF", T: "viseme_TH", D: "viseme_DD", n: "viseme_nn", k: "viseme_kk",
  C: "viseme_CH", S: "viseme_SS", R: "viseme_RR", a: "viseme_aa", E: "viseme_E", I: "viseme_I", O: "viseme_O", U: "viseme_U",
  // reduced vowels (schwa-like): short, small mouth
  e: "viseme_E~", o: "viseme_aa~" };

// Pronunciations for the most frequent words, where spelling misleads (one code per viseme).
const WORD_VIS = {
  the: "To", a: "o", an: "on", i: "aI", im: "aIP", ive: "aIF", ill: "aIn", id: "aID", me: "PI", my: "PaI",
  you: "IU", your: "IOR", youre: "IOR", we: "UI", he: "I", she: "CI", her: "R", his: "IS", him: "IP",
  they: "TE", them: "TeP", their: "TER", there: "TER", theyre: "TER", it: "ID", its: "IDS", is: "IS", was: "UoS",
  what: "UoD", that: "TaD", this: "TIS", these: "TIS", those: "TOS", and: "anD", to: "DU", too: "DU", two: "DU",
  of: "oF", in: "In", on: "an", no: "nO", not: "naD", yes: "IES", yeah: "IE", do: "DU", does: "DoS",
  dont: "DOnD", didnt: "DIDnD", cant: "kanD", know: "nO", knew: "nU", have: "aF", has: "aS", had: "aD",
  been: "PIn", be: "PI", just: "CoSD", one: "Uon", once: "UonS", are: "aR", for: "FOR", from: "FRoP",
  with: "UIT", so: "SO", but: "PoD", all: "On", when: "UEn", where: "UER", why: "UaI", how: "aU", who: "U",
  out: "aUD", about: "oPaUD", some: "SoP", come: "koP", done: "Don", said: "SED", say: "SE", says: "SES",
  very: "FERI", really: "RInI", well: "UEn", like: "naIk", little: "nIDn", people: "PIPn", would: "UD",
  could: "kUD", should: "CUD", go: "kO", going: "kOIn", get: "kED", got: "kaD", okay: "OkE", ok: "OkE",
  doctor: "DakDR", pain: "PEn", chest: "CESD", heart: "aRD", breath: "PRET", breathe: "PRIT", hurts: "RDS",
  hurt: "RD", feel: "FIn", feeling: "FInIn", sometimes: "SoPDaIPS", maybe: "PEPI", probably: "PRaPoPnI",
  nothing: "noTIn", something: "SoPTIn", thing: "TIn", think: "TInk", thank: "TankS", thanks: "TankS",
  hello: "onO", hi: "aI", hmm: "P", um: "oP", uh: "o", oh: "O", work: "URk", wife: "UaIF", husband: "oSPonD",
};

function wordToCodes(w) {
  if (WORD_VIS[w]) return WORD_VIS[w].split("");
  const out = [];
  const isV = (c) => "aeiouy".includes(c);
  let i = 0;
  // silent initial letters
  if (/^(kn|wr|gn|ps)/.test(w)) i = 1;
  while (i < w.length) {
    const c = w[i], n = w[i + 1] || "", n2 = w[i + 2] || "";
    const rest = w.slice(i);
    let codes = null, step = 1;
    if (c === n && !isV(c)) { i++; continue; }                     // double consonant: one gesture
    if (/^(tion|sion)/.test(rest)) { codes = "Con"; step = 4; }
    else if (/^(tch|dge)/.test(rest)) { codes = "C"; step = 3; }
    else if (/^ough/.test(rest)) { codes = "O"; step = 4; }
    else if (/^igh/.test(rest)) { codes = "aI"; step = 3; }
    else if (c === "t" && n === "h") { codes = "T"; step = 2; }
    else if ((c === "s" || c === "c") && n === "h") { codes = "C"; step = 2; }
    else if (c === "p" && n === "h") { codes = "F"; step = 2; }
    else if (c === "w" && n === "h") { codes = "U"; step = 2; }
    else if (c === "g" && n === "h") { codes = i === 0 ? "k" : ""; step = 2; }
    else if (c === "c" && n === "k") { codes = "k"; step = 2; }
    else if (c === "q" && n === "u") { codes = "kU"; step = 2; }
    else if (c === "n" && (n === "g" || n === "k")) { codes = n === "k" ? "nk" : "n"; step = 2; }
    else if (c === "m" && n === "b" && !n2) { codes = "P"; step = 2; }
    else if (c === "l" && n === "e" && !n2 && i > 0) { codes = "n"; step = 2; }
    else if ((c === "e" || c === "i" || c === "u") && n === "r" && !isV(n2)) { codes = "R"; step = 2; }
    else if (c === "o" && n === "r" && !isV(n2)) { codes = "OR"; step = 2; }
    else if (c === "a" && n === "r" && !isV(n2)) { codes = "aR"; step = 2; }
    else if (/^(oo|ew|ue)/.test(rest)) { codes = "U"; step = 2; }
    else if (/^(ou|ow)/.test(rest)) { codes = "aU"; step = 2; }
    else if (/^(oa|oe)/.test(rest)) { codes = "O"; step = 2; }
    else if (/^(oi|oy)/.test(rest)) { codes = "OI"; step = 2; }
    else if (/^(ee|ea|ie|ei)/.test(rest)) { codes = "I"; step = 2; }
    else if (/^(ai|ay|ey)/.test(rest)) { codes = "E"; step = 2; }
    else if (/^(au|aw)/.test(rest)) { codes = "O"; step = 2; }
    else {
      switch (c) {
        case "m": case "b": case "p": codes = "P"; break;
        case "f": case "v": codes = "F"; break;
        case "t": case "d": codes = "D"; break;
        case "n": case "l": codes = "n"; break;
        case "s": case "z": codes = "S"; break;
        case "r": codes = "R"; break;
        case "k": case "g": codes = "k"; break;
        case "c": codes = "eiy".includes(n) ? "S" : "k"; break;
        case "x": codes = "kS"; break;
        case "j": codes = "C"; break;
        case "w": codes = "U"; break;
        case "h": codes = isV(n) && i === 0 ? "o" : ""; break;
        case "a": codes = "a"; break;
        case "e":
          // silent final e (make, home) and unstressed -es/-ed endings
          if (i === w.length - 1 && w.length > 2) codes = "";
          else if (i === w.length - 2 && (n === "s" || n === "d") && w.length > 3) codes = "";
          else codes = "E"; break;
        case "i": codes = "I"; break;
        case "y": codes = i === 0 ? "I" : "I"; break;
        case "o": codes = "O"; break;
        case "u": codes = "o"; break;
        default:
          codes = /[0-9]/.test(c) ? "an" : "";
      }
    }
    for (const k of codes) out.push(k);
    i += step;
  }
  return out;
}

/**
 * Text -> articulation units for the 15 Oculus visemes. Each unit: { viseme, weight (relative duration),
 * amp (peak weight), jaw, kind: "v" vowel | "c" consonant | "gap" word gap | "punct" phrase pause }.
 * Used both for synthetic timelines and the live, audio-clocked transcript stream.
 */
export function textToVisemeUnits(text) {
  const tokens = String(text || "").match(/[a-zA-Z0-9']+|[,.!?;:—–]+|\s-\s/g) || [];
  const seq = [];
  for (const tok of tokens) {
    if (!/[a-zA-Z0-9]/.test(tok)) {
      seq.push({ viseme: "viseme_sil", weight: /[,;:—–-]/.test(tok) && !/[.!?]/.test(tok) ? 2.2 : 3.5, amp: 0, jaw: 0, kind: "punct" });
      continue;
    }
    const codes = wordToCodes(tok.toLowerCase().replace(/'/g, ""));
    let last = null;
    for (const code of codes) {
      let name = CODE[code];
      if (!name) continue;
      const reduced = name.endsWith("~");
      if (reduced) name = name.slice(0, -1);
      const spec = VISEME_SPEC[name];
      const unit = {
        viseme: name,
        weight: reduced ? 0.7 : spec.dur,
        amp: reduced ? spec.amp * 0.6 : spec.amp,
        jaw: reduced ? spec.jaw * 0.55 : spec.jaw,
        kind: VOWEL_VIS.has(name) ? "v" : "c",
      };
      if (last && last.viseme === unit.viseme) { last.weight += unit.weight * 0.5; continue; }
      seq.push(unit); last = unit;
    }
    seq.push({ viseme: "viseme_sil", weight: 0.3, amp: 0, jaw: 0, kind: "gap" });
  }
  return seq;
}

export function buildVisemeTimeline(text, totalMs) {
  const seq = textToVisemeUnits(String(text || "Honestly, it is probably nothing.").trim());
  if (!seq.length) seq.push({ viseme: "viseme_aa", weight: 1, amp: 0.6, jaw: 0.4, kind: "v" });
  const sumW = seq.reduce((acc, s) => acc + s.weight, 0) || 1;
  const dur = Math.max(400, totalMs);
  let t = 0;
  return seq.map((s) => {
    const span = (s.weight / sumW) * dur;
    const item = { ...s, t0: t, t1: t + span };
    t += span;
    return item;
  });
}

const _gltfCache = new Map();
let _preloader = null;

/**
 * Warm the caches for patients the student may pick next: download + parse each base-rig GLB once
 * (shared by every patient on that rig) and decode their face maps. A first switch Thomas -> Margarete
 * spent ~2.6 s downloading avaturn.glb (14 MB) before anything changed on screen; after preloading, a
 * switch only re-binds cached data. Runs sequentially so it never competes with the visible avatar.
 */
export async function preloadModels3D(modelIds = []) {
  _preloader = _preloader || newLoader();
  for (const id of new Set(modelIds)) {
    const entry = AVATAR_3D_MODELS[id];
    if (!entry) continue;
    try {
      if (!_gltfCache.has(entry.url)) {
        const p = new Promise((resolve, reject) => _preloader.load(entry.url, resolve, undefined, reject));
        _gltfCache.set(entry.url, p);
        p.catch(() => _gltfCache.delete(entry.url));
        await p;
      }
      if (entry.faceMap) await loadFaceMap(entry.faceMap);
    } catch (err) {
      console.warn("avatar-3d: preload failed", id, err);
    }
  }
}

export class Real3DAvatarRenderer {
  constructor(mount, options = {}) {
    this.mount = mount;
    this.options = options;
    this.destroyed = false;

    this.width = options.width || 896;
    this.height = options.height || 672;

    // 1. Three.js WebGL2 Renderer with transparent alpha over GP Consultation Office background
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
    this.renderer.setSize(this.width, this.height, false);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.06;

    this.canvas = this.renderer.domElement;
    this.canvas.className = "vip-avatar-canvas";
    this.canvas.style.cssText =
      "width:100%;height:100%;display:block;object-fit:cover;" +
      "background:url('/static/avatars/office_bg.webp') center/cover no-repeat #1b2436;";

    // 2. Scene, Camera (50mm telehealth portrait lens), and 3-Point GP Office Window Lighting
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(32, this.width / this.height, 0.05, 20);
    this.camera.position.set(0, 1.62, 0.64);
    this.camera.lookAt(0, 1.59, 0);

    this.hemiLight = new THREE.HemisphereLight(0xfff5e8, 0x3b4860, 1.05);
    this.scene.add(this.hemiLight);

    // Warm GP daylight window key light from left-front
    this.keyLight = new THREE.DirectionalLight(0xfff2e0, 2.15);
    this.keyLight.position.set(-1.35, 1.95, 1.45);
    this.scene.add(this.keyLight);

    // Soft cool office bounce fill from right
    this.fillLight = new THREE.DirectionalLight(0xcbe0ff, 0.90);
    this.fillLight.position.set(1.5, 1.45, 1.15);
    this.scene.add(this.fillLight);

    // Subtle warm back-rim light separating hair & shoulders from background
    this.rimLight = new THREE.DirectionalLight(0xffe9cf, 0.78);
    this.rimLight.position.set(-0.35, 2.0, -1.25);
    this.scene.add(this.rimLight);

    this.loader = newLoader();
    this.currentModelId = null;
    this.avatarRoot = null;
    this.morphMeshes = [];
    this.bones = {};
    this.restPose = {};
    this.headCenterY = 1.62;
    this.renderMode = "photo";
    this.clayMat = new THREE.MeshStandardMaterial({ color: 0xc9c3bc, roughness: 0.72, metalness: 0.02 });
    this.normalMat = new THREE.MeshNormalMaterial();
    this.origMaterials = new Map();

    // Smooth spring-damper state for all ARKit morph targets & Oculus visemes
    this.morphCur = Object.create(null);
    this.morphVel = Object.create(null);
    this._morphBindings = [];   // precomputed flat list: [{ name, omega, targets: [{ infl, idx }] }]
    this._targets = Object.create(null);
    this.visemeOverride = null; // e.g. { viseme_TH: 1.0 } for testing specific phonemes!

    // Photoreal pass (IBL, PBR skin, ageing, webcam post). `realism: false` = classic game shading.
    this.realism = false;
    this.identity = null;
    this._identityKey = "";
    this._bakeTimer = 0;
    this._clock = 0;
    this.keyLight.shadow.mapSize.set(1024, 1024);
    this.keyLight.shadow.bias = -0.0004;
    this.keyLight.shadow.normalBias = 0.012;
    this.keyLight.shadow.radius = 4;
    this.scene.add(this.keyLight.target);
    this.setRealism(options.realism !== false);
  }

  /** Toggle the photoreal pipeline (default on). Keeps rig, expressions and lip-sync identical. */
  setRealism(on = true) {
    on = !!on;
    this.realism = on;
    const r = this.renderer;
    r.setPixelRatio(Math.min(window.devicePixelRatio || 1, on ? 1.5 : 2));
    r.setSize(this.width, this.height, false);
    r.shadowMap.enabled = on;
    r.shadowMap.type = THREE.PCFSoftShadowMap;
    r.toneMappingExposure = on ? 0.92 : 1.06;
    this.keyLight.castShadow = on;
    if (on) {
      if (!this.envMap) this.envMap = createStudioEnvironment(r);
      if (!this.post) this.post = new VideoCallPost();
    }
    this.scene.environment = on ? this.envMap : null;
    this._applyBackdrop();
    this.setLightingPreset(this.lightingPreset || "fitted");
    if (this.avatarRoot) {
      if (on) this._prepareRealism();
      this.setRenderMode(this.renderMode);
    }
    return this;
  }

  /**
   * Office backdrop drawn by three.js itself (blurred = shallow depth of field in realistic mode, sharp in
   * classic mode). A CSS background behind the canvas is unreliable once Chrome promotes the WebGL layer.
   */
  _applyBackdrop() {
    const key = this.realism ? "blur" : "sharp";
    this._backdrops = this._backdrops || {};
    const tex = this._backdrops[key];
    if (tex instanceof THREE.Texture) { this.scene.background = tex; return; }
    this.scene.background = null;
    if (tex) return; // loading
    this._backdrops[key] = createBlurredBackdrop(OFFICE_BG_URL, this.width / this.height, this.realism ? 6 : 0)
      .then((t) => { this._backdrops[key] = t; this._applyBackdrop(); })
      .catch(() => { delete this._backdrops[key]; });
  }

  /** Persona identity (age / gender / name / optional skinTone) -> procedural ageing on the realistic head. */
  setIdentity(identity = {}) {
    this.identity = { ...(this.identity || {}), ...identity };
    this._scheduleIdentityBake();
    return this;
  }

  _scheduleIdentityBake() {
    if (!this.realism || !this.avatarRoot || !this.identity || this._loading) return;
    const id = this.identity;
    const key = `${this.currentModelId}|${Math.round(id.age ?? 40)}|${id.gender}|${id.name}|${id.skinTone || ""}`;
    if (key === this._identityKey) return;
    this._identityKey = key;
    clearTimeout(this._bakeTimer);
    this._bakeTimer = setTimeout(() => this._bakeIdentity(), 30);
  }

  _bakeIdentity() {
    const rs = this.avatarRoot?.userData.vipReal;
    if (!rs || !this.identity) return;
    const entry = AVATAR_3D_MODELS[this.currentModelId];
    rs.hairColor.setHex(entry?.hairTint ?? 0xffffff);
    if (entry?.scanned) { // age is real in the photo: no painted ageing
      rs.hairUniforms.uGrey.value = entry.hairGrey || 0;
      this.ageFactor = 0;
      const modelId = this.currentModelId;
      loadFaceMap(entry.faceMap).then((tex) => {
        if (this.currentModelId !== modelId) return;
        for (const h of rs.heads) {
          if (h.baked) { h.baked.map.dispose(); if (h.baked.ownsNormal) h.baked.normalMap.dispose(); h.baked = null; }
          h.mat.map = tex;
          h.mat.normalMap = h.orig.normalMap;
          h.mat.needsUpdate = true;
        }
        for (const m of rs.bodyMats) m.color.setRGB(1, 1, 1);
      }).catch((err) => console.warn("avatar-3d: face map failed", err));
      return;
    }
    const ageFactor = clamp(((this.identity.age ?? 40) - 40) / 38, 0, 1);
    rs.hairUniforms.uGrey.value = ageFactor * (this.identity.gender === "female" ? 0.8 : 1.0);
    this.ageFactor = clamp(((this.identity.age ?? 40) - 30) / 50, 0, 1);
    for (const h of rs.heads) {
      const baked = bakeIdentityMaps(h.orig, rs.landmarks, this.identity);
      const prev = h.baked;
      h.baked = baked;
      h.mat.map = baked ? baked.map : h.orig.map;
      h.mat.normalMap = baked ? baked.normalMap : h.orig.normalMap;
      if (!h.mat.roughnessMap) h.mat.roughness = 0.56 + 0.1 * this.ageFactor; // older skin is drier / less glossy
      h.mat.needsUpdate = true;
      if (prev) { prev.map.dispose(); if (prev.ownsNormal) prev.normalMap.dispose(); }
      // Neck / hands follow the head's skin tone (ratio is in sRGB; material colour is linear).
      const tr = baked?.toneRatio;
      for (const m of rs.bodyMats) m.color.setRGB(...(tr ? tr.map((v) => Math.pow(v, 2.2)) : [1, 1, 1]));
    }
  }

  /** Builds (once per GLB) physically-based replacements for every mesh plus facial landmarks. */
  _prepareRealism() {
    const root = this.avatarRoot;
    this._identityKey = ""; // new root (or shared root re-entered): identity must be re-applied to it
    if (root.userData.vipReal) { this._scheduleIdentityBake(); return; }
    const meshes = [];
    root.traverse((o) => { if (o.isMesh) meshes.push(o); });
    const orig = (m) => m.userData.vipOrigMaterial;
    const isEye = (m) => /eyeball|^eye_mesh$/i.test(m.name);
    const isTeeth = (m) => /teeth|tongue/i.test(m.name);
    const isHead = (m) => /head/i.test(m.name) && !/eye|teeth|lash/i.test(m.name);
    const isSkin = (m) => isHead(m) || (/body/i.test(m.name) && !/outfit|look/i.test(m.name));
    const head = meshes.find(isHead);
    let landmarks = null;
    try { landmarks = computeFaceLandmarks(head, meshes.filter(isEye)); } catch (err) {
      console.warn("avatar-3d: landmark fit failed", err);
    }
    const faceUniforms = createSkinUniforms(landmarks);
    const bodyUniforms = createSkinUniforms(null);
    bodyUniforms.uFlush = faceUniforms.uFlush;
    bodyUniforms.uPallor = faceUniforms.uPallor;
    const eyeUniforms = { uTear: faceUniforms.uTear };
    const hairUniforms = { uGrey: { value: 0 } };
    const hairColor = new THREE.Color(1, 1, 1);
    const heads = [];
    const eyeMats = [];
    const bodyMats = [];
    for (const m of meshes) {
      const o = orig(m);
      let mat;
      if (isSkin(m)) {
        mat = createSkinMaterial(o, isHead(m) ? faceUniforms : bodyUniforms, isHead(m));
        if (isHead(m)) heads.push({ mesh: m, orig: o, mat, baked: null });
        else bodyMats.push(mat);
      } else if (isEye(m)) { mat = createEyeMaterial(o, eyeUniforms); eyeMats.push(mat); }
      else if (/hair/i.test(m.name)) { mat = createHairMaterial(o, hairUniforms); mat.color = hairColor; }
      else if (isTeeth(m)) mat = createGenericMaterial(o, "teeth");
      else if (/lash|eyeao/i.test(m.name)) { mat = o.clone(); mat.envMapIntensity = 0.3; }
      else mat = createGenericMaterial(o, "cloth");
      m.userData.vipRealMaterial = mat;
      m.castShadow = !/lash|eyeao|eye/i.test(m.name);
      m.receiveShadow = !/lash|eye/i.test(m.name);
    }
    root.userData.vipReal = { landmarks, faceUniforms, hairUniforms, hairColor, heads, eyeMats, bodyMats };
    this._scheduleIdentityBake();
  }

  async loadModel(modelId = "avaturn") {
    const entry = AVATAR_3D_MODELS[modelId] || AVATAR_3D_MODELS.avaturn;
    if (this.currentModelId === entry.id && this.avatarRoot) return this;
    this.currentModelId = entry.id;
    this.baseModelId = entry.base || entry.id;
    this._loading = true;

    let gltfPromise = _gltfCache.get(entry.url);
    if (!gltfPromise) {
      gltfPromise = new Promise((resolve, reject) => {
        this.loader.load(entry.url, resolve, undefined, reject);
      });
      _gltfCache.set(entry.url, gltfPromise);
    }
    const gltf = await gltfPromise.finally(() => { this._loading = false; });
    if (this.destroyed) return this;

    // Remove previous avatar from scene
    if (this.avatarRoot) {
      this.scene.remove(this.avatarRoot);
    }
    this.morphMeshes = [];
    this.bones = {};
    this.restPose = {};
    this.origMaterials.clear();

    const root = gltf.scene;
    this.avatarRoot = root;
    this.scene.add(root);

    root.traverse((obj) => {
      if (obj.isMesh) {
        obj.frustumCulled = false;
        if (!obj.userData.vipOrigMaterial) obj.userData.vipOrigMaterial = obj.material;
        obj.material = obj.userData.vipOrigMaterial;
        this.origMaterials.set(obj, obj.material);
        // Ensure realistic PBR skin/eye rendering without harsh plastic shine
        if (obj.material && obj.material.isMeshStandardMaterial) {
          obj.material.envMapIntensity = 0.65;
          if (/head|skin/i.test(obj.name)) {
            obj.material.roughness = Math.max(0.48, obj.material.roughness || 0.55);
          }
        }
        if (obj.morphTargetDictionary && obj.morphTargetInfluences) {
          this.morphMeshes.push(obj);
        }
      }
      if (obj.isBone) {
        const nm = obj.name.replace(/^mixamorig:?/i, "");
        if (!this.bones[nm]) {
          this.bones[nm] = obj;
          // The GLB scene is shared between base rig and photo-scan entries: always restart from the file's pose.
          if (!obj.userData.vipRest) obj.userData.vipRest = obj.rotation.clone();
          obj.rotation.copy(obj.userData.vipRest);
          this.restPose[nm] = {
            x: obj.rotation.x,
            y: obj.rotation.y,
            z: obj.rotation.z,
          };
        }
      }
    });

    // Precompute flat morph bindings once per model load: zero Object.entries/array allocations per frame
    // and each unique morph name is spring-stepped once per frame (never double-stepped across Head/Teeth/Tongue).
    const byName = new Map();
    for (const mesh of this.morphMeshes) {
      const dict = mesh.morphTargetDictionary;
      const infl = mesh.morphTargetInfluences;
      for (const name of Object.keys(dict)) {
        let entry = byName.get(name);
        if (!entry) {
          const isViseme = name.startsWith("viseme_") || name === "jawOpen" || name === "mouthClose" || name === "tongueOut";
          const isBlink = name.startsWith("eyeBlink");
          entry = { name, omega: isBlink ? 32.0 : isViseme ? 24.0 : 12.0, targets: [] };
          byName.set(name, entry);
        }
        entry.targets.push({ infl, idx: dict[name] });
      }
    }
    this._morphBindings = Array.from(byName.values());

    // Relax T-pose/A-pose arms into natural seated GP consultation posture!
    this._applySeatedArmPose();
    root.updateMatrixWorld(true);

    // Auto-frame camera cleanly onto the avatar's real Head bone (chest-up 4:3 telehealth framing!)
    const headPos = new THREE.Vector3(0, 1.62, 0);
    if (this.bones.Head) {
      this.bones.Head.getWorldPosition(headPos);
    } else {
      const box = new THREE.Box3().setFromObject(root);
      headPos.set(0, box.max.y - 0.14, 0);
    }
    this.headCenterY = headPos.y;
    // Comfortable GP telehealth chest-up framing with full head & hair headroom
    const camY = headPos.y + 0.055;
    const lookY = headPos.y + 0.012;
    const camZ = this.baseModelId === "avatarsdk" ? 0.72 : 0.76;
    this.camera.position.set(headPos.x, camY, headPos.z + camZ);
    this.camera.lookAt(headPos.x, lookY, headPos.z);

    // Tight soft-shadow frustum around head & shoulders (neck/collar contact shadows)
    const sc = this.keyLight.shadow.camera;
    sc.left = -0.5; sc.right = 0.5; sc.top = 0.32; sc.bottom = -0.7; sc.near = 0.5; sc.far = 4.5;
    sc.updateProjectionMatrix();
    this.keyLight.target.position.copy(headPos);

    if (this.realism) this._prepareRealism();
    this.setRenderMode(this.renderMode);
    return this;
  }

  _applySeatedArmPose() {
    // Lower arms gently to seated resting position so sleeves look natural in chest-up video-call framing
    const setArm = (name, dx, dy, dz) => {
      const b = this.bones[name];
      const r = this.restPose[name];
      if (!b || !r) return;
      b.rotation.set(r.x + dx, r.y + dy, r.z + dz);
      this.restPose[name] = { x: b.rotation.x, y: b.rotation.y, z: b.rotation.z };
    };
    if (this.baseModelId === "brunette") {
      setArm("LeftArm", 1.15, 0.0, 0.08);
      setArm("RightArm", 1.15, 0.0, -0.08);
      setArm("LeftForeArm", 0.0, 0.0, 0.25);
      setArm("RightForeArm", 0.0, 0.0, -0.25);
    } else {
      setArm("LeftArm", 0.05, 0.0, 1.05);
      setArm("RightArm", 0.05, 0.0, -1.05);
    }
  }

  setRenderMode(mode = "photo") {
    this.renderMode = mode;
    for (const [mesh, orig] of this.origMaterials.entries()) {
      if (mode === "clay") mesh.material = this.clayMat;
      else if (mode === "normals") mesh.material = this.normalMat;
      else mesh.material = (this.realism && mesh.userData.vipRealMaterial) || orig;
    }
  }

  setLightingAngles(azimuthDeg = -38, elevationDeg = 24, warm = true) {
    const az = (azimuthDeg * Math.PI) / 180;
    const el = (elevationDeg * Math.PI) / 180;
    const dist = 2.1;
    this.keyLight.position.set(
      Math.sin(az) * Math.cos(el) * dist,
      this.headCenterY + Math.sin(el) * dist,
      Math.cos(az) * Math.cos(el) * dist
    );
    this.keyLight.color.setHex(warm ? 0xfff0dc : 0xdcebff);
  }

  setLightingPreset(preset = "fitted") {
    this.lightingPreset = preset;
    if (preset === "left_window") { this.setLightingAngles(-58, 18, true); this.keyLight.intensity = 2.6; this.fillLight.intensity = 0.65; }
    else if (preset === "right_rim") { this.setLightingAngles(62, 16, false); this.keyLight.intensity = 2.5; this.fillLight.intensity = 0.55; }
    else if (preset === "warm_lamp") { this.setLightingAngles(-34, 28, true); this.keyLight.color.setHex(0xffd4a3); this.keyLight.intensity = 2.4; }
    else if (preset === "cool_clinic") { this.setLightingAngles(12, 38, false); this.keyLight.color.setHex(0xd8ecff); this.keyLight.intensity = 2.1; this.fillLight.intensity = 1.1; }
    else if (preset === "overhead") { this.setLightingAngles(0, 72, true); this.keyLight.intensity = 2.5; this.fillLight.intensity = 0.55; }
    else if (this.realism) { this.setLightingAngles(-52, 26, true); this.keyLight.color.setHex(0xfff0de); this.keyLight.intensity = 2.15; this.fillLight.intensity = 0.90; }
    else { this.setLightingAngles(-38, 22, true); this.keyLight.color.setHex(0xfff2e0); this.keyLight.intensity = 2.15; this.fillLight.intensity = 0.90; }
    if (this.realism) {
      // IBL supplies the ambient/bounce; keep direct fill low so the face keeps its modelling.
      this.keyLight.intensity *= 1.2;
      this.fillLight.intensity *= 0.25;
      this.hemiLight.intensity = 0.16;
      this.rimLight.intensity = 1.4;
    } else {
      this.hemiLight.intensity = 1.05;
      this.rimLight.intensity = 0.78;
    }
  }

  /**
   * Drive all 52 ARKit blendshapes, 15 Oculus visemes (on Head + Teeth + Tongue + Eyeballs + Eyelashes),
   * and 3D skeletal bones (`Head`, `Neck`, `Spine2`, `LeftShoulder`, `RightShoulder`, `LeftEye`, `RightEye`).
   */
  renderFrame(dt, cur, visemeTargets, breathVal, shapeParams, identity) {
    if (this.destroyed || !this.avatarRoot) return;
    this._clock += dt;
    if (identity && this.realism) {
      const prev = this.identity;
      if (!prev || prev.age !== identity.age || prev.gender !== identity.gender || prev.name !== identity.name || prev.skinTone !== identity.skinTone) {
        this.setIdentity(identity);
      }
    }

    // 1. Map clinical FACS channels (`cur`) -> True 52 ARKit 3D blendshape targets (reuse target map)
    const t = this._targets;
    for (const k in t) t[k] = 0;
    const browAsym = cur.browAsym || 0;
    const speechAmt = visemeTargets._speechEnergy || 0;
    const speechMouthRelax = 1.0 - 0.58 * clamp(speechAmt * 1.4, 0, 1);

    // Eyebrows (true sculpted 3D brow muscles — ZERO eye stretching!)
    t.browInnerUp = clamp(cur.au1 * 0.92, 0, 1);
    t.browOuterUpLeft = clamp(cur.au2 * 0.85 + Math.max(0, -browAsym) * 0.85 - Math.max(0, browAsym) * 0.25, 0, 1);
    t.browOuterUpRight = clamp(cur.au2 * 0.85 + Math.max(0, browAsym) * 0.85 - Math.max(0, -browAsym) * 0.25, 0, 1);
    t.browDownLeft = clamp(cur.au4 * 0.85 + Math.max(0, browAsym) * 0.35 - Math.max(0, -browAsym) * 0.30, 0, 1);
    t.browDownRight = clamp(cur.au4 * 0.85 + Math.max(0, -browAsym) * 0.35 - Math.max(0, browAsym) * 0.30, 0, 1);

    // Eyelids & Eye Gaze (real 3D spherical eyeballs + curved 3D eyelids!)
    const blinkAmt = clamp(cur.blink + cur.au43 * 0.52, 0, 1);
    t.eyeBlinkLeft = blinkAmt;
    t.eyeBlinkRight = blinkAmt;
    t.eyeSquintLeft = clamp(cur.au7 * 0.72 + cur.au6 * 0.45, 0, 1);
    t.eyeSquintRight = clamp(cur.au7 * 0.72 + cur.au6 * 0.45, 0, 1);
    t.eyeWideLeft = clamp(cur.au5 * 0.78 * (1 - blinkAmt), 0, 1);
    t.eyeWideRight = clamp(cur.au5 * 0.78 * (1 - blinkAmt), 0, 1);

    // Eye gaze (blendshape + eye bone rotation)
    const gx = clamp(cur.gazeX || 0, -0.8, 0.8);
    const gy = clamp(cur.gazeY || 0, -0.6, 0.6);
    t.eyeLookOutLeft = Math.max(0, -gx) * 0.65;
    t.eyeLookInLeft = Math.max(0, gx) * 0.65;
    t.eyeLookInRight = Math.max(0, -gx) * 0.65;
    t.eyeLookOutRight = Math.max(0, gx) * 0.65;
    t.eyeLookUpLeft = Math.max(0, -gy) * 0.55;
    t.eyeLookUpRight = Math.max(0, -gy) * 0.55;
    t.eyeLookDownLeft = Math.max(0, gy) * 0.55;
    t.eyeLookDownRight = Math.max(0, gy) * 0.55;

    // Cheeks & Nose (real 3D zygomatic lift & pain wince!)
    t.cheekSquintLeft = clamp(cur.au6 * 0.82, 0, 1);
    t.cheekSquintRight = clamp(cur.au6 * 0.82, 0, 1);
    t.noseSneerLeft = clamp(cur.au9 * 0.85 + cur.au38 * 0.25, 0, 1);
    t.noseSneerRight = clamp(cur.au9 * 0.85 + cur.au38 * 0.25, 0, 1);

    // Mouth emotional expressions (gracefully relaxed during active phoneme visemes!)
    t.mouthSmileLeft = clamp((cur.au12 * 0.78 + cur.smirk * 0.82) * speechMouthRelax, 0, 1);
    t.mouthSmileRight = clamp((cur.au12 * 0.78 + cur.smirk * 0.14) * speechMouthRelax, 0, 1);
    t.mouthDimpleLeft = clamp((cur.au14 * 0.65 + cur.smirk * 0.45) * speechMouthRelax, 0, 1);
    t.mouthDimpleRight = clamp((cur.au14 * 0.45) * speechMouthRelax, 0, 1);
    t.mouthFrownLeft = clamp(cur.au15 * 0.80 * speechMouthRelax, 0, 1);
    t.mouthFrownRight = clamp(cur.au15 * 0.80 * speechMouthRelax, 0, 1);
    t.mouthStretchLeft = clamp(cur.au20 * 0.78 * speechMouthRelax, 0, 1);
    t.mouthStretchRight = clamp(cur.au20 * 0.78 * speechMouthRelax, 0, 1);
    t.mouthPressLeft = clamp(cur.au23 * 0.75 * speechMouthRelax, 0, 1);
    t.mouthPressRight = clamp(cur.au23 * 0.75 * speechMouthRelax, 0, 1);
    t.mouthShrugLower = clamp(cur.au17 * 0.70 * speechMouthRelax, 0, 1);
    t.mouthShrugUpper = clamp(cur.au17 * 0.35 * speechMouthRelax, 0, 1);
    t.mouthPucker = clamp((cur.au18 * 0.65 + (visemeTargets._pucker || 0) * 0.45), 0, 1);
    t.mouthFunnel = clamp((visemeTargets._funnel || 0) * 0.55, 0, 1);

    // Ageing at rest: heavier upper lids, slightly drooping mouth corners (realistic mode only)
    const ageF = this.realism ? (this.ageFactor || 0) : 0;
    if (ageF > 0) {
      t.eyeBlinkLeft = clamp(t.eyeBlinkLeft + 0.10 * ageF * (1 - blinkAmt), 0, 1);
      t.eyeBlinkRight = clamp(t.eyeBlinkRight + 0.10 * ageF * (1 - blinkAmt), 0, 1);
      t.mouthFrownLeft = clamp(t.mouthFrownLeft + 0.16 * ageF, 0, 1);
      t.mouthFrownRight = clamp(t.mouthFrownRight + 0.16 * ageF, 0, 1);
      t.mouthShrugLower = clamp(t.mouthShrugLower + 0.06 * ageF, 0, 1);
      // Thinner lips and slightly lower brows
      t.mouthRollUpper = clamp((t.mouthRollUpper || 0) + 0.14 * ageF, 0, 1);
      t.mouthRollLower = clamp((t.mouthRollLower || 0) + 0.10 * ageF, 0, 1);
      t.browDownLeft = clamp(t.browDownLeft + 0.10 * ageF, 0, 1);
      t.browDownRight = clamp(t.browDownRight + 0.10 * ageF, 0, 1);
    }

    // 2. Apply ALL 15 Oculus Speech Visemes (PP=lips touch, FF=teeth-on-lip, TH=tongue-to-upper-teeth, DD/nn=alveolar!)
    for (const vName of OCULUS_VISEMES) {
      const ovVal = this.visemeOverride?.[vName];
      t[vName] = clamp(ovVal !== undefined ? ovVal : (visemeTargets[vName] || 0), 0, 1);
    }

    // Reinforce key anatomical phoneme cues with companion ARKit targets for unmistakable clarity!
    const pp = t.viseme_PP || 0;
    const ff = t.viseme_FF || 0;
    const th = t.viseme_TH || 0;
    const nonSpeechJaw = clamp(cur.au26 || 0, 0, 0.55);
    const speechJaw = clamp((visemeTargets._jaw || 0), 0, 0.55);

    // Keep companions light: viseme_PP/FF already shape the lips, and stacking press/roll on top pushed the
    // lower lip up towards the nose.
    if (pp > 0.15) {
      t.mouthPressLeft = Math.max(t.mouthPressLeft || 0, pp * 0.18);
      t.mouthPressRight = Math.max(t.mouthPressRight || 0, pp * 0.18);
    }
    if (ff > 0.15) {
      t.mouthRollLower = Math.max(t.mouthRollLower || 0, ff * 0.22);
      t.mouthUpperUpLeft = Math.max(t.mouthUpperUpLeft || 0, ff * 0.18);
      t.mouthUpperUpRight = Math.max(t.mouthUpperUpRight || 0, ff * 0.18);
    }
    if (th > 0.15) {
      t.tongueOut = Math.max(t.tongueOut || 0, th * 0.42);
    }
    t.jawOpen = clamp(Math.max(nonSpeechJaw, speechJaw) * (1.0 - 0.85 * pp), 0, 0.65);
    // mouthClose only cancels jaw opening (ARKit convention); on a shut jaw it drives the lower lip up through
    // the upper one. So it may never exceed the jaw that is actually open.
    if (pp > 0.15) t.mouthClose = Math.min(pp, t.jawOpen);

    // 3. Integrate every unique morph target once via critically-damped 2nd-order springs (zero allocations!)
    const bindings = this._morphBindings;
    const mCur = this.morphCur;
    const mVel = this.morphVel;
    for (let i = 0; i < bindings.length; i++) {
      const b = bindings[i];
      const name = b.name;
      const targetVal = t[name] || 0;
      const prevP = mCur[name] || 0;
      const prevV = mVel[name] || 0;
      const omega = b.omega;
      const f = 1 + 2 * dt * omega;
      const oo = omega * omega;
      const hoo = dt * oo;
      const hhoo = dt * hoo;
      const detInv = 1 / (f + hhoo);
      let np = (f * prevP + dt * prevV + hhoo * targetVal) * detInv;
      const nv = (prevV + hoo * (targetVal - prevP)) * detInv;
      if (np < 0) np = 0;
      else if (np > 1) np = 1;
      mCur[name] = np;
      mVel[name] = nv;
      const targets = b.targets;
      for (let j = 0; j < targets.length; j++) {
        targets[j].infl[targets[j].idx] = np;
      }
    }

    // 4. Drive True 3D Skeletal Bones (Head, Neck, Spine2, Shoulders, Eyeballs!)
    // Realistic mode adds a tiny non-periodic postural sway (people never hold their head still)
    const tc = this._clock;
    const sway = this.realism ? 1 : 0;
    const swayYaw = sway * (0.55 * Math.sin(tc * 0.37) + 0.3 * Math.sin(tc * 0.91 + 1.3));
    const swayPitch = sway * (0.4 * Math.sin(tc * 0.29 + 2.1) + 0.2 * Math.sin(tc * 1.13));
    const swayRoll = sway * (0.35 * Math.sin(tc * 0.23 + 0.7));
    const yawRad = THREE.MathUtils.degToRad(clamp((cur.yaw || 0) + swayYaw, -24, 24));
    const pitchRad = THREE.MathUtils.degToRad(clamp(-(cur.pitch || 0) + swayPitch, -18, 18));
    const rollRad = THREE.MathUtils.degToRad(clamp(-(cur.roll || 0) + swayRoll, -16, 16));

    if (this.bones.Neck && this.restPose.Neck) {
      this.bones.Neck.rotation.set(
        this.restPose.Neck.x + pitchRad * 0.38,
        this.restPose.Neck.y + yawRad * 0.38,
        this.restPose.Neck.z + rollRad * 0.35
      );
    }
    if (this.bones.Head && this.restPose.Head) {
      this.bones.Head.rotation.set(
        this.restPose.Head.x + pitchRad * 0.62,
        this.restPose.Head.y + yawRad * 0.62,
        this.restPose.Head.z + rollRad * 0.65
      );
      // Subtle 3D identity head width/scale tuning from alpha
      if (shapeParams) {
        this.bones.Head.scale.set(
          1.0 + 0.06 * (shapeParams.width || 0),
          1.0 + 0.04 * (shapeParams.jaw || 0),
          1.0 + 0.05 * (shapeParams.nose || 0)
        );
      }
    }
    if (this.bones.Spine2 && this.restPose.Spine2) {
      const leanRad = clamp(cur.lean || 0, -0.5, 0.6) * 0.14 + (cur.chestGuard || 0) * 0.06;
      const breathPitch = (breathVal || 0) * 0.014;
      this.bones.Spine2.rotation.set(
        this.restPose.Spine2.x + leanRad - breathPitch,
        this.restPose.Spine2.y + yawRad * 0.10,
        this.restPose.Spine2.z
      );
    }
    if (this.bones.LeftShoulder && this.restPose.LeftShoulder) {
      const liftL = (cur.shrugL || 0) * 0.18 + (cur.shoulderTension || 0) * 0.05 + (breathVal || 0) * 0.015;
      this.bones.LeftShoulder.rotation.z = this.restPose.LeftShoulder.z - liftL;
    }
    if (this.bones.RightShoulder && this.restPose.RightShoulder) {
      const liftR = (cur.shrugR || 0) * 0.18 + (cur.shoulderTension || 0) * 0.05 + (breathVal || 0) * 0.015;
      this.bones.RightShoulder.rotation.z = this.restPose.RightShoulder.z + liftR;
    }

    // Subtle 3D camera lean/presence
    const baseCamZ = this.baseModelId === "avatarsdk" ? 0.72 : 0.76;
    this.camera.position.z = lerp(this.camera.position.z, baseCamZ - clamp(cur.lean || 0, -0.4, 0.5) * 0.06, 1 - Math.exp(-dt * 3));

    const rs = this.realism && this.avatarRoot.userData.vipReal;
    if (rs) {
      const u = rs.faceUniforms;
      u.uFlush.value = clamp(cur.flush || 0, 0, 1);
      u.uPallor.value = clamp(cur.pallor || 0, 0, 1);
      u.uTear.value = clamp(cur.tearFilm || 0, 0, 1);
      for (const m of rs.eyeMats) m.clearcoatRoughness = 0.04 - 0.03 * u.uTear.value;
      this.post.render(this.renderer, this.scene, this.camera, this._clock);
    } else {
      this.renderer.render(this.scene, this.camera);
    }
  }

  destroy() {
    this.destroyed = true;
    clearTimeout(this._bakeTimer);
    this.post?.dispose();
    this.envMap?.dispose();
    Object.values(this._backdrops || {}).forEach((t) => t instanceof THREE.Texture && t.dispose());
    this.renderer.dispose();
  }
}
