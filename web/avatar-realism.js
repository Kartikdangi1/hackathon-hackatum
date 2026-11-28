/**
 * VIP photoreal pass for the 3D patient rigs (`web/avatar-realism.js`).
 *
 * Used by `avatar-3d.js` when `realism` is on (default):
 * - studio IBL environment (procedural "room" baked through PMREM, no HDR download)
 * - physically-based skin: wrap-lit diffuse as a cheap subsurface approximation, sheen (peach fuzz),
 *   thin clearcoat (skin oil), T-zone roughness, live flush / pallor / tear-reddening masks
 * - wet eyes (clearcoat cornea), anisotropic-ish hair with greying uniform
 * - procedural ageing baked into the head albedo + normal maps (wrinkles, eye bags, age spots,
 *   greying / receding hair, skin tone), placed from facial landmarks found on the mesh itself
 * - blurred consultation-room backdrop and a webcam post pass (grade, vignette, grain, fringing)
 *
 * Everything is generated at runtime; no external assets.
 */

import * as THREE from "/static/vendor/three/three.module.min.js";

const clamp01 = (v) => Math.max(0, Math.min(1, v));
const smooth = (a, b, x) => { const t = clamp01((x - a) / (b - a)); return t * t * (3 - 2 * t); };

export function hashString(s = "") {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Skin tones (sRGB 0..255) selectable through `identity.skinTone`. */
export const SKIN_TONES = {
  light: [236, 200, 182],
  fair: [226, 178, 152],
  medium: [200, 146, 112],
  olive: [182, 136, 98],
  brown: [142, 96, 68],
  dark: [96, 64, 46],
};

// ---------------------------------------------------------------------------------------------
// Environment + backdrop
// ---------------------------------------------------------------------------------------------

/** Procedural consultation-room light probe: window key left, soft fill right, ceiling panel, warm back wall. */
export function createStudioEnvironment(renderer) {
  const scene = new THREE.Scene();
  const disposables = [];
  const add = (geo, color, intensity, pos, look = new THREE.Vector3(0, 1.6, 0), side = THREE.FrontSide) => {
    const mat = new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(intensity), side });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.position.copy(pos);
    if (look) mesh.lookAt(look);
    scene.add(mesh);
    disposables.push(geo, mat);
    return mesh;
  };
  add(new THREE.BoxGeometry(9, 5, 9), 0x8a7f74, 0.32, new THREE.Vector3(0, 2.0, 0), null, THREE.BackSide);
  add(new THREE.PlaneGeometry(9, 9), 0x3a3028, 0.6, new THREE.Vector3(0, -0.45, 0), new THREE.Vector3(0, 1, 0));
  add(new THREE.PlaneGeometry(2.6, 2.2), 0xfff1e2, 7.5, new THREE.Vector3(-3.2, 2.1, 2.4));   // window key
  add(new THREE.PlaneGeometry(2.2, 1.8), 0xe4eeff, 0.9, new THREE.Vector3(3.3, 1.9, 2.2));    // bounce fill
  add(new THREE.PlaneGeometry(3.0, 1.0), 0xffffff, 2.0, new THREE.Vector3(0, 4.4, 0.6), new THREE.Vector3(0, 0, 0.6)); // ceiling
  add(new THREE.PlaneGeometry(2.0, 1.4), 0xffd9b0, 1.6, new THREE.Vector3(-0.8, 2.4, -4.2));  // warm back rim
  const pmrem = new THREE.PMREMGenerator(renderer);
  const target = pmrem.fromScene(scene, 0.03);
  pmrem.dispose();
  disposables.forEach((d) => d.dispose());
  return target.texture;
}

/** Office photo cover-fitted to the camera aspect, optionally pre-blurred (shallow depth of field). */
export function createBlurredBackdrop(url, aspect, blurPx = 6) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const W = blurPx > 0 ? 768 : 1280;
      const H = Math.round(W / aspect);
      const cv = document.createElement("canvas");
      cv.width = W; cv.height = H;
      const ctx = cv.getContext("2d");
      const s = Math.max(W / img.width, H / img.height) * (blurPx > 0 ? 1.08 : 1); // overscan hides blurred edges
      const dw = img.width * s, dh = img.height * s;
      if (blurPx > 0) ctx.filter = `blur(${blurPx}px) saturate(0.92) brightness(0.96)`;
      ctx.drawImage(img, (W - dw) / 2, (H - dh) / 2, dw, dh);
      const tex = new THREE.CanvasTexture(cv);
      tex.colorSpace = THREE.SRGBColorSpace;
      resolve(tex);
    };
    img.onerror = reject;
    img.src = url;
  });
}

// ---------------------------------------------------------------------------------------------
// Webcam post pass
// ---------------------------------------------------------------------------------------------

const POST_VERT = /* glsl */ `
varying vec2 vUv;
void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

const POST_FRAG = /* glsl */ `
uniform sampler2D tDiffuse;
uniform float uTime;
uniform vec2 uRes;
uniform float uGrain;
uniform float uVignette;
varying vec2 vUv;
float hash(vec2 p) { vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
void main() {
  vec2 c = vUv - 0.5;
  float r2 = dot(c, c);
  vec2 off = c * r2 * 0.012;                       // faint lateral chromatic fringing toward the edges
  vec3 col = vec3(texture2D(tDiffuse, vUv + off).r, texture2D(tDiffuse, vUv).g, texture2D(tDiffuse, vUv - off).b);
  gl_FragColor = vec4(col, 1.0);
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
  vec3 g = gl_FragColor.rgb;
  float l = dot(g, vec3(0.2126, 0.7152, 0.0722));
  g = mix(vec3(l), g, 0.93);                       // consumer-webcam saturation
  g *= vec3(1.015, 1.0, 0.975);                    // slightly warm white balance
  g = 0.028 + g * 0.972;                           // lifted blacks
  g = mix(g, g * g * (3.0 - 2.0 * g), 0.12);       // gentle S-curve
  g *= 1.0 - uVignette * smoothstep(0.10, 0.62, r2 * 1.6);
  float n = hash(vUv * uRes + fract(uTime * 7.31) * 517.0) - 0.5;
  g += n * uGrain * (1.15 - l);                    // sensor noise, stronger in shadows
  gl_FragColor = vec4(clamp(g, 0.0, 1.0), 1.0);
}`;

export class VideoCallPost {
  constructor() {
    this.target = new THREE.WebGLRenderTarget(2, 2, { type: THREE.HalfFloatType, samples: 4 });
    this.material = new THREE.ShaderMaterial({
      uniforms: {
        tDiffuse: { value: this.target.texture },
        uTime: { value: 0 },
        uRes: { value: new THREE.Vector2(2, 2) },
        uGrain: { value: 0.035 },
        uVignette: { value: 0.32 },
      },
      vertexShader: POST_VERT,
      fragmentShader: POST_FRAG,
      depthTest: false,
      depthWrite: false,
    });
    this.scene = new THREE.Scene();
    this.scene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.material));
    this.camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    this._size = new THREE.Vector2();
  }

  render(renderer, scene, camera, timeSec) {
    renderer.getDrawingBufferSize(this._size);
    if (this.target.width !== this._size.x || this.target.height !== this._size.y) {
      this.target.setSize(this._size.x, this._size.y);
      this.material.uniforms.uRes.value.copy(this._size);
    }
    renderer.setRenderTarget(this.target);
    renderer.render(scene, camera);
    renderer.setRenderTarget(null);
    this.material.uniforms.uTime.value = timeSec;
    renderer.render(this.scene, this.camera);
  }

  dispose() {
    this.target.dispose();
    this.material.dispose();
  }
}

// ---------------------------------------------------------------------------------------------
// Facial landmarks in UV space (both rigs use front-projected face UVs)
// ---------------------------------------------------------------------------------------------

/** Skinned world positions in the current skeleton pose, with morph targets neutralised. */
function meshWorldVertices(mesh, step = 1) {
  const pos = mesh.geometry.attributes.position;
  const out = [];
  const v = new THREE.Vector3();
  const infl = mesh.morphTargetInfluences;
  const saved = infl ? infl.slice() : null;
  if (infl) infl.fill(0);
  mesh.skeleton?.update();
  for (let i = 0; i < pos.count; i += step) {
    mesh.getVertexPosition(i, v);
    v.applyMatrix4(mesh.matrixWorld);
    out.push(v.x, v.y, v.z, i);
  }
  if (saved) saved.forEach((x, i) => { infl[i] = x; });
  return out;
}

/**
 * Finds eyes + mouth on the head mesh and fits an affine world(x,y) -> uv map over the front of the face.
 * Returns `{ eyeL, eyeR, mouth, d, m }` in UV (d = inter-ocular distance, m = eye-line-to-mouth distance).
 */
export function computeFaceLandmarks(head, eyeMeshes) {
  if (!head?.geometry?.attributes?.uv || !eyeMeshes.length) return null;
  head.updateMatrixWorld(true);
  const eyePts = eyeMeshes.flatMap((m) => meshWorldVertices(m, 3));
  if (!eyePts.length) return null;
  const hv = meshWorldVertices(head, 1);
  let minX = Infinity, maxX = -Infinity;
  for (let i = 0; i < hv.length; i += 4) { minX = Math.min(minX, hv[i]); maxX = Math.max(maxX, hv[i]); }
  const midX = (minX + maxX) / 2;
  const acc = [[0, 0, 0, 0], [0, 0, 0, 0]];
  for (let i = 0; i < eyePts.length; i += 4) {
    const a = acc[eyePts[i] < midX ? 0 : 1];
    a[0] += eyePts[i]; a[1] += eyePts[i + 1]; a[2] += eyePts[i + 2]; a[3]++;
  }
  if (!acc[0][3] || !acc[1][3]) return null;
  const eyeW = acc.map((a) => new THREE.Vector3(a[0] / a[3], a[1] / a[3], a[2] / a[3]));
  const eyeMidW = eyeW[0].clone().add(eyeW[1]).multiplyScalar(0.5);
  const iod = eyeW[0].distanceTo(eyeW[1]);

  // Lip line sits ~1 inter-ocular distance below the eye line (anthropometric average; teeth meshes
  // are unreliable because they include gums / jaw geometry).
  const mouthW = new THREE.Vector3(eyeMidW.x, eyeMidW.y - iod * 0.98, eyeMidW.z);

  // UV of a landmark = median UV of the k head vertices closest to it in the frontal (x,y) plane,
  // restricted to surface in front of it (eyelids around the eyes, lips around the mouth).
  const uv = head.geometry.attributes.uv;
  const median = (arr) => { const a = arr.slice().sort((x, y) => x - y); return a[a.length >> 1]; };
  const toUV = (w, accept = () => true, k = 24) => {
    const best = [];
    for (let i = 0; i < hv.length; i += 4) {
      if (hv[i + 2] < w.z - iod * 0.05 || !accept(hv[i + 3])) continue;
      const d2 = (hv[i] - w.x) ** 2 + (hv[i + 1] - w.y) ** 2;
      if (best.length < k || d2 < best[best.length - 1][0]) {
        best.push([d2, hv[i + 3]]);
        best.sort((a, b) => a[0] - b[0]);
        if (best.length > k) best.pop();
      }
    }
    // Median rejects stray UV islands (mouth bag, eyelid interiors) that sit close in 3D.
    return new THREE.Vector2(median(best.map((b) => uv.getX(b[1]))), median(best.map((b) => uv.getY(b[1]))));
  };
  const e0 = toUV(eyeW[0]), e1 = toUV(eyeW[1]);
  const [eyeL, eyeR] = e0.x <= e1.x ? [e0, e1] : [e1, e0];
  const du = Math.abs(eyeR.x - eyeL.x), uMid = (eyeL.x + eyeR.x) / 2;
  const mouth = toUV(mouthW, (idx) => Math.abs(uv.getX(idx) - uMid) < du * 1.5);
  const mid = eyeL.clone().add(eyeR).multiplyScalar(0.5);
  const d = eyeL.distanceTo(eyeR);
  const m = mid.distanceTo(mouth);
  if (!(d > 0.02 && d < 0.6 && m > 0.02 && m < 0.8)) return null;
  return { eyeL, eyeR, mouth, d, m };
}

/** Face frame helpers: P(a,b) in inter-ocular units around the eye midpoint, Q(a,t) with t in eye-to-mouth units. */
function faceFrame(lm) {
  const mid = lm.eyeL.clone().add(lm.eyeR).multiplyScalar(0.5);
  const ex = lm.eyeR.clone().sub(lm.eyeL).normalize();
  const ey = lm.mouth.clone().sub(mid).normalize();
  const P = (a, b) => mid.clone().addScaledVector(ex, a * lm.d).addScaledVector(ey, b * lm.d);
  const Q = (a, t) => mid.clone().addScaledVector(ex, a * lm.d).addScaledVector(ey, t * lm.m);
  return { mid, ex, ey, P, Q };
}

// ---------------------------------------------------------------------------------------------
// Materials
// ---------------------------------------------------------------------------------------------

const SKIN_PARS = /* glsl */ `
uniform float uFlush;
uniform float uPallor;
uniform float uTear;
uniform float uFaceMask;
uniform vec2 uEyeL;
uniform vec2 uEyeR;
uniform vec2 uMouth;
uniform float uFaceD;
uniform vec3 uSkinWrap;
float vipBlob(vec2 p, vec2 c, float r) { vec2 q = (p - c) / r; return exp(-dot(q, q)); }
`;

const SKIN_MAP = /* glsl */ `
float vipTzone = 0.0;
float vipEyeRing = 0.0;
#ifdef USE_MAP
{
  vec2 fuv = vMapUv;
  vec2 mid = 0.5 * (uEyeL + uEyeR);
  vec2 down = uMouth - mid;
  vec2 side = uEyeR - mid;
  float d = uFaceD;
  float cheeks = vipBlob(fuv, uEyeL + down * 0.62 - side * 0.25, d * 0.42) + vipBlob(fuv, uEyeR + down * 0.62 + side * 0.25, d * 0.42);
  float nose = vipBlob(fuv, mid + down * 0.5, d * 0.24);
  float forehead = vipBlob(fuv, mid - down * 0.85, d * 0.7);
  float ring = vipBlob(fuv, uEyeL + down * 0.08, d * 0.30) + vipBlob(fuv, uEyeR + down * 0.08, d * 0.30);
  float core = vipBlob(fuv, uEyeL, d * 0.14) + vipBlob(fuv, uEyeR, d * 0.14);
  vipEyeRing = clamp(ring - core * 1.5, 0.0, 1.0) * uFaceMask;
  vipTzone = clamp(nose + forehead * 0.7, 0.0, 1.0) * uFaceMask;
  float flushMask = clamp(cheeks + nose * 0.8 + forehead * 0.25, 0.0, 1.0) * uFaceMask + 0.12;
  diffuseColor.rgb *= mix(vec3(1.0), vec3(1.10, 0.80, 0.78), clamp(uFlush * flushMask, 0.0, 1.0));
  diffuseColor.rgb *= mix(vec3(1.0), vec3(1.05, 0.84, 0.85), clamp(uTear * vipEyeRing * 0.9, 0.0, 1.0));
  float l = dot(diffuseColor.rgb, vec3(0.3, 0.59, 0.11));
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(l) * vec3(1.02, 1.04, 1.0) * 1.08, clamp(uPallor * 0.5, 0.0, 0.6));
}
#endif
`;

function patchSkinShader(shader, uniforms) {
  Object.assign(shader.uniforms, uniforms);
  shader.fragmentShader = shader.fragmentShader
    .replace("#include <common>", `#include <common>\n${SKIN_PARS}`)
    .replace("#include <map_fragment>", `#include <map_fragment>\n${SKIN_MAP}`)
    .replace("#include <roughnessmap_fragment>",
      "#include <roughnessmap_fragment>\nroughnessFactor *= mix(1.0, 0.8, vipTzone) * mix(1.0, 0.4, clamp(uTear * vipEyeRing, 0.0, 1.0));")
    .replace("#include <lights_physical_pars_fragment>", THREE.ShaderChunk.lights_physical_pars_fragment.replace(
      "reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );",
      // Wrap lighting per channel: red light scatters further under the skin -> soft warm terminator.
      `vec3 vipWrap = saturate( ( vec3( dot( geometryNormal, directLight.direction ) ) + uSkinWrap ) / ( 1.0 + uSkinWrap ) );
       reflectedLight.directDiffuse += vipWrap * directLight.color * BRDF_Lambert( material.diffuseColor );`));
}

/** Skin uniforms shared by head + body materials of one avatar. */
export function createSkinUniforms(lm) {
  return {
    uFlush: { value: 0 },
    uPallor: { value: 0 },
    uTear: { value: 0 },
    uFaceMask: { value: lm ? 1 : 0 },
    uEyeL: { value: lm ? lm.eyeL.clone() : new THREE.Vector2(-9, -9) },
    uEyeR: { value: lm ? lm.eyeR.clone() : new THREE.Vector2(-9, -9) },
    uMouth: { value: lm ? lm.mouth.clone() : new THREE.Vector2(-9, -8) },
    uFaceD: { value: lm ? lm.d : 0.1 },
    uSkinWrap: { value: new THREE.Vector3(0.38, 0.14, 0.07) },
  };
}

function copyCommon(dst, src) {
  for (const k of ["map", "normalMap", "aoMap", "alphaMap", "side", "transparent", "alphaTest", "opacity", "depthWrite", "name"]) {
    if (src[k] !== undefined && src[k] !== null) dst[k] = src[k];
  }
  if (src.normalScale) dst.normalScale.copy(src.normalScale);
  if (src.color) dst.color.copy(src.color);
  return dst;
}

export function createSkinMaterial(orig, uniforms, isFace) {
  const m = copyCommon(new THREE.MeshPhysicalMaterial(), orig);
  m.metalness = 0;
  m.roughness = 0.56;
  if (orig.roughnessMap) { m.roughnessMap = orig.roughnessMap; m.roughness = 0.9; }
  m.specularIntensity = 0.55;
  m.specularColor.setRGB(1, 0.98, 0.96);
  m.sheen = 0.28;
  m.sheenRoughness = 0.55;
  m.sheenColor.setRGB(0.9, 0.78, 0.72);
  m.clearcoat = 0.06;
  m.clearcoatRoughness = 0.42;
  m.envMapIntensity = 0.6;
  m.onBeforeCompile = (shader) => patchSkinShader(shader, uniforms);
  m.customProgramCacheKey = () => (isFace ? "vip-skin-face" : "vip-skin-body");
  m.userData.vipSkin = true;
  return m;
}

export function createEyeMaterial(orig, eyeUniforms) {
  const m = copyCommon(new THREE.MeshPhysicalMaterial(), orig);
  m.metalness = 0;
  m.roughness = 0.28;
  m.specularIntensity = 1;
  m.ior = 1.376;
  m.clearcoat = 1;
  m.clearcoatRoughness = 0.04;
  m.envMapIntensity = 1.25;
  m.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, eyeUniforms);
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nuniform float uTear;")
      // Tear film: slightly bloodshot, glossier.
      .replace("#include <map_fragment>", "#include <map_fragment>\ndiffuseColor.rgb *= mix(vec3(1.0), vec3(1.0, 0.9, 0.9), uTear * 0.6);");
  };
  m.customProgramCacheKey = () => "vip-eye";
  return m;
}

export function createHairMaterial(orig, hairUniforms) {
  const m = copyCommon(new THREE.MeshPhysicalMaterial(), orig);
  m.metalness = 0;
  m.roughness = 0.5;
  m.specularIntensity = 0.6;
  m.sheen = 0.6;
  m.sheenRoughness = 0.4;
  m.sheenColor.setRGB(0.55, 0.45, 0.38);
  m.anisotropy = 0.55;
  m.envMapIntensity = 0.8;
  m.onBeforeCompile = (shader) => {
    Object.assign(shader.uniforms, hairUniforms);
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nuniform float uGrey;")
      .replace("#include <map_fragment>", `#include <map_fragment>
#ifdef USE_MAP
{
  float hl = dot(diffuseColor.rgb, vec3(0.3, 0.59, 0.11));
  float strand = fract(sin(dot(floor(vMapUv * vec2(900.0, 90.0)), vec2(12.9898, 78.233))) * 43758.5453);
  vec3 grey = vec3(0.34 + hl * 1.5) * vec3(1.0, 0.985, 0.96);
  diffuseColor.rgb = mix(diffuseColor.rgb, grey, clamp(uGrey * 1.25 - strand * 0.45, 0.0, 1.0));
}
#endif`);
  };
  m.customProgramCacheKey = () => "vip-hair";
  return m;
}

/** Cloth / teeth: just give back the specular response the GLB zeroed out. */
export function createGenericMaterial(orig, kind) {
  const m = copyCommon(new THREE.MeshPhysicalMaterial(), orig);
  m.metalness = 0;
  if (orig.roughnessMap) m.roughnessMap = orig.roughnessMap;
  m.roughness = kind === "teeth" ? 0.32 : 0.86;
  m.specularIntensity = kind === "teeth" ? 0.7 : 0.25;
  m.sheen = kind === "cloth" ? 0.35 : 0;
  m.sheenRoughness = 0.7;
  m.envMapIntensity = kind === "teeth" ? 0.6 : 0.9;
  return m;
}

// ---------------------------------------------------------------------------------------------
// Procedural ageing / identity bake (head albedo + normal map)
// ---------------------------------------------------------------------------------------------

function imageToCanvas(img, maxSize = 1024) {
  const s = Math.min(1, maxSize / Math.max(img.width, img.height));
  const cv = document.createElement("canvas");
  cv.width = Math.round(img.width * s);
  cv.height = Math.round(img.height * s);
  cv.getContext("2d", { willReadFrequently: true }).drawImage(img, 0, 0, cv.width, cv.height);
  return cv;
}

function drawWrinkles(ctx, W, H, lm, age, gender, rnd) {
  const { P, Q } = faceFrame(lm);
  const px = (p) => [p.x * W, p.y * H];
  const unit = lm.d * W;
  const female = gender === "female" ? 0.8 : 1.0;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.strokeStyle = "#fff";
  const line = (pts, width, alpha) => {
    if (alpha <= 0.01) return;
    ctx.globalAlpha = clamp01(alpha * 0.45); // subtle: age reads through shading, not strokes
    ctx.lineWidth = Math.max(1, width * 1.25 * unit);
    ctx.beginPath();
    const p0 = px(pts[0]);
    ctx.moveTo(p0[0], p0[1]);
    for (let i = 1; i < pts.length - 1; i++) {
      const a = px(pts[i]), b = px(pts[i + 1]);
      ctx.quadraticCurveTo(a[0], a[1], (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
    }
    const pl = px(pts[pts.length - 1]);
    ctx.lineTo(pl[0], pl[1]);
    ctx.stroke();
  };
  const j = (s = 0.02) => (rnd() - 0.5) * 2 * s;

  // Forehead lines
  const kF = smooth(42, 85, age) * female;
  for (let i = 0; i < 4; i++) {
    const b = -0.62 - i * 0.16 + j(0.02);
    const half = 0.62 - i * 0.04 + j(0.06);
    const pts = [];
    for (let k = 0; k <= 6; k++) {
      const a = -half + (2 * half * k) / 6;
      pts.push(P(a, b + Math.sin(a * 3.1 + i) * 0.025 + a * a * 0.05 + j(0.008)));
    }
    line(pts, 0.022, kF * (0.75 - i * 0.12));
  }
  // Glabellar "11" lines
  const kG = smooth(48, 85, age) * female;
  for (const s of [-1, 1]) line([P(s * 0.06, -0.22), P(s * 0.075, -0.36), P(s * 0.1, -0.5)], 0.02, kG * 0.7);
  // Crow's feet
  const kC = smooth(45, 82, age);
  for (const s of [-1, 1]) {
    for (const b0 of [-0.1, -0.02, 0.07, 0.15]) {
      line([P(s * 0.84, b0 * 0.6), P(s * 0.96, b0 * 0.9 + j(0.01)), P(s * 1.08, b0 * 1.4 + j(0.02))], 0.016, kC * 0.6);
    }
  }
  // Lower lid crease + tear trough
  const kB = 0.15 + 0.6 * smooth(45, 82, age);
  const kT = smooth(50, 85, age);
  for (const s of [-1, 1]) {
    line([P(s * 0.3, 0.17), P(s * 0.5, 0.25), P(s * 0.72, 0.18)], 0.018, kB * 0.45);
    line([P(s * 0.22, 0.2), P(s * 0.38, 0.36), P(s * 0.6, 0.42)], 0.024, kT * 0.55);
  }
  // Nasolabial folds
  const kN = smooth(38, 85, age);
  for (const s of [-1, 1]) line([Q(s * 0.3, 0.5), Q(s * 0.44, 0.74), Q(s * 0.52, 0.98), Q(s * 0.55, 1.1)], 0.032, kN * 0.8);
  // Marionette lines + chin crease
  const kM = smooth(58, 88, age);
  for (const s of [-1, 1]) line([Q(s * 0.43, 1.08), Q(s * 0.45, 1.24), Q(s * 0.5, 1.42)], 0.026, kM * 0.7);
  line([Q(-0.24, 1.32), Q(0, 1.36), Q(0.24, 1.32)], 0.024, kM * 0.45);
  // Perioral lip lines
  const kL = smooth(65, 92, age);
  for (let i = 0; i < 7; i++) {
    const a = -0.27 + i * 0.09 + j(0.015);
    line([Q(a, 0.8 + j(0.02)), Q(a * 1.05, 0.9)], 0.008, kL * 0.5);
  }
  // Neck rings
  const kK = smooth(55, 88, age);
  for (const t of [2.05, 2.35, 2.65]) line([Q(-0.95, t + 0.06), Q(0, t), Q(0.95, t + 0.06)], 0.03, kK * 0.35);
  ctx.globalAlpha = 1;
}

function sampleAvg(data, W, H, cx, cy, r) {
  let s = [0, 0, 0], n = 0;
  for (let y = Math.max(0, cy - r); y < Math.min(H, cy + r); y += 2) {
    for (let x = Math.max(0, cx - r); x < Math.min(W, cx + r); x += 2) {
      const i = (y * W + x) * 4;
      s[0] += data[i]; s[1] += data[i + 1]; s[2] += data[i + 2]; n++;
    }
  }
  return n ? s.map((v) => v / n / 255) : [0.8, 0.6, 0.5];
}

/**
 * Bakes age, greying, receding hairline and skin tone into new head maps.
 * `identity`: { age, gender, name, skinTone? (key of SKIN_TONES) }. Returns { map, normalMap } textures.
 */
export function bakeIdentityMaps(origMat, lm, identity) {
  const age = identity.age ?? 40;
  const gender = identity.gender || "male";
  const rnd = mulberry32(hashString(`${identity.name || ""}|${gender}`));
  const baseImg = origMat.map?.image;
  if (!baseImg || !lm) return null;
  const base = imageToCanvas(baseImg);
  const W = base.width, H = base.height;
  const { P, Q } = faceFrame(lm);
  const unit = lm.d * W;
  const at = (p) => [Math.round(p.x * W), Math.round(p.y * H)];

  // 1. Wrinkle depth field (white = groove)
  const depthCv = document.createElement("canvas");
  depthCv.width = W; depthCv.height = H;
  const dctx = depthCv.getContext("2d", { willReadFrequently: true });
  dctx.fillStyle = "#000";
  dctx.fillRect(0, 0, W, H);
  dctx.filter = `blur(${Math.max(1.5, W / 200)}px)`;
  drawWrinkles(dctx, W, H, lm, age, gender, rnd);
  const depth = dctx.getImageData(0, 0, W, H).data;

  // 2. Exclusion mask for hair detection (eyes, nostrils, lips stay untouched)
  const exCv = document.createElement("canvas");
  exCv.width = W; exCv.height = H;
  const ectx = exCv.getContext("2d", { willReadFrequently: true });
  ectx.fillStyle = "#fff";
  const ell = (p, rx, ry) => { const [x, y] = at(p); ectx.beginPath(); ectx.ellipse(x, y, rx * unit, ry * unit, 0, 0, Math.PI * 2); ectx.fill(); };
  ectx.filter = `blur(${Math.max(1, W / 300)}px)`;
  ell(lm.eyeL, 0.24, 0.13); ell(lm.eyeR, 0.24, 0.13);
  ell(Q(0, 0.64), 0.17, 0.07);   // nostrils
  ell(Q(0, 1.0), 0.27, 0.075);   // lips
  const excl = ectx.getImageData(0, 0, W, H).data;

  // 3. Per-pixel albedo pass
  const bctx = base.getContext("2d", { willReadFrequently: true });
  const img = bctx.getImageData(0, 0, W, H);
  const px = img.data;
  const cL = at(Q(-0.55, 0.5)), cR = at(Q(0.55, 0.5));
  const sL = sampleAvg(px, W, H, cL[0], cL[1], Math.round(unit * 0.08));
  const sR = sampleAvg(px, W, H, cR[0], cR[1], Math.round(unit * 0.08));
  const skin = sL.map((v, i) => (v + sR[i]) / 2);
  const skinLum = 0.3 * skin[0] + 0.59 * skin[1] + 0.11 * skin[2];
  const tone = SKIN_TONES[identity.skinTone];
  const toneRatio = tone ? tone.map((v, i) => clamp01(v / 255) / Math.max(0.05, skin[i])) : null;

  const a01 = smooth(30, 80, age);
  const grey = smooth(42, 78, age) * (gender === "female" ? 0.85 : 1.0);
  const recede = gender === "male" ? smooth(50, 80, age) * 0.6 : 0;
  const recCenters = [P(-0.55, -1.25), P(0.55, -1.25), P(0, -1.38)].map((p) => [p.x * W, p.y * H]);
  const recR = (0.42 * unit) ** 2;
  let seed = hashString(identity.name || "x") | 1;

  for (let y = 0, i = 0, k = 0; y < H; y++) {
    for (let x = 0; x < W; x++, i += 4, k++) {
      let r = px[i] / 255, g = px[i + 1] / 255, b = px[i + 2] / 255;
      const lum = 0.3 * r + 0.59 * g + 0.11 * b;
      const dist = Math.abs(r - skin[0]) + Math.abs(g - skin[1]) + Math.abs(b - skin[2]);
      const hair = smooth(0.16, 0.34, dist) * smooth(skinLum * 0.92, skinLum * 0.7, lum) * (1 - excl[i] / 255);
      seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5;
      const noise = (seed >>> 0) / 4294967296;
      if (toneRatio) { r *= toneRatio[0]; g *= toneRatio[1]; b *= toneRatio[2]; } // hair darkens with skin

      if (hair > 0.01) {
        let rec = 0;
        if (recede > 0) {
          for (const c of recCenters) rec = Math.max(rec, Math.exp(-((x - c[0]) ** 2 + (y - c[1]) ** 2) / recR));
          rec *= recede;
        }
        const w = hair * clamp01(grey * 1.3 - noise * 0.55);
        const gl = Math.min(0.93, 0.4 + lum * 0.95);
        r += (gl * 1.0 - r) * w; g += (gl * 0.985 - g) * w; b += (gl * 0.955 - b) * w;
        const wr = hair * rec * (0.75 + 0.25 * noise);
        const sk = toneRatio ? skin.map((v, c) => v * toneRatio[c]) : skin;
        r += (sk[0] * 0.97 - r) * wr; g += (sk[1] * 0.95 - g) * wr; b += (sk[2] * 0.94 - b) * wr;
      }
      const skinW = 1 - hair;
      if (a01 > 0) { // older skin: duller, slightly sallow
        const l2 = 0.3 * r + 0.59 * g + 0.11 * b;
        const ds = 0.2 * a01 * skinW;
        r += (l2 - r) * ds; g += (l2 - g) * ds; b += (l2 - b) * ds;
        b *= 1 - 0.07 * a01 * skinW; r *= 1 - 0.02 * a01 * skinW;
      }
      const dp = depth[i] / 255;
      if (dp > 0) { r *= 1 - dp * 0.03; g *= 1 - dp * 0.045; b *= 1 - dp * 0.05; }
      px[i] = clamp01(r) * 255; px[i + 1] = clamp01(g) * 255; px[i + 2] = clamp01(b) * 255;
    }
  }
  bctx.putImageData(img, 0, 0);

  // 4. Overlays: eye bags, age spots, uneven redness (multiply)
  bctx.globalCompositeOperation = "multiply";
  const blob = (p, rx, ry, rgba) => {
    const [x, y] = at(p);
    const g = bctx.createRadialGradient(x, y, 0, x, y, rx * unit);
    g.addColorStop(0, rgba);
    g.addColorStop(1, "rgba(255,255,255,0)");
    bctx.save();
    bctx.translate(x, y); bctx.scale(1, ry / rx); bctx.translate(-x, -y);
    bctx.fillStyle = g;
    bctx.beginPath(); bctx.arc(x, y, rx * unit, 0, Math.PI * 2); bctx.fill();
    bctx.restore();
  };
  const bag = 0.2 + 0.8 * smooth(40, 82, age);
  for (const s of [-1, 1]) blob(P(s * 0.5, 0.32), 0.36, 0.17, `rgba(160,125,130,${0.32 * bag})`);
  const spots = Math.round(40 * smooth(50, 85, age));
  for (let n = 0; n < spots; n++) {
    const a = (rnd() - 0.5) * 2.0, t = -1.3 + rnd() * 2.0;
    if (Math.abs(a) < 0.75 && t > -0.35 && t < 0.35) continue; // keep off the eyes
    const r0 = 0.012 + rnd() * 0.03;
    blob(P(a, t), r0, r0 * (0.7 + rnd() * 0.5), `rgba(175,135,105,${0.18 + rnd() * 0.22})`);
  }
  const blotch = Math.round(14 * a01);
  for (let n = 0; n < blotch; n++) {
    const r0 = 0.08 + rnd() * 0.12;
    blob(P((rnd() - 0.5) * 1.8, -1 + rnd() * 2.2), r0, r0, n % 2 ? `rgba(235,195,190,${0.28 * a01})` : `rgba(215,190,165,${0.22 * a01})`);
  }
  bctx.globalCompositeOperation = "source-over";

  const map = new THREE.CanvasTexture(base);
  map.colorSpace = THREE.SRGBColorSpace;
  map.flipY = false;
  map.wrapS = origMat.map.wrapS; map.wrapT = origMat.map.wrapT;
  map.anisotropy = 4;

  // 5. Normal map: add groove slopes from the depth field
  let normalMap = origMat.normalMap || null;
  if (origMat.normalMap?.image && age > 26) {
    const ncv = imageToCanvas(origMat.normalMap.image, W);
    const nctx = ncv.getContext("2d", { willReadFrequently: true });
    const nimg = nctx.getImageData(0, 0, ncv.width, ncv.height);
    const nd = nimg.data;
    const NW = ncv.width, NH = ncv.height;
    const sx = W / NW, sy = H / NH;
    const kStr = 6.0 * (W / 1024);
    const dAt = (x, y) => depth[((Math.min(H - 1, Math.max(0, Math.round(y * sy))) * W) + Math.min(W - 1, Math.max(0, Math.round(x * sx)))) * 4] / 255;
    for (let y = 0; y < NH; y++) {
      for (let x = 0; x < NW; x++) {
        const gx = dAt(x + 1, y) - dAt(x - 1, y);
        const gy = dAt(x, y + 1) - dAt(x, y - 1);
        if (gx === 0 && gy === 0) continue;
        const i = (y * NW + x) * 4;
        let nx = nd[i] / 127.5 - 1, ny = nd[i + 1] / 127.5 - 1, nz = nd[i + 2] / 127.5 - 1;
        nx -= gx * kStr; ny += gy * kStr; // groove walls tilt toward the crease
        const l = Math.hypot(nx, ny, nz) || 1;
        nd[i] = (nx / l + 1) * 127.5; nd[i + 1] = (ny / l + 1) * 127.5; nd[i + 2] = (nz / l + 1) * 127.5;
      }
    }
    nctx.putImageData(nimg, 0, 0);
    normalMap = new THREE.CanvasTexture(ncv);
    normalMap.colorSpace = THREE.NoColorSpace;
    normalMap.flipY = false;
    normalMap.wrapS = origMat.normalMap.wrapS; normalMap.wrapT = origMat.normalMap.wrapT;
  }
  return { map, normalMap, ownsNormal: normalMap !== origMat.normalMap, toneRatio };
}
