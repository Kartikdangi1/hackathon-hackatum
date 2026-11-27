# Concept library 1: first-principles ideas

These came from a five-phase moonshot exercise (invent, escalate, simplify, survive a leak, synthesise). Labels: **\[G\]** guaranteed by construction, **\[H\]** hypothesis to test.

**Phase 1 – Patient as a simulated person, not a text generator.**

- Ground truth: a small causal disease model generates every fact (onset, exertion link, radiation).
- Mind: illness beliefs ("it's the steering wheel"), goals (back to work), hidden fear, trust in the doctor.
- Disclosure as a decision: reveal fact *f* when expected relief outweighs cost (embarrassment, fear). Personality = the parameters of that trade-off, so the same disease gives the same facts and a different trajectory. **\[H\]** feels more human than fixed rules.
- Speech: the LLM only phrases propositions the policy chose. **\[G\]** no fact outside the model, if a validator checks it.

**Phase 2 – The patient measures the student.**

- Adaptive testing: hidden facts as item-response-theory items; the patient picks cues that reveal the most about this student's weak spots, like a flight simulator injecting failures.
- Counterfactual replay: explicit, seeded state means the debrief can branch: "Here is what he'd have said at minute 3 if you had asked about family history."

**Phase 3 – The radically simpler version.** Contradictions come from inventing answers to uncovered questions, so remove that space.

1. Close the case offline: expand it to about 300 atomic facts, including negatives (no allergies, mother alive at 82, no pets); a mentor reviews it.
2. Write-once memory: anything new the patient says is extracted and appended as canon. **\[H\]** only as good as the extractor.
3. One threshold rule: reveal if asked and rapport ≥ θ\_f; a persona = a θ vector + a voice style.
4. Hide latency: an instant persona-matched filler ("hm… well…") while the answer is computed. **\[H\]** improves perceived naturalness.

**Phase 4 – Advantage that survives a leak: own the measurement.** A red-team benchmark of simulated students:

- False premises (a real patient corrects you; an agreeable model gives in).
- Jargon probes ("sorry, what's that?" from a patient vocabulary model).
- Leading questions, mid-sentence topic switches, fishing for leaks.
- Persona distinguishability: a blind classifier guesses the persona from transcripts with facts held fixed; directly measures "two patients feel different".
- Everything with confidence intervals against a naive single-prompt baseline.

**Phase 5 synthesis (original).** A canon-locked patient that cannot contradict itself by construction, resists agreeableness, is proven by an adversarial benchmark, and offers a counterfactual debrief.


---
Source: team knowledge base (Claude Docs), exported 2026-11-27.
