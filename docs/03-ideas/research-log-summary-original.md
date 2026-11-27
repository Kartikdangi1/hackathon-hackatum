# ChatGPT research log: summary as pasted (2026-11-27)

The original share link (chatgpt.com/share/6b09fe0e-…) could not be fetched (HTTP 503), so this summary is the only copy. Structured version: `research-log-architectures.md`. Paper names and figures here are unverified unless `05-research/` confirms them.

### 1. The Challenge, Judging Criteria & Why Standard AI Patients Fail

The Avelios challenge asks teams to build an on-demand, voice-first AI simulated patient so medical students can practice clinical interviewing, diagnostic questioning, communication, and empathy without relying solely on scarce, expensive, hard-to-schedule trained human actors. Official challenge dimensions span voice interaction (low latency, medical terminology), medical consistency, selective disclosure, patient personality/emotions (hesitation, uncertainty, recollection inconsistencies), post-session student feedback, avatars/facial expressions, speech robustness (accents, noise, interruptions, self-corrections), and quantitative evaluation. Judges emphasize technical depth in focused dimensions over superficial feature sprawl, natural flow, medical/behavioral consistency, selective disclosure, live demonstrability, and statistical reliability across many runs rather than a single lucky demo.

The document argues against building a conventional "LLM with a medical prompt + voice API + avatar + feedback dashboard" because competitors with frontier models and coding agents can easily assemble that, and published research—such as *PatientSim* (NeurIPS 2025), *MedConceal* (COLM 2026), *Patients With Personality* (ML4H 2026), *EasyMED* (ACL 2026), *DischargeSim* (EMNLP 2025), and 2026 *npj Digital Medicine* / *JMIR* studies—already demonstrates personas, selective disclosure, structured evaluation, and discharge comprehension testing. Across all rounds, the log enforces core engineering guardrails: separate clinical state from LLM generation, prevent unauthorized secret leakage, avoid over-relying on unvalidated empathy scores, and benchmark against strong baselines with explicit numerators, denominators, confidence bounds, and ablations.

---

### 2. Every Major Concept, Invention & Stress-Test in Detail

#### A. PALIMPSEST — Counterfactual Patient Simulation Engine

* **Core Concept:** Models the consultation like a robotics simulation / partially observable stochastic dynamical system where the patient's state $x_t = (M, B_t, E_t, R_t, D_t)$—immutable medical facts ($M$), patient beliefs/accessible memories ($B_t$), emotional state ($E_t$), interpersonal relationship state ($R_t$), and disclosed facts ($D_t$)—is decoupled from the LLM renderer. Medical reality is separated from patient beliefs (e.g., having a controller inhaler vs. believing it is only for acute symptoms or rationing it due to cost, grounded in *JAMA Network Open* findings on patient nondisclosure).


* **Patient Compiler & Information Isolation:** Compiles structured case specs (such as 42-year-old Sarah Mitchell with breathlessness and cost-driven inhaler rationing) into state rules, disclosure gates, and automated tests. Because a 2026 robustness study found ~0.60 forbidden-information disclosures per episode in prompt-based virtual patients, PALIMPSEST treats disclosure as information-flow noninterference: a separate policy engine gates what enters the response plan, outputs proof-carrying evidence records per response, and distinguishes structural pathway isolation from semantic/hallucination risks.


* **Counterfactual Forking & PatientBench:** Snapshots state and coupled random variables ($\epsilon_t$) at every turn so a student can rewind to a pivotal moment and test an alternative communication move under shared randomness (common random numbers). Pairs this with *PatientBench*—metamorphic testing (paraphrases, prompt injection, polite vs. judgmental framing), ablation baselines (B1–B3), and explicit metrics for leakage, elicitation, consistency, latency, and state restoration.


* **Limitations:** Still focuses on single encounters rather than diagnosing *why* a student failed or optimizing how they learn, and relies on hand-authored behavioural parameters that lack empirical calibration.



#### B. EPISTEME & CHRONOS — Competence Microscope, Inverse Design & Experience Compression

* **Core Concept:** Addresses an *identifiability problem*: three students can all miss a medication-cost barrier for completely different reasons—a knowledge gap (Student A), a communication gap around sensitive topics (Student B), or premature diagnostic closure (Student C)—which transcripts alone cannot reliably separate. *EPISTEME* turns patients into hypothesis-distinguishing experiments using PAIRED-style adversarial environment generation (finding cases where reference strategy $\pi_e$ succeeds but student strategy $\pi_s$ fails while preserving solvability), minimal counterexamples, Bayesian "clinical competence tomography" over latent skills $\theta$, and KL-divergence / mutual-information case selection.


* **Anti-Goodhart & Coupled Dual Control:** *Invention III* counters Goodhart's law (students spamming canned empathy phrases like "I understand how difficult that must be") via behavioural invariance/sensitivity testing and competence stress tests. *CHRONOS* acts like adaptive mesh refinement on training time—compressing sparse learning opportunities into targeted micro-drills (e.g., 45s exercise + 15s feedback) before returning to full consultations. Later sections push further into inverse parameter optimization over candidate worlds ($z^*$) and coupled patient-student dual control ($\theta_{t+1} = F_{\text{learn}}(\theta_t, c_t, f_t, \epsilon_t)$) aimed at *Clinical Learning Efficiency*.


* **Fundamental Barriers & Limitations:** Identifies five hard limits: non-identifiability when indistinguishable observations yield zero KL divergence, irreducible human stochasticity, simulator-to-real-world transfer gaps (same-case vs. near/far transfer, delayed retention, clinical practice), human cognitive/consolidation limits, and lack of a single universal communication strategy. Heavy reliance on unvalidated learner/psychological models makes full EPISTEME/CHRONOS risky to validate within a hackathon.



#### C. VITA — Precompiled Hybrid Patient & "Invisible Interview"

* **Core Concept:** Exploits the asymmetry between unbounded student questions and constrained patient responses by compiling and validating candidate responses and audio offline (e.g., ~500 prepared utterances / ~33 minutes of audio per case). Runtime turns route high-confidence intents through a fast retrieval/playback path (targeting ~210–300 ms fast-path / <500 ms overall) and fall back to a constrained generative path for novel, compound, or self-corrected speech, with optional offline "self-compilation" of validated novel patterns.


* **Educational & Evaluation Payoff:** Every precompiled response carries explicit tags for revealed facts, emotional cues, conditions, and educational opportunities (drawing on VR-CoDES), powering the *Invisible Interview*—a dual timeline of what was said alongside recognized, partially explored, or missed opportunities and alternative follow-ups, without relying on arbitrary numerical empathy scores or contrasting paired cases.


* **Limitations:** Depends on achieving high response-library coverage without sounding repetitive or rigid, and must prove advantages over strong native speech-to-speech systems like *EasyMED*.



#### D. PROOF — Executable Patient World Before, During & After the Consultation

* **Core Concept:** Treats a consultation as an episode in a persistent simulated patient's life (modeled on Emma, a 42-year-old with recurring breathlessness, work shifts, medication, and a symptom diary) rather than an isolated chat. Before and during the interview, lived events and artifacts (calendar, shift schedule, inhaler/meds, diary, phone) ground memory, approximate recall, and evidence lookup.


* **Bidirectional Grounding & Independent Action Execution:** After the consultation, the patient's understanding is tested by executing actions in a stateful environment (checking calendar conflicts, medication selection, instructions) via a separate *independent patient executor* that lacks the hidden answer key, verified against unit-test-like assertions and ambiguity checks—explicitly separating *practical barriers*, *informed autonomy/refusal*, and *communication misunderstanding*.


* **Limitations:** Over-focusing on post-discharge events risks drifting from Avelios's core interviewing focus unless history-taking and evidence grounding remain central, and simulated actions still require validation against real human behavior.



#### E. RL Self-Play & Co-Evolution Stress-Test

* **Critique of Naive Zero-Sum RL:** Brutally rejects rewarding the patient simply for tricking the doctor ($R_P = 1 - R_D$) because clinical dialogue lacks chess-like rules and zero-sum rewards invite reward hacking—training deceptive, contradictory, or uncooperatively silent bots rather than realistic patients. Also notes prior art like *AMIE*, *DoctorAgent-RL*, *ResidencyRL*, *PatientSim*, and *PAIRED* focuses mostly on AI doctors rather than training patients for human learners.


* **Reframed Co-Evolution:** Reframes the patient as an adversary to *inadequate interviewing strategies* using regret/performance-gap rewards between expert and novice doctors ($J_E - J_D$) gated by validity/solvability ($G_{\text{valid}}$), across diverse populations/archives and curriculum difficulties. Suggests starting with lightweight policy/prompt evolution (citing *GEPA*, ICLR 2026) before heavy neural RL.



#### F. Computer Vision, Video Calls & EU AI Act Stress-Test

* **Brutal Critique of Live Emotion Classification:** Rejects continuously classifying a student's face into emotions (happy, angry, confused, empathetic) to alter patient cooperation: facial movements do not reliably map to internal states (citing Barrett et al., 2019), students could be trained to fake facial expressions for a classifier, and **EU AI Act Article 5(1)(f)** restricts emotion inference in education (though Article 2(8) offers nuance for pre-market research/testing, making local event extraction and privacy still important).


* **Evolved Multimodal & Offline Vision Roles:** Shifts from emotion labels to *observable conversational events* (head nods, gaze/looking away, speech overlap, pauses) via tools like MediaPipe Face Landmarker, emphasizes *bidirectional* nonverbal cues from the patient (hesitation, looking down, pausing), and explores using audiovisual recordings/imitation learning (e.g., *Learning to Listen*, *Seamless Interaction*, *GenECA*, *PCC* dataset) and video-call perception as contextual/training signals combined with self-play.



---

### 3. The Final Thing: Final Verdict & Recommended Build

The document's final verdict is to **build PROOF as the core innovation**, **use PALIMPSEST for state snapshots and counterfactual replay**, and **borrow VITA's precompilation/traceability optimizations where benchmarks justify them**, while stripping out unvalidated cognitive twins, heavy RL, arbitrary trust/empathy scores, and 3D/photorealistic bloat. Its central thesis is: stop treating the patient as a standalone conversation—treat the consultation as an event in a persistent, executable patient life before, during, and after the visit, so students see what their communication actually enables or breaks and can rewind pivotal moments to try again.

In the recommended live demonstration, a judge conducts an unscripted voice interview with a patient (such as Emma), sees how the patient's memories, artifacts, and post-consultation world actions/conflicts play out, rewinds a key turn to test an alternative approach, probes adversarial secret leakage, and inspects benchmark/ablation evidence against simpler baselines. (The author explicitly notes throughout that these architectures, scores, and targets are research hypotheses and design objectives rather than empirically benchmarked results or guarantees of novelty or first place.)
