# Human Patient Avatar & Avatar Generator SDK (2026-11-28)

Owner: Person A (Kartik), with clean plug-in contract for Person B's Patient Engine (`vip/engine.py`).

Code:
- `vip/avatar.py`: pure-Python (<0.1 ms) demographic morph calculator, 3D Adaptive Trust Vector dynamics, FACS & blendshape mapper, and somatic gesture triggers (`chest_touch`, `shrug`, `head_tilt_inquire`).
- `web/avatar-3d.js` + `web/vendor/three/` + `web/avatars3d/`: offline-vendored Three.js real-time 3D human avatar engine loading photo-reconstructed GLB rigs (`avaturn.glb`, `avatarsdk.glb`, `brunette.glb`) with **all 52 Apple ARKit facial blendshapes**, **all 15 Oculus speech visemes** (`viseme_PP` lips closed, `viseme_FF` upper teeth on lower lip, `viseme_TH` 3D tongue on upper teeth, `viseme_DD/nn` tongue on alveolar ridge, `viseme_aa/E/I/O/U`), separate 3D eyeballs/teeth/tongue, and full 3D skeletal head/neck/shoulder animation inside the GP consultation office scene.
- `scripts/fit_3dmm.py`: Analysis-by-Synthesis 3D Parametric Face Fitter (`P = (α, β, δ, γ, R, t)`) minimizing `E(P) = E_sparse + E_dense + E_reg` via Levenberg-Marquardt & regularized least-squares to fit 3D craniofacial identity shape `α` and 9-band 2nd-order Spherical Harmonics illumination `γ` into `web/avatars/manifest.json` (used in optional `photo` mode).
- `web/avatar-sdk.js`: standalone zero-dependency ES module + `<patient-avatar>` Web Component rendering a 60 FPS WebGL2 `96×96` 3D parametric face mesh (`P = (α, β, δ, γ, R, t)`) with perspective `R, t` head pose, 3D surface normals, 9-band Spherical Harmonics relighting ratio `SH(n, γ) / SH(n₀, γ₀)`, and 4 live render modes (`photo`, `split`, `clay`, `normals`).
- `web/avatars/`: 6 sub-pixel calibrated GP consultation office portraits (`male_26`, `male_58`, `male_76`, `female_26`, `female_45`, `female_76` in WebP), photographic open-mouth speech blendshape (`male_58_talk.webp`), oral-cavity dental/tongue atlas (`mouth_interior.webp`), clean room plate (`office_bg.webp`), and landmark rig (`manifest.json`), built reproducibly by `scripts/build_avatars.py`.
- `web/avatar-studio.html` (`GET /avatar-studio`): interactive Avatar Generator & SDK Studio with live age/gender morphing, persona vector sliders, adaptive trust vector controls, conversation triggers, and copy-paste JS/HTML/Python snippets.
- `tests/test_avatar.py` & `tests/test_server.py`: offline unit and API contract tests.

## Why this architecture

1. **Telehealth / GP Consultation Video-Call Realism (`4:3`, `896×672`):** rather than a cropped passport cutout or cartoon 3D bust, each patient sits in a warm daylight GP consultation office with bookshelves, plants, and straight architectural verticals.
2. **Non-stretching per-pixel facial biomechanics & NaN-free shaders:**
   - The vertex shader (`VERT_SRC`) handles **only** smooth whole-head/torso posture (gentle cervical head tilt/nod/turn, calm breathing, subtle shoulder shrugs, and somatic chest-guarding posture) with pinned room borders and strictly non-negative polynomial terms (`sq()`, zero `pow(negative, ...)` `NaN` hazards on Windows ANGLE/D3D11 GPUs).
   - All local facial articulation runs **per-pixel in `FRAG_SRC`** at full `896×672` resolution:
     - **Path A (`male_58` / Thomas Berger):** landmark-registered cross-dissolve and mandible interpolation into the real photographic open-mouth blendshape (`male_58_talk.webp`).
     - **Path B (all generated ages/genders & morph blends):** skull-anchored upper dental arch (`mouth_interior.webp`) + solid mandible jaw pivot (~18% upper vermilion lift, ~82% mandible drop) so upper incisors are progressively revealed at constant scale as the jaw drops without ever stretching teeth, philtrum, or shirt collars.
     - **Supraorbital-masked brow & zygomatic articulation:** eyebrow motion (`AU1`, `AU2`, `AU4`) is masked above the upper eyelids so moving eyebrows never pulls the eyes; genuine smiles (`AU6 + AU12`) pair subtle commissure lift with lower-lid crinkle and malar cheek warmth, smoothly relaxing during active speech syllables.
3. **Critically-damped, jitter-free lip-sync & prosody:**
   - Jaw opening, lip spread, and lip rounding are integrated through **2nd-order critically-damped spring-dampers** (`springStep`) so velocity is $C^1$ continuous with zero frame-to-frame chatter.
   - Browser `SpeechSynthesis` and `simulateSpeech` build a **coarticulated syllable schedule** (raised-cosine vowel bells, bilabial `m/b/p` closures, punctuation pauses) rather than stepping characters per frame.
   - Conversational head and eyebrow prosody follow a slow phrase-level envelope ($\tau \approx 0.45\text{ s}$) decoupled from syllable-by-syllable jaw motion.
4. **Same case, visibly different people:** on Thomas Berger (`58`, `male`), `downplayer` and `anxious` share the exact same human face while persona vectors (`{trust_start, theta_by_tier, bluff, openness, anxiety, humour, vocabulary}`) drive distinct gaze, blink/breath cadence, Ekman micro-expressions (`suppressed_worry`), dry half-smirks, and somatic gestures.
5. **EU AI Act safety:** we render *simulated patient* emotions from clinical state; we **never** turn on the student's webcam or run emotion recognition on the human learner (EU AI Act Art. 5(1)(f)).

## Adaptive Trust Vector (`TrustVector`)

Consultation state tracks three interpretable `[0..1]` dimensions alongside composite `trust`:

| Dimension | Rises with | Falls with | Nonverbal effect on the avatar |
| --- | --- | --- | --- |
| `rapport` | Empathy (`"that sounds hard"`), open questions | Interruptions, brusque pacing | Gentle forward lean, listening backchannel nods, sustained social-triangle eye contact |
| `emotional_safety` | Non-judgemental phrasing, reassurance | Judgemental wording, cold probing of sensitive topics | Drops shoulder tension, reduces shame gaze aversion & cheek flush, unlocks Tier-2/3 truths (`trust ≥ θ₂, θ₃`) |
| `clinical_confidence` | Everyday lay language | Unexplained medical jargon (`angina`, `dyspnoea`, `orthopnoea`) | Prevents `puzzled` confusion cue (head tilt, `AU4` brow knit, `AU7` lid squint) |

## Zero-latency live voice path

In `POST /api/voice/plan` (`variants: true`), all 8 `(sensitive × empathy × jargon)` pre-fetched variants carry their pre-computed `avatar` state (~0.08 ms server CPU). Selecting variant `sej` updates both the voice directive and the WebGL2 avatar in **0 ms extra network latency**, while WebRTC remote audio feeds a smoothed WebAudio formant analyser (`F1`/`F2`/sibilants) into the critically-damped lip-sync springs.

## Easy SDK Usage (3 Ways)

### 1. JavaScript ES Module (3 lines)
```js
import { createPatientAvatar } from "/static/avatar-sdk.js";

const avatar = await createPatientAvatar("#mount", {
  identity: { name: "Emma Lindqvist", age: 42, gender: "female" },
  persona: { trust_start: 0.55, bluff: 0.35, openness: 0.70, anxiety: 0.85 },
});
avatar.connectAudioStream(remoteMediaStream); // or connectAudioElement(audioEl) / notifySpeechSynthesis(utterance)
avatar.updateConversation({
  trust: 0.68,
  trustVector: { rapport: 0.74, emotionalSafety: 0.66, clinicalConfidence: 0.62 },
  phase: "speaking",
  opener: "sigh",
  sensitive: true,
});
avatar.triggerGesture("chest_touch", 0.8); // "shrug" | "chest_touch" | "sigh"
avatar.setExpression("skeptical", { intensity: 1.15 }); // 16 rich clinical/human presets
avatar.blendExpressions({ in_pain: 0.7, wry_deflecting: 0.5 }); // mix any emotions seamlessly
avatar.setFacsOverride({ brow_asymmetry: 0.85, tear_film: 0.6 }); // direct muscle control
avatar.flashMicroExpression("pain_twinge", 0.85, 320); // Ekman micro-expression leak
```

### 2. HTML Web Component (1 line)
```html
<script type="module" src="/static/avatar-sdk.js"></script>
<patient-avatar name="Thomas Berger" age="58" gender="male" persona="downplayer" trust="0.35"></patient-avatar>
```

### 3. Patient Engine Hook (`vip/engine.py` → `vip/avatar.py`)
```python
from vip import avatar

spec = avatar.build_avatar_spec(
    case_id=case["id"],
    patient=persona_id,
    identity_overrides=case["identity"],          # age, sex/gender, name
    trait_overrides=persona_vector,               # trust_start, theta_by_tier, bluff, openness, vocabulary
    state={"trust": engine_state.trust, "trust_vector": engine_state.trust_vector},
    question=doctor_utterance,
    opener=delivery_plan["opener"],
    fact_ids=turn_disclosed_ids,
    bluffing=used_minimised_phrasing,
)
```

## Photoreal patients (2026-11-28 afternoon)

- **Realism pass** (`web/avatar-realism.js`, default on, `?realism=0` for the classic look): image-based lighting, physically based skin, live flush and tearful eyes, wet eyes, blurred office background, webcam grade, vignette and grain. About 9 ms per frame on Iris Xe.
- **Photo-to-rig face transfer:** AI-generated photoreal portraits (`web/avatars3d/photos/`, made with Gemini; `scripts/gen_portraits.py` is the OpenAI alternative) are warped onto the rig's head texture with MediaPipe 478-point landmarks (`scripts/bake_face_textures.py`). The results are in `web/avatars3d/faces/`. `pickModel3D()` in `web/avatar-3d.js` picks the nearest-age baked face of the same gender: Thomas 58 → male rig; women 45 and 76 → female rig. Expressions and lip-sync are unchanged, because the texture rides the blendshapes.
- **Why not the alternatives:** Avaturn is too expensive; LAM (Gaussian heads) did not work for us; DLSS and RTX Neural Faces are native only, with no browser support. Procedural ageing on the young rig looked painted on, so it now applies only when there is no baked face.
- **Gaps:**
  - Face shape and iris colour come from the rig, so the resemblance to the photo is moderate.
  - The woman aged 76 keeps the rig's long hair.
  - The bake needs mediapipe, opencv and pillow installed in the container; they are not in `requirements.txt` because the bake is offline only.
