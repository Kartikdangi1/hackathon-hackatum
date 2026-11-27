# Concept library 2: research-log architectures

Six architectures and stress tests from the ChatGPT research log. All scores and targets are design hypotheses, not benchmarked results.

| Concept | Core idea | Keep for the build? |
| --- | --- | --- |
| PALIMPSEST | Patient state decoupled from the LLM; noninterference disclosure; counterfactual forking | Yes: state snapshots and replay |
| EPISTEME & CHRONOS | Patients as experiments that diagnose why a student fails; micro-drills | No: unvalidated learner models |
| VITA | Precompiled responses and audio; fast path + generative fallback | Partly: where benchmarks justify it |
| PROOF | Consultation as an event in a persistent, executable patient life | Yes: core innovation |
| RL self-play | Patient as adversary to weak interviewing, gated by solvability | No: start with prompt evolution |
| Vision & EU AI Act | Observable conversational events, not emotion labels | No for the demo |

## A. PALIMPSEST – counterfactual patient simulation engine

- Treats the consultation as a partially observable stochastic system with state x\_t = (M, B\_t, E\_t, R\_t, D\_t): immutable medical facts, beliefs and accessible memories, emotion, relationship, disclosed facts.
- Medical reality is separate from belief: having a controller inhaler vs. thinking it is only for attacks, or rationing it because of cost.
- A patient compiler turns a case spec (42-year-old Sarah Mitchell, breathlessness, cost-driven inhaler rationing) into state rules, disclosure gates and automated tests.
- Disclosure as information-flow noninterference: a policy engine gates what enters the response plan and emits an evidence record per response. Structural isolation is separated from semantic or hallucination risk.
- Counterfactual forking: state and random variables ε\_t are snapshotted every turn, so a student rewinds and tries another move under common random numbers.
- PatientBench: metamorphic tests (paraphrase, prompt injection, polite vs. judgmental framing), baselines B1–B3, metrics for leakage, elicitation, consistency, latency and state restoration.
- Limits: single encounters only; behavioural parameters are hand-authored and uncalibrated.

## B. EPISTEME & CHRONOS – competence microscope and experience compression

- Identifiability problem: three students miss the same cost barrier for different reasons (knowledge gap, discomfort with sensitive topics, premature closure); transcripts alone cannot separate them.
- EPISTEME generates distinguishing cases PAIRED-style (expert strategy succeeds, student fails, case stays solvable), with minimal counterexamples, Bayesian "competence tomography" over latent skills θ, and KL / mutual-information case selection.
- Anti-Goodhart: invariance and sensitivity tests stop students farming canned empathy phrases.
- CHRONOS compresses rare learning moments into micro-drills (about 45 s exercise + 15 s feedback), then returns to full consultations; later versions add inverse world optimisation (z\*) and coupled patient–student dual control.
- Hard limits: non-identifiability (zero KL between indistinguishable observations), human stochasticity, sim-to-real transfer, consolidation limits, no single best communication strategy.

## C. VITA – precompiled hybrid patient and the "Invisible Interview"

- Exploits the asymmetry: student questions are unbounded, patient answers are constrained. About 500 utterances (about 33 minutes of audio) per case, validated offline.
- Runtime: high-confidence intents take a retrieval-and-playback fast path (target about 210–300 ms, under 500 ms overall); novel, compound or self-corrected speech falls back to constrained generation; validated new patterns can be compiled back in.
- Every response is tagged with revealed facts, emotional cues and educational opportunities (VR-CoDES). That powers the Invisible Interview: a dual timeline of what was said vs. opportunities recognised, partly explored or missed, with alternative follow-ups.
- Limits: needs high coverage without sounding canned; must beat strong native speech-to-speech systems such as EasyMED.

## D. PROOF – an executable patient world before, during and after the visit

- The consultation is an episode in a persistent patient's life: Emma, 42, recurring breathlessness, shift work, medication, a symptom diary.
- Before and during: lived events and artefacts (calendar, shift schedule, inhaler, diary, phone) ground memory, approximate recall and evidence lookup.
- After: an independent patient executor without the answer key carries out the advice in a stateful environment (calendar conflicts, choosing the medication, following instructions), checked by unit-test-like assertions.
- Separates practical barriers, informed refusal and communication misunderstanding.
- Limits: post-visit focus can drift from Avelios's interviewing core; simulated actions need validation against real behaviour.

## E. RL self-play and co-evolution

- Rejects zero-sum rewards (R\_P = 1 − R\_D): clinical talk has no chess-like rules, so the patient learns to deceive, contradict or go silent.
- Reframe: the patient is an adversary to weak interviewing, rewarded by the expert–novice performance gap (J\_E − J\_D), gated by validity and solvability (G\_valid), across diverse populations and curricula.
- Start with lightweight prompt or policy evolution (GEPA) before neural RL.

## F. Computer vision, video and the EU AI Act

- Rejects classifying the student's face into emotions: faces do not map reliably to inner states (Barrett et al., 2019), students can fake expressions, and EU AI Act Article 5(1)(f) restricts emotion inference in education (Article 2(8) gives nuance for pre-market research).
- Alternative: observable events (nods, gaze aversion, speech overlap, pauses) via MediaPipe Face Landmarker, processed locally.
- Bidirectional nonverbal cues from the patient (hesitation, looking down, pausing), and audiovisual training data (Learning to Listen, Seamless Interaction, GenECA, PCC dataset).


---
Source: team knowledge base (Claude Docs), exported 2026-11-27.
