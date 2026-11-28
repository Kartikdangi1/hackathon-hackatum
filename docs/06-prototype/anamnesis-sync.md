# Anamnesis feature synchronization

| Git detail | Value |
| --- | --- |
| Previous incorporated main | `198359ee8af3c322d49882ca6c43503f37950056` |
| Latest incorporated main | `6d6abffbcfb9a271a4b8798adea2fa4dda511667` |
| Incorporated commits | 7, including the perf integration merge and two parallel copies of already-incorporated changes |
| Development branch | `feature/ui-redesign` |
| Recovery | The pre-sync Anamnesis checkout remains in the Git stash named “Anamnesis before June feature synchronization.” Earlier checkpoints, `ui-polish` and the sibling worktrees remain available. |

Local `main` and the feature branch fast-forwarded to the same incoming commit. Website changes remain in the feature worktree. No changes were pushed.

## Feature synchronization matrix

| Feature | Main implementation | Previous website support | Integration location | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| New curated angina demo and persona set, including PWP character depth and mood-specific delivery | `vip/data/personas.json`, `case_demo_angina.json`, `prompts.patient_instructions`, `engine.turn` | Existing case roster and library | Dynamic student/educator catalogue, educator lab roster and direct OG demo launch | Integrated | Seven-case Chrome catalogue. Assignment and lab use the new registry. |
| New photo scans, cached compressed rigs, identity, hair and skin settings, badge overlap fix and audio-clocked visemes | `web/avatar-3d.js`, `avatar-sdk.js`, `vip/avatar.py` | Three photo scans and standard rigs | Learner stage, lab, teacher preview and authoring SDK | Browser-verified for loading and controls. Real provider sync pending. | Real GLB/avatar rendered in the student, educator preview and lab. Unit avatar suite passed. |
| Random patient generation, case-linked persona authoring and custom roster | `vip/constructor.py`, `prompts.register_patient_persona`, `/api/personas*` | Selection and patient-pool configuration | Patient authoring, lab previews, and compatible configurations in `vip/product.py` | Integrated | Chrome generated and saved a custom persona, opened it in the lab and found it in the educator catalogue. |
| Clinical ledger generation, optional public reference, medical record editor, facts and validation | `vip/ledger_builder.py`, `/api/cases*` | Read-only case library and case facts | Educator case library links to the ledger editor, plus protected creation and persisted records | Integrated | Chrome generated a ledger from the built-in teaching library, linted it, saved it and selected its specialty. Optional live reference lookup and model-generated cases were not exercised. |
| Authored case/persona persistence and stable assigned snapshots | `prompts.register_case`, `prompts.register_patient_persona` | Built-in catalogue and SQLite student records | `vip/authoring_store.py` handles durable authoring. Product assignment stores the resolved case, persona, avatar and release settings. | Integrated | Tests rehydrate authored records, protect built-ins, and continue an assigned consultation after authored data changes. |
| Spoiler-filtered pre-visit chart, evolving EHR, coach and fact ledger | `/api/config`, `web/app.js` chart, coach and flow functions | Lab observations and student transcript | Student view shows the permitted chart. Lab adds Chart, Coach and diagnostics. Educator record shows derived disclosure events. | Integrated | Chrome verified the educator Chart and Coach and the student pre-visit chart. A focused projection test covers hidden facts and diagnosis. |
| Timing, judgement strikes, warnings, walkout, and graceful closing | `engine.turn`, `engine_api.patient_text_turn`, `web/app.js`, `post_visit.simulate_post_visit` | Manual finish and review | Student turn flow records closure outcome and retains review. Lab tracks strikes, tone, silence and educator practice controls. | Integrated | Chrome goodbye and three-strike walkout. Timing and engine behavior covered by the suite. Physical microphone timing remains unverified. |
| In-call rewind and branching with disclosure trail | `web/app.js` rewind, snapshots and flow history | Reset and transcript | Rewind in educator laboratory. Student attempts retain their interview record. | Integrated | Chrome rewound a turn and continued on a different branch. |
| Diagnosis debrief, case fingerprint and simulated 72-hour outcomes | `vip/post_visit.py`, `/api/post_visit` | Transcript, notes and optional diagnosis reveal | Lab debrief, educator session review and released student review | Integrated | Chrome debriefs and opt-in boundary tested. |
| Follow-up Results visit and SPIKES evidence | `vip/bad_news.py`, `/api/bad_news/*`, `engine_api.patient_text_turn` | One history-taking visit per attempt | Lab Results mode and educator-controlled same-patient student follow-up | Integrated | Chrome completed a Results visit with all six offline SPIKES rubric steps. |
| SBAR, SOAP and FHIR R4 exports | `post_visit.build_clinical_note`, `vip/fhir.py`, `/api/clinical_note`, `/api/fhir/history` | JSON log and transcript review | Lab exports use educator views. Student exports use persisted spoken evidence and the chart projection. | Integrated | Chrome downloaded both note formats and parsed FHIR as a Bundle. Hidden diagnosis and unelicited sensitive facts were checked. |
| Autosaved session logs, history extraction benchmark, and persona contrast tooling | `/api/log`, `web/app.js`, `scripts/agent_turn.py`, `export_extraction_benchmark.py`, `persona_contrast.py` | Lab log save and earlier metrics | Lab autosave and JSON download. Experiment scripts remain developer tools with private output. | Integrated | Protected log and note endpoints exercised. Live model benchmark was not run. |
| Stress fixes and compressed deployment flow | `engine.py`, `validate.py`, `engine_api.py`, Docker, Render and Pages configuration | Original engine and local workspace | Latest clinical rules and regressions retained. Pages keeps the public landing and same-origin role handoffs. Docker and Render check `/healthz`. | Integrated | Clean and integrated suites, Pages artifact checked for handoff pages and asset trimming. No deployment performed. |

## Conflict resolutions

- `vip/server.py` keeps the incoming authoring, post-visit, note and simulation APIs under educator access. It retains separate app routes and provides a safe deployment health check.
- `web/app.js`, `web/index.html` and `web/style.css` preserve the Anamnesis layout and add the incoming clinical chart, coach, results, rewind, debrief and export behavior. `web/workspace.js` connects the panels without replacing the session transport.
- `web/avatar-studio.html` carries forward the full incoming constructor, ledger editor, roster and SDK controls. It uses the Anamnesis header, surfaces and palette. Known legacy studio and direct preview URLs still forward to the authorized experience.
- The optical landing, glass sculpture and scroll choreography were left unchanged. Route and deployment wiring changed around them.

## Verification notes

- All seven incoming commits were read through their code and tests. The separate animated-patient branch was outside the fetched main history and was preserved as a separate worktree.
- Clean latest main passed 127 tests. The integrated suite passed 140 tests. Both runs reported the same installed Starlette TestClient deprecation warning.
- Chrome exercised role access, the automated demo, all five new scan textures, a tearful expression control, authoring, stable assignment, patient pools, diagnosis release, walkout, follow-up, debrief, and exports. The requested desktop widths were verified. Offline demonstration responses and heuristic SPIKES results are separate from live provider verification.
- Physical microphone, network transcription and paid Realtime voice could not be verified in this run. The app keeps the original provider transport in the educator lab. Student voice uses browser speech recognition and protected text turns. Exports favor verified spoken case wording, which can omit paraphrases.
- The installed gstack browser wrapper lacked its managed Chromium executable. Visual and flow verification used Playwright with the installed Google Chrome. UI UX Pro Max informed role placement and accessible controls. Impeccable and the independent screenshot review informed refinements. Astryx and Taste guidance informed the authoring controls.
- Actual model allocation included GPT-6.1 Terra Low for inventory, GPT-6.2 Sol Medium for lab integration, student lifecycle and browser checks, and GPT-6.2 Astra Medium for architecture and visual review. The interactive session handled integration and sequencing. No metered model API ran in verification.
