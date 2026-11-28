# VIP: current version and session context (2026-11-28, ~11:00)

One page for anyone picking this up. Owner of voice + demo: Kartik (Person A). Branch
`claude/jolly-galileo-gney38` = `main`. Run: `./container.bash` (Mac) / `.\container.ps1` (Windows),
open http://localhost:8000 in Chrome (Ctrl+Shift+R after updates). Tests: `./container.bash --test`
(81 pass). Final Devpost deadline: **Sun 29.11, 10:00** (registration done).

## Architecture diagram

**For the 3-minute pitch:** [architecture-pitch.png](architecture-pitch.png) (5 boxes; the engine box shows example trust bars with tier thresholds;
source `scripts/arch_pitch.py`). The challenge asks for a live demo (video backup allowed) and at most a slide or
two or a quick architecture sketch, all within 3 minutes.

**Full implementation:**

![VIP architecture](architecture.png)

Whole implementation on one page: browser, backend, OpenAI, case data, and the offline pipeline; ①–④ show one
live voice turn. Source: `scripts/arch_diagram.py` → `architecture.svg` (edit the boxes there when the code
changes); the PNG is the SVG rendered at 2× in Chromium.

## What the app does now

| Layer | What | Code | Status |
| --- | --- | --- | --- |
| Run | One-command Docker on Mac/Windows; key + model setup prompts; no-store caching | `container.*`, `.docker/`, `vip/server.py` | verified |
| Mic | RNNoise + noise gate in the browser (vendored), browser denoiser off | `web/app.js` `cleanMic`, `web/vendor/noise-suppressor/` | verified on synthetic noise |
| Turn-taking | Hands-free (default): server VAD 350 ms segments; browser replies only to real words (noise/fillers/transcriber echo dropped, unfinished sentences held ≤ 1.8 s, graceful barge-in). Push-to-talk test mode (hold Space) | `web/app.js` `turnKind`, `startLive` | voice-tested |
| Patient engine | Fact gate: bounded concept tagging, trust (empathy/open Q up; jargon, judgement, profanity, blame, pressure, interruptions, 3+ questions down), tier gate with persona thresholds + bluff, follow-up release, write-once said ledger, cover sheet, per-turn "CASE FACTS FOR THIS REPLY ONLY" note | `vip/engine.py`, `vip/engine_api.py`, `vip/validate.py` | voice-tested; stress-tested in text |
| Live voice wiring | Session `engine: true` (hidden facts not in prompt); per reply `/api/engine/turn` note (600 ms race, safe fallback) + delivery plan + "you already said" lines | `web/app.js` | voice-tested |
| Text / auto demo | Full engine loop: gate → LLM → validator → regenerate on repeat/empty → varied fallback → ledger | `/api/engine/patient_turn` | stress-tested |
| Delivery | Per-reply opener/gap/prosody/length from persona traits; gaps from PriMock57; never same opener twice | `vip/delivery.py`, `vip/data/voice_traits.json` | |
| Voice profiles | Per-persona voice settings + per-reply variation (per-reply speed needs one line in app.js) | `vip/voices.py` (voice-diversity session) | not heard yet |
| Inner life | First-person lived moment; every feeling cites a case fact; hidden facts only as feelings | `vip/inner_life.py`, `vip/data/inner_life.json` | |
| Memory | Returning patient remembers the doctor (teacher Visit switch: first / remembered / after good / after bad); trust graded on gain; "will remember that" toast | `vip/memory.py` | simulated |
| Avatar | Talking-head / 3D avatar work by a separate concurrent process | `vip/avatar.py`, `web/avatar-*.js` | not reviewed by this session |
| Lip-sync (2026-11-28) | Live replies: Realtime transcript deltas -> English G2P -> 15 Oculus visemes (`textToVisemeUnits`), cursor clocked by the playing audio (time-domain RMS voicing; holds at word starts in pauses, snaps to punctuation, adapts rate). Formant guess only while no text is queued. Checked on TTS audio: phrase starts within ~0.1 s, end within 0.07 s. Lower lip fix: `mouthClose` capped at the open jaw (on a shut jaw it pushed the lower lip up to the nose on M/B/P), PP/FF press/roll companions reduced | `web/avatar-3d.js`, `web/avatar-sdk.js` (`pushSpeechText`/`endSpeechText`/`resetSpeechText`), `web/app.js` | browser-tested, not in pytest |
| Teacher & evaluation tools (2026-11-28) | Results visit (SPIKES), OSCE station (Calgary-Cambridge, timer), spouse in the room, case certification (5 bot doctors, certificate per case hash), patient twins (FHIR in), FHIR R4 export, AI-scribe check, extraction benchmark | `vip/bad_news.py`, `vip/osce.py`, `vip/companion.py`, `vip/certify.py`, `vip/twin.py`, `vip/fhir.py`, `vip/scribe.py`, studio ledger tab, EHR pane, debrief | tested (135 pass) + browser + live voice (results visit) |
| Persona casting | A shared case is cast onto each persona: own identity, pronouns, life details (`persona_cases.json`); medical facts unchanged | `vip/casting.py`, `tests/test_casting.py` | stress-tested (rounds 11–14) |
| Second case | Female patient: Grete Hoffmann, 76, heart failure (case `heart_failure`, persona `proud_widow`, voice sage). Pick "Proud widow (Grete, 76)" in the Patient dropdown; each persona names its case, the page sends it | `vip/data/case_heart_failure.json`, `tests/test_case_heart_failure.py` | tested (92 pass) |
| Evaluation | Naturalness vs PriMock57 (words/turn, fillers, filler openers, short turns, gap); 6-doctor stress harness with judge | `vip/naturalness.py`, `scripts/naturalness.py`, `scripts/stress_sim.py` | verified |

## Numbers that matter [V]

- Real patients (PriMock57, 57 mock GP consults): reply gap after a question median **517 ms**; 6 words/turn; 6.34 fillers/100 words; 30.5% filler openers; 37.8% turns ≤ 3 words.
- Live voice sessions today: naturalness 9 → 40 → 59 → 48 → 45 → 35 → **52** (latest); median latency 1.8 s → 2.06 s → **1.56 s** (latest; silence ~0.8 + transcript ~0.45 + model ~0.67).
- Text leak proxy (v7–v9): single prompt leaked early 36/60 under hostile questioning; engine gate 0/60–0/40; earned-truth release reached 22/26 in the last small run (bar 80%).
- Stress test (6 doctor bots × 7 rounds, text): round 6–7 → 0 repeats, 0 validator failures, 0 false denials, 0 invented facts; trust by doctor: rude 0.05 → empathetic 0.89.
- Stress test, all 10 patients (6 personas + 4 generated cases, rounds 11–14): round 1 had identity bleed (Emma 45 said "my wife", "just a guy") and 3 false denials; rounds 13–14 → 0 contradictions, 0 false denials, 0 invented, 0 identity breaks. Details: `docs/06-prototype/stress-test.md`.
- OpenAI credit used for experiments ≈ $2.71 (v7–v9) + ≈ $1.11 (stress) of the $20; live sessions extra.

## How we got here (session timeline, 2026-11-28)

1. Docker one-command setup (wiki pattern) → pushed; no-key fallbacks (Groq/Gemini/Ollama + browser voice); cost guards; model allow-list.
2. First live tests: slow + phantom replies → silence VAD, noise reduction, honest latency; then "never waits" → transcript-gated turns; RNNoise + gate; push-to-talk; PriMock57 timing.
3. Persona delivery (no fixed "pause + uh"), inner life, memory, voice-model choice (keep OpenAI realtime; CSM/CosyVoice later), naturalness score.
4. Patient engine (resume-pipeline pattern) built; a concurrent avatar process overwrote server.py once (merged back); engine wired into the page.
5. Moonshot briefs v1–v9 (fresh agents) + merged grading (B overall); v7–v9 measured the gate in text.
6. Live tests found: cached app.js (fixed with no-store), repeats, unreachable family history, random facts on non-questions, weak reactions to abuse → fixed; stress harness (7 rounds) found the multi-question cap, text/voice parity, empty replies, validator negatives, backspace-broken regexes → fixed.

## UI ↔ backend wiring check (2026-11-28, ~15:30)

Every section was checked against the backend by a separate verifier agent (backend calls for all 6
personas plus a browser run of every panel), then fixed:
- `/api/config` returns `patient_cases` (the case each persona lives, via `vip/casting.py`); the UI's `caseView()` uses it for the facts list, Chart (EHR), Coach and the "will remember" toast.
- Live voice fact tagging (`/api/tag_facts`) now sends the patient, so Grete and Arthur are tagged against heart failure, not chest pain. `/api/doctor_turn` uses the persona's case too.
- `resetSession()`: switching patient or visit, or starting a call or auto demo, starts a fresh consultation (transcript, facts, leaks, engine state, metrics).
- Chart and name card switch immediately instead of waiting 5–8 s for the 3D head to load.
- Typing is blocked while the auto demo runs; stopping shows "Stopped."
- Casting for any persona, including custom Teacher Studio ones: no inherited "my wife" or named relatives, "talked him into", the case title loses "in a bus driver".
- The validator accepts a spelled-out age ("seventy-six"); `null` history text no longer causes a 500.
- Left as is: leaks KPI moves only in live voice (in text the gate cannot leak by construction); a Teacher template chip in `web/avatar-studio.html` points "Lukas 26M" at the `anxious` persona (Thomas): fix that in the Teacher Studio.

## Roster, avatar loading, video call (2026-11-28, ~16:00)

- **Roster: 10 patients, 6 conditions.** New: Sofia Romano 34F (asthma, easy), Leah Fischer 31F
  (migraine, standard), Lukas Weber 26M (appendicitis, challenging), Mehmet Yilmaz 54M (diabetes, hard).
  Cases are in `vip/data/case_<condition>.json`, built from the Patient Constructor's offline OSCE
  blueprints with unique names; the patients are in `vip/data/roster_extra.json`; `vip/roster.py`
  registers them at server start. "🎲 Surprise me" in the patient dropdown picks a random patient
  (a different one each time). Voices: only 10 API voices exist and the doctors keep theirs, so Sofia and
  Mehmet share a voice with Nadia and Thomas, with a different accent.
- **Avatar switching:** a first switch (Thomas → Margarete) spent ~2.6 s downloading a 14 MB GLB plus
  the face map and model preparation (~5–6 s in total). `preloadModels3D()` (`web/avatar-3d.js`) now downloads and parses
  every roster rig and face map in the background after the first avatar shows (all done ~5.5 s after
  page load on localhost); a switch then downloads nothing. Next step if still slow: compress the GLBs
  (meshopt/KTX2 textures, 14 MB → ~2–3 MB).
- The call button says "Start Video Call".
- **Compressed 3D rigs** (`web/avatars3d/*.min.glb`): meshopt + quantization + WebP with gltf-transform
  4.1.1, keeping every mesh, bone and blendshape (checked by name and by morph-delta size) and every texture
  (`--prune-solid-textures false`: folding solid textures into colours turned brunette's hair white,
  because the custom hair shader ignores colour factors). Sizes 13.8/12.3/4.7 MB → 2.1/2.7/0.95 MB (30.8 → 5.8 MB).
  Decoder `web/vendor/three/meshopt_decoder.module.js` (meshoptimizer 0.22, MIT). The original `*.glb` stay
  as sources for `scripts/bake_face_textures.py`. The preload now runs in parallel with the first avatar:
  every rig and face is cached ~2 s after page load (it was ~9 s).
  Re-run: `docker run --rm -v <dir>:/w -w /w node:20-slim npx @gltf-transform/cli@4.1.1 optimize in.glb out.glb --compress meshopt --texture-compress webp --simplify false --join false --instance false --palette false --flatten false --prune-solid-textures false`.

## Open items (next)

- Live voice retest of the latest fixes (earned-truth "don't deflect", non-question replies, abuse reactions).
- Latency: 1.56 s vs 0.5 s human; biggest parts are VAD silence + transcript wait + model; prompt size grew.
- Short answers still rare in voice (4% vs 38% real); fillers close (5.1 vs 6.3).
- Rudeness detection is a phrase list (sarcasm can slip through).
- Voice E1 experiment from the briefs (does a single prompt leak in voice) not run.
- Demo assets: backup video, screenshots, Devpost final text.
- Housekeeping: the concurrent avatar process edits the same folder; stage only own files.

## Where things are written

Plan/tasks: `docs/04-plan/tasks.md` · voice design: `docs/04-plan/voice-*.md` · engine plan:
`docs/04-plan/patient-engine-from-resume-pipeline.md` · realism roadmap: `docs/04-plan/patient-realism-roadmap.md`
· moonshot series: `docs/03-ideas/moonshot-merged.md` (+ v1–v9) · stress test: `docs/06-prototype/stress-test.md`
· timing research: `docs/05-research/turn-gaps.md` · setup: `docs/08-setup/` · decisions: `docs/04-plan/decisions.md`.
