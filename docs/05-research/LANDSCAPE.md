# Literature landscape for VIP (Eidothea scan, 2026-11-27)

29 arXiv probes, one per research area, 2023-01 to 2026-11; 1,624 unique papers, tagged with the
`vip` taxonomy (7 groups) and ranked by Semantic Scholar citations. Raw listing: `probes-ranked-listing.md`.
Reproduce with Eidothea (`claude/jolly-galileo-gney38`):
`eidothea scan-arxiv-vip --out data/vip/probes` then `eidothea probe-landscape …`.

**Evidence level:** titles and abstracts only. No paper has been read in full yet; treat every
"shows" below as "the abstract claims". arXiv only: journals (JMIR, npj Digital Medicine, Medical
Education) are not covered.

## Where the field is moving

Growth = papers in 2025-H2 + 2026-H1 over 2024-H2 + 2025-H1.

| Area | Papers since 2023 | Growth | Read |
| --- | --- | --- | --- |
| Sycophancy / false premises | 521 | 5.9× | Fastest-growing; judges' biggest unspoken failure mode |
| Red teaming agents | 1,018 | 4.5× | Template for adversarial student bots |
| LLM-as-a-judge reliability | 1,285 | 4.0× | Our judge must be validated, not trusted |
| Secret leakage / contextual integrity | 212 | 3.9× | Direct analogue of selective disclosure |
| Long-term memory | 398 | 3.8× | Consistency over 15+ minutes |
| RL for patients / doctors | 112 | 2.9× | Patient simulators now used to train doctor models |
| Personality simulation | 288 | 2.5× | |
| Dialogue hallucination | 355 | 2.5× | |
| User simulators | 479 | 2.4× | Known to be unreliable proxies |
| Full-duplex speech | 347 | 2.4× | |
| Simulated patients | 135 | 1.7× | 36 papers in 2026-H1 alone |
| Turn-taking | 440 | 1.9× | |
| Emotional TTS | 191 | 1.4× | Mature; use an API, do not research |
| Talking avatars | 321 | 1.2× | Generic; low ROI for this challenge |
| Nonverbal affect in clinical talk | 34 | – | Almost no work; confirms webcam emotion is thin and risky |

## A. Patient engine: our closest competitors

| Paper | What the abstract claims | What it means for us |
| --- | --- | --- |
| [Patients With Personality](https://arxiv.org/abs/2606.17441) (2026-05) | HEXACO personality parameters over a latent patient state; fixes oversharing with selective disclosure | **Personality + selective disclosure is no longer novel.** Cite it; differentiate on voice, canon locking, false-premise robustness and consequences |
| [MedConceal](https://arxiv.org/abs/2604.08788) (2026-04) | Hidden fears, misconceptions and barriers; clinician must elicit under partial observability | Validates our tier-3 hidden concern (father's death); a benchmark for the doctor side, not a trainer |
| [PatientSim](https://arxiv.org/abs/2505.17818) (2025-05) | Persona-driven doctor–patient simulator | Baseline to name |
| [PatientHub](https://arxiv.org/abs/2602.11684) (2026-02) | Unifies 16 patient simulators, profiles and metrics | Possible ready-made baselines and metrics |
| [EvoPatient](https://arxiv.org/abs/2412.11716) (2024-12) | Standardized patients improved by doctor–patient agent coevolution | Prior art for self-play |
| [State-aware patient simulator](https://arxiv.org/abs/2403.08495) (2024-03) | Explicit patient state for interactive evaluation | Prior art for state outside the LLM |
| [Voice-enabled virtual patient](https://arxiv.org/abs/2511.00709) (2025-11) | Voice VP adhering to clinical profiles (mental health) | Voice VPs exist; latency and turn-taking still unmeasured there |
| [Multi-rater VSP evaluation](https://arxiv.org/abs/2610.29312) (2026-10) | Existing evaluations use one backbone, small panels or unvalidated LLM judges | **Exactly the gap our evaluation should close** |
| [DischargeSim](https://arxiv.org/abs/2509.07188) (2025-09) | Post-visit doctor–patient education benchmark | Closest to PROOF; they test the doctor's teaching, not what the patient then does |

Consistency and sycophancy:
- [Consistently Simulating Human Personas with Multi-Turn RL](https://arxiv.org/abs/2511.00222): persona drift and self-contradiction; defines prompt-to-line, line-to-line and Q&A consistency. **Adopt these three as our consistency metrics.**
- [SYCON Bench](https://arxiv.org/abs/2505.23840): multi-turn sycophancy, "Turn of Flip" (how fast the model gives in). **Adopt for false-premise resistance.**
- [LoCoMo](https://arxiv.org/abs/2402.17753) and [HaluMem](https://arxiv.org/abs/2511.03506): long-term memory and memory hallucination.
- [AirGapAgent](https://arxiv.org/abs/2405.05175), [PrivacyLens](https://arxiv.org/abs/2409.00138): isolate private data from the conversing model. Same principle as gating facts outside the LLM.

## B. Voice and turn-taking

- [Moshi](https://arxiv.org/abs/2410.00037) is the reference full-duplex model (923 citations).
- [Full-Duplex-Bench](https://arxiv.org/abs/2503.04721) and [v1.5](https://arxiv.org/abs/2507.23159): turn-taking and overlap metrics. **Reuse for our latency/interruption report.**
- [Talking Turns](https://arxiv.org/abs/2503.01174), [Voice Activity Projection](https://arxiv.org/abs/2401.04868), [ECHO paired turn-taking](https://arxiv.org/abs/2609.17360) (yield vs backchannel).
- [NonverbalTTS](https://arxiv.org/abs/2507.13155): sighs, laughs, breaths. Cheap realism for the downplayer via TTS instructions.
- [ASR accuracy bias across speakers](https://arxiv.org/abs/2405.06150): test with accented team members.

## C. Embodiment

Talking-head and dyadic listening-head work ([INFP](https://arxiv.org/abs/2412.04037), [DualTalk](https://arxiv.org/abs/2505.18096)) is strong but generic. Nonverbal affect in clinical conversation has 34 papers. Skip for v1.

## D. Feedback and extraction

- [MedSimAI](https://arxiv.org/abs/2503.05793): simulation plus formative feedback for deliberate practice. Closest feedback prior art.
- [Foundation metrics for healthcare conversations](https://arxiv.org/abs/2309.12444), [empathy vs real physician–patient talk](https://arxiv.org/abs/2405.16402).
- [NoteChat](https://arxiv.org/abs/2310.15959): synthetic conversations from clinical notes. A way to generate case files.
- [README](https://arxiv.org/abs/2312.15561): jargon to lay terms. A source for the patient's "does not understand" list.

## E. Evaluation

- LLM judges have position and other biases ([CALM](https://arxiv.org/abs/2410.02736), [position bias](https://arxiv.org/abs/2406.07791)) and fall short in expert domains ([2410.20266](https://arxiv.org/abs/2410.20266)). **Validate our judge against human labels on about 50 turns and report agreement; prefer ledger checks where possible.**
- [Lost in Simulation](https://arxiv.org/abs/2601.17087): agent success varied up to 9 points across user-simulator LLMs. **Run the harness on at least two backbones and report the spread.**
- Automated red teaming ([GOAT](https://arxiv.org/abs/2410.01606)) as the template for adversarial student bots.

## F. Adaptation

- [GEPA](https://arxiv.org/abs/2507.19457): reflective prompt evolution beats RL on several tasks. **Use it to tune persona prompts against our metrics instead of RL.**
- [Baichuan-M2](https://arxiv.org/abs/2509.02208): patient simulators and verifiers used to train a medical model. Patient simulation is becoming training infrastructure.
- Environment design ([No Regrets](https://arxiv.org/abs/2408.15099), [Eurekaverse](https://arxiv.org/abs/2411.01775)) and learner modelling ([Agent4Edu](https://arxiv.org/abs/2501.10332)): background for an adaptive case generator later.

## What changes in the plan

1. Cite and differentiate from Patients With Personality, MedConceal, PatientSim and DischargeSim in the pitch.
2. Evaluation metrics: line-to-line and Q&A consistency (2511.00222), Turn of Flip (SYCON), Full-Duplex-Bench turn-taking, leak rate, persona identification. Report a spread over two backbones.
3. Validate the LLM judge against about 50 human-labelled turns.
4. Tune personas with GEPA-style prompt evolution against those metrics.
5. Add nonverbal vocalisations (sighs, nervous laughs) to the persona TTS instructions.

**Not found:** EasyMED is not on arXiv under that title (it may be ACL-only). Unverified.
