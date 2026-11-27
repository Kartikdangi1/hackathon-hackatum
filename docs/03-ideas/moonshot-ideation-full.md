# Moonshot ideation (five-phase exercise, full text)

Prompt: invent a category-defining approach, escalate past it, find the radically simpler version, find an advantage that survives a leak, then synthesise. Condensed version: `first-principles-concepts.md`.

Here's a short run through all five phases.

## Phase 1: What standard teams assume, and a moonshot

**Assumptions most teams will make without noticing:**
1. The patient is a prompt, and consistency is a matter of prompt engineering.
2. Disclosure means matching keywords to facts.
3. Personality is a few adjectives in the prompt.
4. The patient only reacts and waits to be asked.
5. Evaluation means a few transcripts plus "it feels good."
6. **The language model's helpful, agreeable training doesn't matter.** In fact it is *anti-patient*. Real patients withhold, misunderstand, disagree and don't know jargon. A model tuned to please does the opposite: it agrees with false premises, understands "dyspnoea on exertion" perfectly and volunteers everything.

**Moonshot: the patient is a simulated person, not a text generator.** It has three layers:
- **Ground truth:** a small causal model of the disease. The disease leads to symptoms with an onset, a link to exertion and associated features. Every fact is generated from this model, never improvised.
- **Mind:** illness beliefs ("it's the steering wheel"), goals (get back to work), a hidden fear (his father died of a heart attack at 58), and a trust model of the doctor.
- **Disclosure as a decision:** the patient reveals fact *f* when the expected relief outweighs the cost (embarrassment, fear of bad news), given how the doctor comes across. Personality is just the **parameters of that trade-off**. The same disease with different parameters gives provably the same facts but a different trajectory.
- **Speech:** the language model only *phrases* propositions the policy has chosen.

*Guaranteed by construction:* the model cannot state a fact that isn't in the model, as long as a validator checks it.
*Hypothesis:* a disclosure policy based on utility feels more human than fixed rules.
*Theoretical ceiling:* students can't tell it from a trained actor.
*Remaining bottleneck:* phrasing that stays natural under tight constraints, and how much of the clinical space the model covers.

## Phase 2: A competitor has perfected Phase 1, so what comes next

**The patient measures the student, not the other way round.**
- **Adaptive testing:** treat each hidden fact as a test item, as in item response theory. The patient picks which cues to drop to learn the most about *this* student's weak spots, like a flight simulator injecting failures. That's an adaptive OSCE.
- **Counterfactual replay:** the patient's state is explicit and its outputs are a deterministic function of (seed, persona, history). So the debrief can say: "You never asked about family history. Here's what he would have said at minute 3 if you had." Then **branch the conversation live** from that point. A patient built from a prompt alone can't do this reliably.

## Phase 3: The radically simpler version

Contradictions don't come from bad prompts. They come from **inventing answers to questions the case doesn't cover.** So remove the space where invention happens:
1. **Close the case offline.** A strong model expands the case into about 300 atomic facts covering every plausible question, *including negatives*: no allergies, mother alive at 82, no pets, sleeps fine. A mentor checks it. At runtime the patient looks facts up and never invents.
2. **Use write-once memory.** Anything the patient says that isn't already in the ledger is extracted and **appended as canon**, so it can't be contradicted later.
3. **Use one threshold rule:** reveal a fact only if it was asked about *and* rapport ≥ θ_f. The persona is just a vector of θ values plus a voice style.
4. **Hide latency instead of removing it.** Play an instant persona-matched filler ("hm… well…") while the answer is computed. Humans hold the turn this way too. Perceived latency is not the same as measured latency.

Those four ideas get most of what Phase 1 promises.

## Phase 4: An advantage that survives if everything leaks

**Own the measurement and target the agreeableness gap.** Even if everyone builds a good patient, almost nobody will **prove it adversarially**. Build a red-team benchmark of simulated students:
- **False premises:** "You said it started Monday, right?" A real patient corrects you; agreeable language models give in.
- **Jargon tests:** the patient has a vocabulary model and should say "sorry, what's that?" to terms it wouldn't know.
- **Leading questions and topic switches mid-sentence**, as slide 9 describes.
- **Fishing for leaks:** count facts disclosed without being asked.
- **Persona distinguishability:** a blind classifier guesses the persona from transcripts, with the facts held fixed. This measures the judging line "two patients with the same disease feel different" directly. You can show it as plots where the two personas form separate clusters even though the facts are identical.

Report everything with confidence intervals against a **naive single-prompt baseline**. The judges explicitly said "beyond one lucky demo run," so this answers their stated worry with numbers.

## Phase 5: Synthesis and hackathon plan

**Pitch:** "A canon-locked patient that can't contradict itself by construction, holds out against agreeableness, and is proven by an adversarial benchmark, with a debrief that replays what *would* have happened."

**Minimum demo that proves the idea:**
- **Case:** a 58-year-old bus driver from the depot. Chest tightness on the stairs, 20 cigarettes a day for 30 years, forgets his blood-pressure tablets, and a hidden fear because his father died of a heart attack. This matches the slides' own example.
- **Personas:** a dry-humoured downplayer and an anxious catastrophiser, built on the same fact ledger.
- **Engine:**
  1. A closed fact ledger generated offline.
  2. **One** structured model call per turn, returning `{speech, fact_ids, new_claims, rapport_delta, jargon_flags}`.
  3. A deterministic validator: the `fact_ids` must be a subset of the unlocked facts, and `new_claims` are checked against the ledger and then appended.
- **Voice:** streaming text-to-speech with emotion set by persona and current state, plus instant fillers. Keep a text fallback.
- **Evaluation:** 3 student bots (thorough, rushed and jargon-heavy, adversarial) × 2 personas × about 30 runs, on a cheap text model because the keys are capped. Compare against the naive baseline on these metrics:
  - contradiction rate
  - leak rate
  - unlock rate
  - false-premise resistance
  - jargon catch rate
  - persona identification accuracy
  - latency at P50 and P95
- **Debrief:** missed facts, plus one live counterfactual branch.

**3-minute demo:** a judge talks to the patient and tries to trick it, then switches persona with the same history. Show the dashboard with confidence intervals, then replay one counterfactual.

**Why competitors will miss it:** they'll put their effort into voice and avatars, treat consistency as a prompting problem, and judge by feel. Agreeableness is the failure nobody tests for, and the judges will run into it within 30 seconds.

**How much is proven:**
- **Holds by construction:** the fact-ID validator and the ledger lookups.
- **Depends on how well the new-claim extractor works:** write-once consistency.
- **Unproven hypotheses:** that the fillers improve perceived naturalness, and that the utility-based disclosure policy beats plain thresholds. Test them if time allows.
