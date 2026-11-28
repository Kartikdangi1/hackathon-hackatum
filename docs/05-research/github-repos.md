# GitHub projects we can adapt fast (scan 2026-11-27)

About 30 GitHub searches across our research areas, ranked by how fast we could adapt each project.
**Evidence level:** metadata only (stars, licence, last push, description). No code has been read yet;
check a repo before building on it. **Licence matters:** MIT/Apache/BSD = we may copy and adapt code;
no licence = all rights reserved: read it for ideas, do not copy code.

## Top picks (adapt this weekend)

| # | Repo | ★ | Licence | Owner | Why it fits / how to adapt |
| --- | --- | --- | --- | --- | --- |
| 1 | [mo374z/PatientsWithPersonality](https://github.com/mo374z/PatientsWithPersonality) | 11 | MIT | B | Code for the paper closest to us (HEXACO personality + selective disclosure). Port its persona parameters into `personas.json`; run it as the baseline we must beat |
| 2 | [openai/openai-realtime-agents](https://github.com/openai/openai-realtime-agents) | 7.0k | MIT | A | Official realtime patterns: agent handoffs and **output guardrails on transcripts**. The template for our fact validator in voice mode |
| 3 | [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo) | 27.8k | MIT | B | YAML test suites, assertions, red teaming, CI. Fastest way to the adversarial-student harness (false premises, jargon, leak fishing) with pass rates |
| 4 | [gepa-ai/gepa](https://github.com/gepa-ai/gepa) | 7.6k | MIT | B | Reflective prompt evolution. Tune persona prompts against our metrics (decision: prompt evolution, not RL) |
| 5 | [Sahandfer/PatientHub](https://github.com/Sahandfer/PatientHub) | 23 | MIT | B | 16 patient simulators plus standard metrics in one framework. Ready-made baselines and metric definitions |
| 6 | [openai/openai-realtime-console](https://github.com/openai/openai-realtime-console) | 3.6k | MIT | A | Event inspector for the realtime API. Use it to debug sessions, VAD and event names when wiring the real key |
| 7 | [attenlabs/saa-sdk](https://github.com/attenlabs/saa-sdk) | 133 | Apache-2.0 | A | Addressee detection: ignores background speech before transcription. Directly answers "plan for a loud room" |
| 8 | [confident-ai/deepeval](https://github.com/confident-ai/deepeval) | 19.7k | Apache-2.0 | B | Conversational metrics (role adherence, knowledge retention, etc.) to complement our ledger checks |
| 9 | [openspline/openspline](https://github.com/openspline/openspline) | 444 | MIT | A | "Give a face to your voice AI in 5 lines": realtime avatar video. Optional embodiment if voice is done early |

## Code read 2026-11-28 (after the first live-voice test)

Read with `gh api` (README + key files; not run). Verified: licence, last push, file layout.

| Repo | Licence · last push | What the code actually does | Use for us |
| --- | --- | --- | --- |
| mo374z/PatientsWithPersonality | MIT · 2026-11-23 | Per clinician turn, a meta-LLM classifies which case fields were asked and the question form; **only the requested fields enter the prompt**, in a variant (original / downplayed / denied for lifestyle; original / fuzzy / omitted for medical) chosen from HEXACO traits (H gates lifestyle, C gates medical). 7 baseline simulators behind one interface in `patient_simulator/patients/`; configs for gpt-4o, gpt-5.4-nano, Gemini, Claude, Qwen | The disclosure model for our voice gate (facts out of the prompt until asked); our tier-2 `minimised` = their "downplayed". Baseline for B's harness |
| openai/openai-realtime-agents | MIT · 2026-01-07 | `guardrails.ts`: after each realtime output, a small model classifies the transcript; on a trip it sends a corrective message so the agent redirects. `chatSupervisor`: the realtime agent handles chit-chat itself and calls a tool to get every substantive answer from a stronger text model | Two ways to gate facts in voice: (1) post-hoc leak check + correction; (2) a `recall_fact` tool the server answers with the gated variant, so the validator sits in the loop (one extra round trip only for fact questions) |
| pipecat-ai/smart-turn | BSD-2 · 2026-11-09 | v3.2 audio-native end-of-turn model, 23 languages, 8 MB int8 CPU / 32 MB GPU, 16 kHz PCM up to 8 s, ~10–100 ms inference, run after a VAD reports silence. Knows "I can't seem to, um ..." is unfinished | Later upgrade for turn-taking: run it ourselves (browser ONNX or server) and send commit + response.create to the realtime session ourselves instead of server VAD. Not this weekend's first step |
| attenlabs/saa-sdk | Apache-2.0 (SDK) · 2026-11-03 | Client SDK for a **hosted** classifier that drops speech not addressed to the device (side talk, media, the agent's own playback) | Skip: hosted service, not open model code; headset + noise threshold covers our case |

## Patient simulators (ideas, baselines, competitors)

| Repo | ★ | Licence | Note |
| --- | --- | --- | --- |
| [SamuelSchmidgall/AgentClinic](https://github.com/SamuelSchmidgall/AgentClinic) | 385 | MIT | Doctor/patient/measurement agents and bias tests; patient-agent prompts and case format worth reading |
| [dek924/PatientSim](https://github.com/dek924/PatientSim) | 54 | none | NeurIPS 2025 persona-driven simulator; [patientsim-pkg](https://github.com/ljm565/patientsim-pkg) is its package (licence unclear) |
| [ZJUMAI/EvoPatient](https://github.com/ZJUMAI/EvoPatient) | 26 | none | ACL 2025, standardized patients via agent coevolution |
| [FAIRHealth/MedConceal](https://github.com/FAIRHealth/MedConceal) | 0 | none | COLM 2026 hidden-concern benchmark |
| [keyeun/adaptive-vp](https://github.com/keyeun/adaptive-vp) | 5 | none | Virtual patient that adapts to the trainee |
| [Hesamation/simumed](https://github.com/Hesamation/simumed) | 0 | MIT | Case simulator: dialogue, handover, orders, labs, scored review |
| [Ashi-10101/stitched-patient](https://github.com/Ashi-10101/stitched-patient) | 0 | MIT | LLM patient tied to the Pulse physiology engine: an idea for consistent vitals |
| [igembitsky/virtual-standardized-patient](https://github.com/igembitsky/virtual-standardized-patient) | 4 | MIT | Offline, laptop-only standardized patient |
| [Able0401/voice-standardized-patient](https://github.com/Able0401/voice-standardized-patient) | 0 | MIT | One-page voice standardized patient |
| [FreedomIntelligence/Awesome-LLM-Patient-Simulators](https://github.com/FreedomIntelligence/Awesome-LLM-Patient-Simulators) | 137 | none | Curated paper list; cross-check against our literature scan |

**Competitor watch (voice patients for medical education):** [bedriyan/medkit-app](https://github.com/bedriyan/medkit-app) (338★, voice-first patient simulator in the browser, no licence) and [Hendrik2001/diagnosify](https://github.com/Hendrik2001/diagnosify) (voice-driven, won 1st place, €10k, at a hackathon in Amsterdam). Judges may have seen similar demos: our edge must be measured consistency, not "it talks".

## Voice, turn-taking and full duplex

| Repo | ★ | Licence | Note |
| --- | --- | --- | --- |
| [pipecat-ai/pipecat](https://github.com/pipecat-ai/pipecat) | 17.5k | BSD-2 | Leading open voice-agent framework; plan B if we leave the OpenAI realtime path (cascaded STT → LLM → TTS with our validator in the middle) |
| [livekit-examples/agent-starter-react](https://github.com/livekit-examples/agent-starter-react) | 970 | MIT | Polished voice frontend for LiveKit Agents; UI ideas for Devpost's UI/UX criterion |
| [Soul-AILab/SoulX-Duplug](https://github.com/Soul-AILab/SoulX-Duplug) | 338 | Apache-2.0 | Plug-and-play streaming semantic VAD |
| [ASLP-lab/Easy-Turn](https://github.com/ASLP-lab/Easy-Turn) | 168 | Apache-2.0 | Open turn-taking detection model and dataset |
| [kyutai-labs/moshi](https://github.com/kyutai-labs/moshi) | 11.6k | Apache-2.0 | Reference full-duplex model; needs a GPU, not for this weekend |
| [DanielLin94144/Full-Duplex-Bench](https://github.com/DanielLin94144/Full-Duplex-Bench) | 358 | unclear | Turn-taking and overlap metrics for our latency report |
| [dograh-hq/dograh](https://github.com/dograh-hq/dograh) | 6.3k | BSD-2 | Self-hosted voice AI platform |

## Evaluation, sycophancy and user simulation

| Repo | ★ | Licence | Note |
| --- | --- | --- | --- |
| [sierra-research/tau2-bench](https://github.com/sierra-research/tau2-bench) | 2.5k | MIT | Reference user-simulator design (the paper "Lost in Simulation" tests it) |
| [lechmazur/sycophancy](https://github.com/lechmazur/sycophancy) | 72 | none | Sycophancy benchmark and leaderboard |
| [debu-sinha/sycobench-600](https://github.com/debu-sinha/sycobench-600) | 8 | MIT | ACL Findings sycophancy and correction-selectivity benchmark: probe ideas for false premises |
| [YusufCelebii/PARROT](https://github.com/YusufCelebii/PARROT) | 14 | MIT | Persuasion and agreement robustness benchmark |

## Not searched or blocked
Direct repo lookups outside this session's scope were refused; the projects above came from search.
Not yet checked: code quality, whether the patient repos actually run, and the Smart Turn model
(pipecat-ai/smart-turn) for turn detection.
