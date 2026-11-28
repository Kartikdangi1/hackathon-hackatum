# Human Patient Avatar & Avatar Generator SDK (2026-11-28)

Owner: Person A (Kartik), with clean plug-in contract for Person B's Patient Engine (`vip/engine.py`).

Code:
- `vip/avatar.py`: pure-Python (<0.1 ms) demographic morph calculator, 3D Adaptive Trust Vector dynamics, and FACS emotion mapper.
- `web/avatar-sdk.js`: standalone zero-dependency ES module + `<patient-avatar>` Web Component rendering a 60 FPS WebGL2 dual-mesh human portrait rig with Canvas2D fallback.
- `web/avatars/`: 6 canonically aligned photorealistic clinical portraits (`male_26`, `male_58`, `male_76`, `female_26`, `female_45`, `female_76` in WebP) + sub-pixel anatomical landmark rig (`manifest.json`), built reproducibly by `scripts/build_avatars.py`.
- `web/avatar-studio.html` (`GET /avatar-studio`): interactive Avatar Generator & SDK playground with live age/gender morphing, persona vector sliders, adaptive trust vector controls, conversation triggers, and copy-paste JS/HTML/Python snippets.
- `tests/test_avatar.py` & `tests/test_server.py`: offline unit and API contract tests.

## Why this architecture

1. **Human realism ("as close as possible to a human patient"):** geometric 2D cartoons and untextured 3D busts break clinical immersion. Instead, each base patient starts from a front-facing studio clinical portrait aligned to a canonical `768×768` UV coordinate frame and animated at 60 FPS on a `64×64` smooth WebGL2 displacement mesh with fragment-level eye gaze, corneal catchlights, asymmetric eyelid blinks, shaded oral-cavity viseme lip-sync, breathing shoulder/clavicle motion, 2.5D head parallax, and vascular skin flush/pallor.
2. **Same case, visibly different people:** on Thomas Berger (`58`, `male`), both `downplayer` and `anxious` share the **exact same human face**, yet their persona vectors (`{trust_start, theta_by_tier, bluff, openness, anxiety, humour, vocabulary}`) produce immediately distinct body language:
   - **Dry-humoured downplayer (`bluff: 0.75, humour: 0.80, openness: 0.25`):** guarded posture, lower initial eye contact, calm breathing, an **Ekman micro-expression** (~260 ms flash of suppressed `AU1+AU4` worry when asked a sensitive question) followed by an asymmetric wry half-smirk (`AU12L + AU14`) and downward-left gaze break when minimising (`"Now and then"`).
   - **Anxious catastrophiser (`anxiety: 0.85, openness: 0.70, bluff: 0.35`):** raised oblique inner eyebrows (`AU1+AU4` worry triangle), elevated blink rate (~26/min vs ~15/min) with occasional double-blinks, faster shallow breathing (~20/min), darting reassurance-seeking saccades, and visible shoulder drop + brow softening when shown empathy.
3. **Continuous Age & Gender Generator (`18..92`, `male | female | nonbinary`):** when generating new patients, dual-mesh correspondence vectors align landmarks between bracketing anchor portraits (`26 ↔ 45/58 ↔ 76`) on the GPU with zero ghosting, layered with continuous high-frequency skin crease, under-eye, and hair-silvering shaders.
4. **EU AI Act safety:** we render *simulated patient* emotions from clinical state; we **never** turn on the student's webcam or run emotion recognition on the human learner (keeping EU AI Act Art. 5(1)(f) clean).

## Adaptive Trust Vector (`TrustVector`)

Consultation state tracks three interpretable `[0..1]` dimensions alongside composite `trust`:

| Dimension | Rises with | Falls with | Nonverbal effect on the avatar |
| --- | --- | --- | --- |
| `rapport` | Empathy (`"that sounds hard"`), open questions | Interruptions, brusque pacing | Forward lean (`head_pose.lean`), listening backchannel nods, sustained eye contact |
| `emotional_safety` | Non-judgemental phrasing, reassurance | Judgemental wording, cold probing of sensitive topics | Drops shoulder tension, reduces shame gaze aversion & cheek flush, unlocks Tier-2/3 truths (`trust ≥ θ₂, θ₃`) |
| `clinical_confidence` | Everyday lay language | Unexplained medical jargon (`angina`, `dyspnoea`, `orthopnoea`) | Prevents `puzzled` confusion cue (6.5° head tilt, `AU4` brow knit, `AU7` lid squint) |

## Zero-latency live voice path

In `POST /api/voice/plan` (`variants: true`), all 8 `(sensitive × empathy × jargon)` pre-fetched variants carry their pre-computed `avatar` FACS & trust-vector state (~0.08 ms server CPU). When the transcript arrives in `web/app.js`, selecting variant `sej` updates both the voice directive and the WebGL2 avatar in **0 ms extra network latency**, while WebRTC remote audio feeds a WebAudio FFT formant analyser (`F1` low jaw/vowel openness, `F2` mid vowel spread, high-band sibilant narrowing) for real-time lip-sync.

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
```

### 2. HTML Web Component (1 line)
```html
<script type="module" src="/static/avatar-sdk.js"></script>
<patient-avatar name="Thomas Berger" age="58" gender="male" persona="downplayer" trust="0.35"></patient-avatar>
```

### 3. Future Patient Engine Hook (`vip/engine.py` → `vip/avatar.py`)
When Person B's stateful engine (`vip/engine.py`) owns `trust`, `unlocked`, `said_ledger`, and `minimised` vs `true` gating, pass its turn output straight into `avatar.build_avatar_spec` (or `POST /api/avatar/spec`):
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
    bluffing=used_minimised_phrasing,             # triggers subtle bluff tell + gaze aversion!
)
```
