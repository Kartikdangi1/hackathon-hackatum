# Decision log

Newest first. Add a row for every decision; never delete one (mark it superseded instead).

| Date | Decision | Why | Status |
| --- | --- | --- | --- |
| 2026-11-28 | Moonshot direction (brief v2): three-state gate (true / minimise or hint / withhold), never falsely deny; prove against a steelman single prompt on held-out human-labelled questions (gate recall, false-denial rate) | Gated facts and trust thresholds are published; the untested risk is invented denials | Proposed; v3-v6 iterations running |
| 2026-11-28 | Add WebGL2 human patient avatar + standalone Avatar Generator SDK (`vip/avatar.py`, `web/avatar-sdk.js`, `/avatar-studio`) driven by persona vectors, continuous `age`/`gender` morphing, and 3D adaptive trust vectors; keep student webcam emotion recognition cut | Owner request (Kartik): embodiment must look human, show persona-specific FACS emotions & adaptive trust changes live, and expose an easy SDK for the upcoming patient engine while staying EU AI Act safe | Active (updates avatar item in 2026-11-27 cut list) |
| 2026-11-28 | Keep OpenAI realtime voice for the demo; Sesame CSM / CosyVoice 2 only later, behind `/api/tts`, for cases with vocal clinical cues | Our case has no vocal distress; GPU server, extra latency and ~30 h left | Active |
| 2026-11-28 | Voice delivery planned per reply from persona traits (opener, gap, prosody, length, trust) and injected as a temporary system note | Fixed pause+filler rhythm was a noticeable pattern; traits are the hook for future metrics | Active |
| 2026-11-28 | Build the patient engine on the resume pipeline's pattern (source-of-truth ledger, have/bridge/gap gate, deterministic verifier, pre-approved phrasings) plus new turn state (unlocked set, write-once said ledger, trust/bluff/openness); port the pattern, not the code | Same problem: adaptive text that can stretch but never invent | Proposed |
| 2026-11-28 | Live voice: the browser decides when the patient replies, from the transcript (noise dropped, unfinished held, graceful barge-in); server VAD only segments | Two real tests: server-driven replies answered noise and every pause | Active |
| 2026-11-28 | Develop on `gpt-realtime-mini`, switch to `gpt-realtime` for the final demo; cap reply tokens; live voice auto-stops after 10 min | Only $20 of credit until the Avelios key arrives; live audio is the main cost | Active |
| 2026-11-28 | Until the OpenAI key arrives: text turns via any OpenAI-compatible provider (`VIP_TEXT_PROVIDER`), voice via browser speech recognition + synthesis | Keeps the demo usable with free/open-source models; OpenAI path unchanged once the key comes | Active |
| 2026-11-28 | Run VIP in Docker via `container.bash` / `container.ps1` (wiki pattern); audio stays in the host browser; port bound to 127.0.0.1 | One command on Mac and Windows; mic passthrough into Docker is unreliable; server mints keys billed to us | Active |
| 2026-11-27 | Kartik = Person A (voice and demo); Samarth = Person B (patient engine and evaluation) | Team split | Active |
| 2026-11-27 | Live-voice fact tagging runs after each reply, not before | Keeps it off the latency path | Active |
| 2026-11-27 | Devpost title proposal: "Anamnesis: The Patient Who Won't Tell You Everything"; sponsor: Avelios only | Title must be final at registration; one project per team | Proposed, team to confirm before Sat 10:00 |
| 2026-11-27 | All project knowledge lives in this repo under `docs/`, every detail included (owner's instruction) | One source of truth for the team | Active |
| 2026-11-27 | Tune personas with prompt evolution (GEPA-style), not RL | Literature scan: GEPA outperforms RL; RL invites reward hacking | Active |
| 2026-11-27 | Evaluate on at least two backbone models and validate the LLM judge on ~50 human-labelled turns | "Lost in Simulation" (up to 9-point swings); VSP evaluations lack validated judges | Active |
| 2026-11-27 | Differentiate from Patients With Personality / MedConceal: voice, canon locking, false-premise robustness, consequences, statistics | Personality + selective disclosure is already published | Active |
| 2026-11-27 | v0 stack: FastAPI + static page; live voice via OpenAI realtime over WebRTC with ephemeral keys; auto demo via chat model + TTS | Lowest latency path with the provided key; no build step | Active |
| 2026-11-27 | Demo case: chest-pain bus driver (slides' own patient); Emma (asthma) kept as alternative | Judges recognise it | Proposed, team to confirm |
| 2026-11-27 | Personas: dry-humoured downplayer and anxious catastrophiser on one case; doctors: thorough vs rushed/jargon | "Two patients with the same disease feel different" | Active |
| 2026-11-27 | Core = PROOF (consultation as event in a patient's life) + PALIMPSEST snapshots/replay + adversarial benchmark; VITA precompilation only if latency needs it | Research-log final verdict, combined with first-principles synthesis | Active |
| 2026-11-27 | Cut: login/UI polish, multiple specialties, business plan, webcam emotion classification, heavy RL, learner models, trust/empathy scores, 3D avatars | Not judged, risky (EU AI Act Art. 5(1)(f)) or unvalidated | Active |
| 2026-11-27 | Minimising ("now and then") allowed; stating anything the case file contradicts is not; revealed facts never revert | Slides judge "no contradictory facts" but show minimising | Active |
| 2026-11-28 | Voice diversity: per-persona voice profile (voice, speed, identity notes; automatic from age, gender, traits) plus per-reply variation from arousal, fatigue, trust and drift | Distinct patients and non-uniform replies with no added latency; see [voice-diversity.md](voice-diversity.md) | Active, not yet judged by ear |
