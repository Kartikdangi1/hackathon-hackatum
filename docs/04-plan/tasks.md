# Task board (single source for what to do next)

**Latest status (2026-11-28 ~11:00):** engine wired into the page and stress-tested; see
[../06-prototype/current-version.md](../06-prototype/current-version.md) for what is built and the open items.

Updated 2026-11-28 ~01:30 after the first real live-voice test. Replaces the scattered checklists in
`person-a-voice-demo.md`, `work-split.md` and `06-prototype/v0.md` (those keep the background).
A = Kartik (voice and demo), B = Samarth (patient engine and evaluation). Tick boxes here.

**Deadlines:** Devpost registration done (Kartik, confirmed 2026-11-28) · **final submission
Sun 29.11, 10:00** (edits allowed until then) · pitches Sunday.

## P0: now

- [ ] **Avelios key** (A): Marten takes DMs after Sat 10:00. Not blocking: Kartik's own $20 OpenAI
  credit works (see [`08-setup/openai-budget.md`](../08-setup/openai-budget.md)).

## P1: Saturday, voice and demo (A)

- [x] **Turn-taking redesign** (2026-11-28, after test 2 "never waits, too fast"): browser decides
  replies from transcripts (noise dropped, unfinished sentences held, graceful barge-in), English
  transcription. Design: [voice-turn-taking.md](voice-turn-taking.md). Verified in simulation only.
- [x] **Mic cleaning before the model**: RNNoise + noise gate in the browser (vendored, offline),
  browser denoiser off to avoid stacking. Design + papers: [voice-noise.md](voice-noise.md).
  Verified on synthetic noise only.
- [x] **Persona-driven delivery** (2026-11-28): per-reply plan (opener, gap, prosody, length,
  trust) from persona traits; no fixed "pause + uh" pattern; zero added latency; metrics plug in via
  `/api/voice/plan`. [voice-persona-delivery.md](voice-persona-delivery.md). Verified in simulation.
- [ ] **Retest live voice with the new defaults** (silence detector 500 ms, noise threshold 0.6,
  headset noise reduction). Done when: 3 minutes of talking in a quiet room with no reply nobody
  asked for, and the latency panel's "you stopped → patient audio" P50 is written into
  [`06-prototype/v0.md`](../06-prototype/v0.md). Tune threshold 0.5–0.8 and silence 400–700 ms;
  then repeat in the noisy hall. First test (headset, `gpt-realtime`, semantic detector): slow and
  phantom replies; model share was only 270–350 ms, so the wait was the turn detector.
- [ ] Later, only if phantom/early turns remain after tuning: open smart-turn model (8 MB, knows
  "um ..." is unfinished) as our own turn detector instead of server VAD.
- [ ] **Try the newer realtime models.** The project lists `gpt-realtime-2`, `gpt-realtime-2.1`,
  `gpt-realtime-2.1-mini`, `gpt-realtime-1.5` (untested). Allow them on the platform, set
  `VIP_REALTIME_MODEL` with `-r`, compare latency and how well he stays in character.
- [ ] **Disclosure gate for live voice** (A with B). Live voice has no gate outside the prompt: the
  realtime model holds every fact, and in the first test he volunteered the chest tightness after an
  "um". Plan, in order (patterns from code read in
  [`05-research/github-repos.md`](../05-research/github-repos.md)):
  1. **Done 2026-11-28** (voice rules appended in `/api/realtime/session`; tagger returns `leaks`,
     red in the panel, saved in the log). Quick (1 h): tighten the voice prompt (answer only what was asked; tier 2 minimised first;
     tier 3 only after warmth) and flag leaks: after each reply the tagger marks tier-2/3 facts given
     without a matching question (red in the facts panel, counted in the session log).
  2. Real gate (half day): take tier-2/3 facts **out of the realtime prompt**
     (PatientsWithPersonality) and give the model a `recall_fact(topic)` tool the server answers
     with the gated variant (minimised first, full on follow-up, tier 3 after warmth), the
     chatSupervisor pattern of openai-realtime-agents. Chit-chat stays instant; fact questions add
     one round trip. This puts B's validator in the voice loop.
- [x] **Fact tagger accuracy**: stricter prompt + doctor's question as context; "She made me come" → no facts (checked live). Was: it tagged `ice` on "She made me come". Check 10 replies, tighten the
  tag prompt (only facts actually stated).
- [x] **Persona contrast** (2026-11-28): `scripts/persona_contrast.py`, numbers in [persona-contrast.md](../06-prototype/persona-contrast.md) (5.5 vs 15.1 words/reply; minimising 18.2 vs 5.0 per 100 words).
- [ ] **Emotion in the voice** (must-have): if flat, add tone cues to the persona `style`.
- [x] **Judge-facing screen**: done: bigger transcript, tuning behind a "Voice tuning" toggle, live persona switch without reload, and live human patient avatar + adaptive trust HUD (`web/index.html`, `/avatar-studio`).
- [x] **Human patient avatar + Avatar Generator SDK** (2026-11-28): WebGL2 dual-mesh portrait rig (`web/avatar-sdk.js`, `vip/avatar.py`, `/avatar-studio`) with continuous age/gender morphing, FACS emotions, Ekman bluff micro-expressions, 3D adaptive trust vectors, and WebRTC/TTS/SpeechSynthesis lip-sync ([avatar-and-sdk.md](avatar-and-sdk.md)).
- [ ] **Latency numbers for the pitch**: `--bench` once with the final model (30 realtime turns,
  costs credit) plus the live panel's perceived P50/P95.

- [x] **Embodied first-person inner state** (2026-11-28): `vip/inner_life.py` + `vip/data/inner_life.json`, every feeling cites a case fact (test-enforced), persona-specific "how you carry it", in the live voice prompt. Not yet heard by ear. Roadmap §1.
- [x] **Memory of the doctor across visits + teacher difficulty switch** (2026-11-28): `vip/memory.py`, Visit switch (first / remembered / after good / after bad), auto-save on Stop, trust meter graded on gain, "will remember that" toast. Verified in simulation. Roadmap §2.
- [x] **Naturalness score vs PriMock57** (2026-11-28): `scripts/naturalness.py`; best session 59/100 (fillers match; too wordy, too slow). See [../05-research/turn-gaps.md](../05-research/turn-gaps.md). Next: show it live in the page.
- [ ] Game mechanics (silence timer, doctor timing → trust, "will remember that", live trust meter):
  [../03-ideas/game-dialogue-mechanics.md](../03-ideas/game-dialogue-mechanics.md).

## P1: Saturday, engine and evaluation (B)

- [x] **Patient engine core built** (2026-11-28, on Kartik's request): `vip/engine.py` (gate, trust,
  bluff, said ledger, lint), `vip/validate.py`, `/api/engine/*`; text loop with validate → retry →
  fallback. Tests: `tests/test_engine.py`. **Not yet wired into the page** (web/app.js was being
  edited concurrently): live voice must send `engine: true` + per-turn `/api/engine/turn` notes;
  text mode must call `/api/engine/patient_turn`. Still open: evaluation harness (2 personas × 3
  doctor bots × 30 runs), lay/true phrasings per fact.

- [ ] Patient engine per [patient-engine-from-resume-pipeline.md](patient-engine-from-resume-pipeline.md); send its trust and persona
  vector to the voice via `state.trust` / `personas.json` (contract in
  [voice-persona-delivery.md](voice-persona-delivery.md)).

- [ ] Mentor review of the case file (`vip/data/case_chest_pain.json`).
- [x] Validator outside the LLM: `vip/validate.py` + engine keeps only allowed `fact_ids`, write-once said ledger; results visit adds a news-leak check (2026-11-28).
- [x] False-premise and jargon tests (`tests/test_haiku_stress_fixes.py`, 2026-11-28).
- [ ] Port PatientsWithPersonality's disclosure grid / HEXACO persona parameters (MIT) where they
  beat ours; run it as the baseline we must beat.
- [x] Evaluation harness (2026-11-28: `stress_sim.py` 7 doctors, Haiku agent doctors via `agent_turn.py`, see stress-test.md): doctor personas × patient personas × N runs, metrics from
  [`demo-and-evaluation.md`](demo-and-evaluation.md). **Second backbone is now cheap:**
  `VIP_TEXT_PROVIDER=groq|gemini|ollama` ([`08-setup/no-openai-key.md`](../08-setup/no-openai-key.md)),
  which answers "Lost in Simulation" (run on ≥ 2 backbones).

## P2: Sunday before 10:00 — final submission deadline (both)

- [ ] Backup video (2–3 min, unlisted YouTube, linked on Devpost) and 3:2 screenshots/thumbnail.
- [ ] Rehearse the demo twice at the table with the headset; text fallback open in a second tab.
- [ ] Final Devpost text, metrics with confidence intervals, links.

## Decisions needed (team)

- [ ] **Demo script steps 3–4** (post-visit world, rewind a turn) have no code. Either build a
  minimal rewind in text/auto mode (truncate history at a turn and re-ask; cheap) or drop both
  steps from the script. Recommendation: drop the post-visit world; build rewind only if P1 is done.
- [ ] **Realtime speech-to-speech vs STT → engine → TTS**: recommend keeping realtime for the demo
  (model share ~300 ms measured) and the browser-voice path as fallback; the cascade would allow
  the validator in the loop but adds latency.
- [ ] **Case**: chest-pain bus driver is implemented; confirm and drop Emma.

## Done (2026-11-28)

- [x] Devpost project registered (title, team, sponsor Avelios).
- [x] One-command Docker on Mac/Windows ([`08-setup/docker.md`](../08-setup/docker.md)).
- [x] First live-voice test with a real key; turn-taking defaults fixed (silence detector, noise
  reduction, honest latency metric); session config verified against the API.
- [x] Runs without the OpenAI key (other text providers + browser voice).
- [x] Cost guards for the $20 credit; model allow-list set.
