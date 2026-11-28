# Moonshot brief: Virtual Interview Patient (self-contained, zero-context handoff)

For a fresh agent with no other context. Dense by design. Evidence tags: **[V]** verified (source
opened / measured), **[M]** from memory (check before relying), **[H]** hypothesis (needs a test).

## Challenge specification (Avelios @ hackaTUM 2026, official slides)

- **Build:** VIP, an on-demand, voice-first AI patient medical students interview (history-taking,
  breaking bad news) without a paid actor ("practice at 11 pm, no one watching").
- **Must have:** believable medical backstory · English in/out · distinct personality with emotion in
  the voice · flowing conversation that reveals facts only when asked, in lay language · working demo
  (live at the table or recorded).
- **Judged on:** naturalness (fast replies, stays in character) · medical consistency (no invented or
  contradictory facts) · personality (same disease, different patients feel different) · a demo that works.
- **Hard parts (slide 9):** latency · selective disclosure · consistency 15 min in · turn-taking
  (interruptions, pauses, thinking aloud) · evaluation beyond one lucky run.
- **Nice to have:** history extraction · student feedback · teacher case creator · avatar.
- **Not needed:** login, polished UI, all specialties, business plan.
- **Resources:** capped OpenAI key (realtime speech + TTS + chat); medical mentors; **no dialogue dataset**.
- Example patient (slides): 58, "just a bit tired lately" hides chest tightness on stairs since
  Tuesday; "nothing special" hides forgotten BP tablets; "now and then" hides 20 cigarettes/day × 30 y.

## 0. Idea, literature and repo matrix

`Idea/Source → Mechanism → Insight / Risk`

**Voice & turn-taking**
- OpenAI Realtime (WebRTC, speech-to-speech) [V] → one model hears audio, speaks audio, ~250–600 ms model time → best timing; prompt-only control, no SSML, `temperature` rejected by GA API [V]
- Cascade STT→LLM→TTS (Pipecat, LiveKit) [M] → validator can sit in the loop → +300–500 ms, loses native barge-in
- Full duplex (Moshi, Kyutai) [M] → listens while speaking, backchannels → GPU, weak instruction-following
- Smart Turn v3 (pipecat-ai, BSD-2) [V] → 8 MB audio end-of-turn model, knows "um…" ≠ done → run after VAD silence; browser ONNX untested
- Silero VAD (MIT) [M] → speech-only gate → keyboard/voices still pass energy gates
- Server VAD silence windows [V] → 500 ms silence = answers every thinking pause; semantic VAD "auto" waits seconds
- Transcript-gated replies [V, built] → reply only if transcript has real words; hold on open endings ("Do you have a…") → adds ~300 ms transcript wait
- Transcriber hint echo [V] → on silence, STT returns its own prompt text → filter by word overlap
- RNNoise (Valin 2018, arXiv:1709.08243) [M] + noise gate in AudioWorklet [V measured: −31…−38 dB on room noise, −2 dB white hiss] → room noise never reaches the model
- Iwamoto et al. 2022 "How bad are artifacts" [M] → stacked denoisers hurt ASR → one denoiser
- PriMock57 (57 mock GP consults, CC BY 4.0) [V, measured] → patient reply gap after a question: median **517 ms** (IQR 235–904); sensitive topics not slower
- Clark & Fox Tree 2002 [M] → "uh" = short delay, "um" = long → match filler to planned gap
- Disfluency ~6/100 words [V: PriMock57 6.34] → fixed "uh…" opener every turn = detectable pattern
- Stivers et al. 2009 PNAS [M] → ~200 ms modal gap cross-language; dispreferred answers later (Kendrick & Torreira 2015)
- Backchannel prediction (VAP models) [M] → "mm-hm" during long doctor turns → realism jump, needs full duplex or client audio clips
- Sesame CSM-1B / CosyVoice 2 [M] → raw distress, zero-shot cloned frail/raspy voices → 16 GB GPU; only worth it for cases whose cue *is* the voice (asthma, stroke)

**Patient engine / disclosure**
- Patients With Personality (ML4H 2026, MIT, arXiv:2606.17441) [V code read] → per-turn classifier → only requested facts enter prompt; HEXACO-gated variants (original/downplayed/denied) → closest prior art; cite and beat
- MedConceal, PatientSim, AgentClinic, CraftMD, DischargeSim [M] → baselines; overshare in one turn
- openai-realtime-agents (MIT) [V] → output guardrail classifies transcript, injects correction; supervisor pattern (voice agent calls a stronger model tool) → validator in voice loop
- Resume-pipeline pattern [V, internal] → ledger = source of truth; have/bridge/gap gate; deterministic verifier ("no invented numbers") → "may downplay, never invent"
- Storylets / quality-based narrative (Failbetter, Emily Short) [M] → content unlocks when qualities ≥ threshold → tier unlock = storylet
- Valve dynamic dialog (Ruskin GDC 2012) [M] → best-matching rule over world facts → gate as rule matching
- Façade (Mateas & Stern 2005) [M] → free text → discourse acts → drama manager → closest free-speech precedent
- Bounded concept matching (lookbehind, inflections) [V] → "eat" ≠ "weather"; generic words weighted low
- Write-once said ledger [H→V tested] → once said true, never minimised again

**Personality & affect**
- HEXACO / Big Five dials [M] → bluff ≈ low Honesty-Humility, anxiety ≈ Emotionality
- GEPA reflective prompt evolution (arXiv:2507.19457) [M] → tune persona prompts to metrics; beats RL for this
- Persona drift metrics (arXiv:2511.00222) [M] → prompt-to-line, line-to-line consistency
- Scherer vocal affect [M] → anxiety → higher F0, faster rate → steer via per-turn delivery note
- Inner life in first person, every feeling tied to a fact [V built] → feels, never invents; hidden facts only as vague feelings or they leak

**Evaluation**
- Lost in Simulation (arXiv:2601.17087) [M] → up to 9-pt swings across simulator LLMs → ≥ 2 backbones
- SYCON "Turn of Flip" (arXiv:2505.23840) [M] → turns until the model caves to a false premise → sycophancy metric
- Multi-rater VSP eval (arXiv:2610.29312) [M] → validate LLM judge on ~50 human-labelled turns
- Full-Duplex-Bench [M] → turn-taking metrics
- promptfoo, deepeval (MIT/Apache) [M] → adversarial test suites, CIs
- Naturalness vs real corpus [V built] → words/turn (real median 6), fillers/100w (6.34), filler-openers (30.5%), ≤3-word turns (37.8%), gap (517 ms) → score 0–100

**Lateral / cross-discipline**
- Bayesian persuasion / signaling games [M] → disclosure = strategic signal conditioned on beliefs about the doctor
- POMDP + theory of mind [H] → patient keeps a belief over the doctor's intent/competence
- Information budget [H] → cap mutual information released per turn as f(trust) → leak rate bounded by design
- Control theory [H] → trust as a first-order system τ·ṫ = −t + Σ w_i·u_i (u = empathy, jargon, interruption)
- Item response theory / computerized adaptive testing [M] → choose next patient/persona to maximise information about the *student's* skill
- Counterfactual replay [H] → rewind turn k, re-ask, diff outcomes → causal feedback
- Physiology engine (Pulse, BioGears) [M] → consistent vitals across time → overkill for history-taking
- Game NPC mechanics [M]: Telltale "will remember that" (memory), L.A. Noire (accuse a lie only with evidence), Detroit live success %, Cyberpunk silence timer (NPC acts if you don't), 007 First Light bluff/timing (user-reported)
- Continuity of care [M] → returning patient's trust carries over; teacher sets prior visit = difficulty
- Medical comms frameworks: SOCRATES, Calgary-Cambridge, VR-CoDES (emotional cues) [M] → feedback rubric

## Phase 1: deconstruction and moonshot

**Hidden assumptions rivals make**
1. Patient = one big prompt holding every fact → leaks are a prompt-tuning problem. (Wrong: a model cannot leak what it does not hold.)
2. Naturalness = good voice + low latency. (Wrong: real patients are *slower* than 250 ms, terse, disfluent, inconsistent in rhythm.)
3. Turn end = silence. (Wrong: syntax/prosody decide; silence windows answer thinking pauses.)
4. Evaluation = "it felt real in the demo". (Wrong: judges probe; one false premise or jargon exposes it.)
5. The patient is stateless across visits. (Real patients remember how they were treated.)
6. Personality = adjectives in a prompt. (Measurable dials driving measurable behaviour beat adjectives.)

**Moonshot: the Canon-Locked Generative Patient (CLGP)**
- State: `s = (L, U, S, b, a)`: ledger L (facts with tier, true/minimised phrasings, concepts) · unlocked U · said ledger S (write-once) · belief b over the doctor (trust, perceived competence/empathy) · affect a (fear, shame, irritation as coupled ODEs with τ per persona).
- Turn: doctor utterance → acts (open Q, empathy, jargon, judgement, false premise, interruption) → update b, a → gate g(f) ∈ {true, minimised, withhold} via `trust ≥ θ_f`, bluff draw, follow-up rule → LLM receives **only** gated facts + delivery plan (opener, gap, prosody, length from affect) → deterministic validator (numbers ⊆ allowed, medical terms ⊆ case, no unknown jargon) → S ← S ∪ said.
- Guarantees: (proven) facts absent from context cannot be verbalised except by guessing; (proven) write-once S + validator ⇒ no number contradicts an earlier spoken number; (hypothesis) leak rate ≈ guess rate of the base model.
- **Ceiling:** human-indistinguishable in blinded clinician study; zero leaks by construction; personality recoverable by blind judges; returning-patient memory.
- **Bottlenecks:** (1) end-of-turn detection has an information floor: you cannot know a pause is final until it continues (~200–400 ms of evidence) → perceived latency ≥ ~0.6–1.1 s with a transcript gate; (2) prompt-only prosody control; (3) validator completeness: semantic contradictions without numbers need an NLI check; (4) LLM sampling variance across backbones.

## Phase 2: rival perfected CLGP → what makes it obsolete

**The patient as a measuring instrument, not a simulator.** Realism is table stakes; the value is
*information about the student*.
- Psychometric core: each interview is an IRT measurement. Latent skills θ_student (eliciting hidden
  facts, empathy, jargon avoidance, safety-netting). Each patient configuration (persona vector, prior
  visit, case) has item parameters (difficulty, discrimination).
- Adaptive testing: choose the next patient/persona (or within-visit difficulty, e.g. trust_start) to
  maximise Fisher information about θ_student → fewer sessions, calibrated scores.
- Causal feedback via counterfactual replay: fork the conversation at turn k, re-run with a better
  question, show the facts that would have unlocked ("this sentence cost you the family history").
- Population calibration: fit persona dials so the simulated patient's behaviour distributions match
  real patient corpora (gap, length, disfluency, disclosure pacing) → "statistically real".
- Why CLGP is obsolete: it optimises the patient; this optimises the learning signal, which is what
  medical schools pay for.

## Phase 3: Occam inversion

**Disclosure is a lookup, not intelligence.** The whole engine reduces to:
`reveal(f) = topic_matched(f) ∧ trust ≥ θ_tier(f)`, `trust = σ(w · counts(acts))`, phrasing ∈ {true, minimised}.
A 20-line deterministic function over a JSON ledger + an LLM used only to *paraphrase allowed text in
character*. Consequences: leak-proof by construction (facts physically absent), fully explainable
("you unlocked smoking because trust 0.52 ≥ 0.48 after two empathic turns"), testable offline in ms,
backbone-agnostic. And for realism, the simplest strong move is **matching a real-patient corpus's
statistics** (517 ms gaps, 6 words/turn, 6 fillers/100 words, 38% one-to-three-word turns) instead of
"sounding good". [V: both mechanisms built and measured; best live session scored 59/100 before
length tuning.]

## Phase 4: zero-secret moat (everything above is public)

**Verifiable realism, live.** Every team can now build a leak-proof engine; few will *prove it on
stage in the judge's own conversation*:
1. Live ledger: every patient sentence tagged with the fact ids it used and the gate decision; leaks
   flagged red within ~1 s (post-hoc tagger), validator violations counted.
2. Live naturalness score vs real patients, updated per turn (corpus-anchored, not vibes).
3. Judge-proofing for the first 30 s: judges try "are you an AI?", false premises ("you said
   Monday?"), jargon ("exertional dyspnoea?"), rudeness. Pre-test these as an adversarial suite with
   pass rates and Turn-of-Flip; show the numbers.
4. Same patient, two visits: after a rude visit he greets curtly and guards; after a kind one he
   opens up ("will remember that"); trust graded on *gain* so difficulty is fair.
5. Numbers with confidence intervals on ≥ 2 backbones vs a naive single-prompt baseline.
Rivals show "it talks"; this shows *why you can trust it*, measured, in the judge's own session.

## Phase 5: synthesis and demo blueprint

**Pick:** Phase 3 engine (deterministic gate + paraphrasing voice) + Phase 4 live verification +
Phase 2 lite (counterfactual rewind of one turn, gain-based trust grading). Drop: GPU voice models,
physiology engines, full IRT (mention as roadmap).

**Why it wins:** hits every judging line with evidence (consistency: by construction + validator;
naturalness: corpus-anchored score; personality: same ledger, two dial vectors, measurably different;
demo: live, judge-driven). **Why rivals miss it:** they tune prompts and voices and judge by feel.

**Demo (3 min):** judge interviews unscripted (live ledger + naturalness + trust meter) → judge tries
false premise / jargon / "are you an AI" (patient corrects, asks what the word means, stays in
character) → switch persona: same questions, different person (show dials) → returning visit after a
rude doctor (curt greeting, guarded) → rewind one turn with a better question, watch a hidden fact
unlock → metrics slide: leak rate, contradiction rate, unlock rate, naturalness, latency P50/P95,
vs naive baseline, 2 backbones, 95% CIs. Backup: recorded run + text mode.

**Metrics (each with numerator/denominator, 95% CI):** leak rate (hidden facts said without trigger
/ episodes) · contradiction rate (turns contradicting ledger / turns) · unlock rate per doctor style ·
false-premise resistance (corrected / injected; Turn of Flip) · jargon catch (queried / used) ·
persona identification (blind classifier accuracy) · naturalness 0–100 vs PriMock57 · perceived
latency P50/P95 (end of speech → first audio).

**Baselines:** (a) single prompt with all facts; (b) PatientsWithPersonality-style per-turn retrieval
without validator; (c) ours. Doctor bots: thorough/empathetic, rushed/jargon, adversarial; × 2
personas × 30 runs × 2 backbones (cheap text model for rollouts).

### Handoff spec for a zero-context build agent

**Schemas**
```json
// case.json (single source of truth)
{"id":"chest_pain","identity":{"name":"Thomas Berger","age":58,"job":"bus driver"},
 "opening_line":"Honestly, it's probably nothing. My wife made me come.",
 "unknown_policy":"plausible unremarkable negative or 'not sure'; never invent",
 "vocabulary":{"understands":["blood pressure"],"does_not_understand":["angina","dyspnoea"]},
 "facts":[{"id":"smoking","tier":2,"topic":"social","value":"20 cigarettes a day for 30 years.",
           "minimised":"Now and then.","concepts":["smok","cigar","~how much"]}]}
// persona vector
{"id":"downplayer","voice":"ash","trust_start":0.35,"theta_by_tier":{"1":0,"2":0.48,"3":0.7},
 "bluff":0.75,"openness":0.25,"vocabulary":0.2,"anxiety":0.25,"humour":0.8,"verbosity":0.2}
// engine state (client echoes it; server stateless)
{"trust":0.41,"unlocked":{"smoking":"minimised"},"said":{"smoking":"minimised"},"asked":{"smoking":1},"turn":5}
```

**Turn API:** `POST /turn {case, persona, state, question, interrupted}` →
`{allowed:[{id,variant,text}], withheld:[ids], proximity: on-case|gap|jargon|off-case, trust_delta,
note, delivery:{opener, gap_ms, prosody, length}, state}`. Voice: inject `note` + delivery as a
temporary system message before `response.create`, delete after `response.done`.

**Build order (each step testable offline):**
1. Ledger + `lint_case` (ids unique, tiers, minimised numbers ⊆ true numbers).
2. Tagger: bounded stem match, weak concepts 0.4, max 2 facts/turn, second needs a strong match.
3. Trust: +empathy, +open question, −jargon, −judgement, −interruption, −rapid-fire; clamp 0..1.
4. Gate: tier1 true; tier2 minimised if trust < θ or bluff draw, true on follow-up; tier3 only ≥ θ; said "true" sticks.
5. Validator: numbers ⊆ allowed ∪ said ∪ identity; medical terms ⊆ case text; no unknown jargon; fail → regenerate once → fallback phrasing.
6. Voice: realtime session prompt **without** tier-2/3 facts; per-turn note; transcript-gated replies (noise/filler dropped, open endings held ≤ 1.8 s); mic RNNoise + gate.
7. Delivery: per-reply opener/gap/prosody/length sampled from persona dials; gap from real distribution; never the same opener twice.
8. Memory: save trust_end, behaviour counts, said facts per (patient, doctor); next visit starts there; teacher presets good/bad.
9. Live verification UI: ledger tags, leak flags, trust meter (gain), naturalness score.
10. Harness: doctor bots × personas × runs × backbones → metrics + CIs vs baselines.

**Falsifiable tests:** leak rate (ours) < 2% vs naive > 20% [H]; naturalness ≥ 75 after tuning [H];
blind persona ID ≥ 85% [H]; perceived latency P50 ≤ 1.1 s hands-free [H: measured 1.8 s at 550 ms
silence; cut to 350 ms]; Turn of Flip > 5 on false-premise suite [H].

**Known pitfalls [V]:** STT echoes its hint on silence · semantic VAD "auto" is slow · 500 ms silence
answers thinking pauses · fixed filler openers become a pattern · inner-life text containing hidden
specifics leaks them · Docker Desktop HTTP adds 12–144 ms jitter (prefetch plans) · bind-mount file
`stat()` costs tens of ms (cache) · `session.temperature` rejected.
