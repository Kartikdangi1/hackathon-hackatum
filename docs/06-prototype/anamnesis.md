# Anamnesis implementation handoff

Development branch `feature/ui-redesign` incorporates main at `6d6abffbcfb9a271a4b8798adea2fa4dda511667`. See the [feature synchronization matrix](anamnesis-sync.md) for the incoming clinical, avatar and authoring changes. The original `ui-polish` branch and the pre-integration snapshots remain in Git.

## Run locally

Use the existing Docker or FastAPI setup. The FastAPI process serves the public and application routes from one origin.

| Experience | Route |
| --- | --- |
| Public site | `/` |
| Student overview and past consultations | `/student` |
| Specialty selection | `/student/specialties` |
| Assigned patient and interview | `/student/consultation/{sessionId}` |
| Student review | `/student/review/{sessionId}` |
| Educator overview | `/teacher` |
| Clinical cases and case detail | `/teacher/cases`, `/teacher/cases/{caseId}` |
| Patient pools | `/teacher/assignments` |
| Educator consultation records and review | `/teacher/sessions`, `/teacher/sessions/{sessionId}` |
| VIP laboratory and Avatar Studio | `/teacher/simulation`, `/avatar-studio` |

Set `ANAMNESIS_EDUCATOR_CODE` to provide a shared local studio code. If unset, the process generates a code and prints it in the Uvicorn startup log. A restart invalidates educator login cookies. SQLite defaults to `logs/anamnesis.sqlite3`. Override its location with `ANAMNESIS_DB`. Authored case ledgers and personas persist in `logs/anamnesis-authoring.sqlite3`. Override that path with `ANAMNESIS_AUTHORING_DB`. Keep the logs volume across Docker restarts to retain data.

Student ownership is linked to a browser's anonymous HttpOnly cookie. Educator access covers all demonstration records. This single-instance demonstration has one educator permission level and no student accounts, enrollment or cohort isolation.

Without provider credentials, the student workspace can answer with authored case material through the disclosure engine. Chrome speech recognition transcribes the learner and browser synthesis can read replies. When a provider is configured, the existing VIP engine generates patient turns and the student workspace can play provider speech from authenticated per-message URLs. Laboratory WebRTC still uses the existing realtime provider configuration.

The GitHub Pages build publishes the landing and hands student and educator routes to the backend origin. Set the existing `VIP_API_URL` repository variable for automatic handoff. The Pages setup can also accept a server URL at runtime.

## Patient assignment and review

Educators select compatible case, persona and avatar configurations by specialty. The latest built-in dataset includes seven clinical cases across five specialties. Educators can add authored cases and compatible profiles. Only active pools with valid configurations appear to students. The server makes the random selection and stores a snapshot of the assigned configuration and diagnosis-reveal setting. One assigned or active consultation may exist per browser. It resumes at the same URL after refresh. Ending the attempt saves the transcript, notes and impression and frees the browser to start a new one.

Protected student endpoints accept the student's utterance and session ID. They keep the case, persona, eligibility rules, gate state, prompt and case disclosures on the server. The browser receives public identity, avatar animation state, spoken turns and optional completed-review feedback. Educators can allow diagnosis reveal for a future assignment on completion. Changes to the pool do not alter existing assignments. Time, turns and feedback reflect stored records.

Student microphone mode uses browser speech events plus server-owned turns. It pauses recognition during playback to avoid recording the patient. The laboratory continues to offer the existing WebRTC barge-in and diagnostics. Student audio activity bars use the avatar's actual audio analyzer for provider playback. Browser synthesis does not expose an analyzer signal.

## Feature preservation

| Functionality | Entry, implementation and dependencies | Verification |
| --- | --- | --- |
| Case and persona casting, current roster, random lab selection and per-persona disclosure topics | Lab setup uses `web/app.js` initialization, `caseView` and `resetSession`. Existing `vip/roster.py`, `vip/casting.py` and educator-protected `/api/config` supply the cases. | Existing roster, casting, server and case tests. Chrome loaded the current roster. |
| Live call, push-to-talk, silence and turn detection, microphone processing, interruption handling | Lab `startLive`, `startBrowserLive`, `cleanMic`, `stopAll` in `web/app.js`. Existing WebRTC data channel, realtime session API and bundled RNNoise gate. | Endpoint tests with offline and mocked providers. Paid-provider WebRTC and a physical microphone remain unverified in this run. |
| Text fallback, two-voice demo, delivery planning and visit memory | Lab `runAuto`, `sendText`, `patientTurn`, `speak`, `saveVisit`. Existing engine, doctor, voice-plan, memory and TTS endpoints. | Existing engine, delivery, provider and memory tests. Chrome ran offline text. |
| Expressions, blinking, head movement, lip-sync, flushing and wetness | Lab and Avatar Studio keep the original `web/avatar-sdk.js`, `web/avatar-3d.js`, compressed rigs and avatar state. Student uses the same SDK and receives projected expression state. The newest main uses audio-clocked transcript visemes in educator WebRTC and with student provider playback. | Existing avatar tests. Chrome loaded GLB and exercised expression controls. Live voice synchronization was not exercised with a real provider. |
| Rapport, trust, disclosure, leak marking and technical diagnostics | Lab observation and diagnostics tabs use existing avatar state, engine, naturalness, realtime tokens and latency handlers. `web/workspace.js` owns display and responsive layout. | Existing backend tests and Chrome observation and diagnostics screens. |
| Reset, log autosave and export | Lab `resetSession`, `logPayload`, `autosave` and `save` use the original log route, with stable per-attempt IDs and atomic file writes. Export also downloads the log JSON. | Chrome tested JSON download. Educator-only backend prevents access from student sessions. |
| Student assignment, private sessions, pools and educator review | `vip/product.py`, `web/student.js`, `web/teacher.js`, and product shell. | Seven focused product tests and browser flows for assignment, refresh, filtering, pool persistence, review and feedback. |

## Visual source and controls

`scripts/landing/ribbon.js` constructs the continuous swept ribbon and reversible morphs. `scripts/landing/landing.jsx` connects GSAP ScrollTrigger to the ribbon forms, lighting and Paper Mesh Gradient shader. The gradient is rendered inside the same WebGL scene as the real Drei transmission material so it appears in refraction. The floor highlights are authored light projections. The site switches to pre-rendered artwork for reduced motion or unavailable WebGL.

The pinned landing renderer bundles Three.js, React Three Fiber, Drei MeshTransmissionMaterial, Environment and Lightformer, Paper Shaders and GSAP ScrollTrigger. The rest of the frontend uses native modules, local Split.js, Lucide SVGs, and TanStack Table Core. Instrument Serif and Geist ship with their OFL notices. Runtime assets are local. To regenerate the bundled renderer, run `npm ci --prefix scripts/landing` and `npm run --prefix scripts/landing build`.

The visual work used Hallmark, Auteur, Taste, Frontend Design, UI UX Pro Max, Impeccable and gstack browser guidance. Astryx controls were reviewed for interaction patterns. The installed gstack wrapper lacked its headless Chrome, so verification used the installed Google Chrome through Playwright and the Chrome DevTools Protocol. The studio's 3D Mapping and Unicorn studies informed refraction, reflection cards and stage continuity. The approved screenshot was unavailable in the session and repository. The visual target came from the supplied composition, colours and storyboard.

## Execution and test record

- GPT-6.1 Terra Low handled mechanical Git and installed-model inventory.
- GPT-6.2 Astra Medium reviewed architecture and provided a separate critique of rendered Chrome screenshots.
- Implementation used the active Codex session and inherited workers on nonoverlapping areas. Fine-grained model and effort for these inherited executions were not exposed. No metered model API was used for the implementation.
- Baseline at first sync passed 103 tests with 4 skips. The previous synchronization passed 113 tests with 4 checkout-dependent skips. The [latest run](anamnesis-sync.md#verification-notes) covers the expanded suite.
- Chrome exercised the rendered public storyboard, real avatar and text-based consultations. Student transcription timing was tested with a browser speech-event fixture. Network speech recognition, physical microphone behavior and paid-provider audio require a provider-enabled run.

### Component sources

- The optical renderer uses [Drei MeshTransmissionMaterial](https://drei.docs.pmnd.rs/shaders/mesh-transmission-material), [Drei Lightformer](https://drei.docs.pmnd.rs/staging/lightformer), [Paper Mesh Gradient](https://shaders.paper.design/mesh-gradient) and [GSAP ScrollTrigger](https://gsap.com/docs/v3/Plugins/ScrollTrigger/).
- The application uses [TanStack Table](https://github.com/TanStack/table) for cases, [Split.js](https://github.com/nathancahill/split/tree/master/packages/splitjs) for laboratory resizing, and [Lucide](https://github.com/lucide-icons/lucide) for controls.
