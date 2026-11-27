# Why standard AI patients fail

The default build, "LLM with a medical prompt + voice API + avatar + feedback dashboard", is easy for every rival to assemble and already exists in published research, so it cannot win on its own.

**Hidden assumptions most teams make.**

1. The patient is a prompt, and consistency is prompt engineering.
2. Disclosure is keyword-to-fact matching.
3. Personality is a few adjectives in the prompt.
4. The patient is purely reactive.
5. The consultation is an isolated chat, not an event in a patient's life.
6. Evaluation is a few transcripts and a feeling.
7. The model's helpful, agreeable training is harmless. It is anti-patient: it agrees with false premises ("you said Monday, right?"), understands jargon perfectly and volunteers everything.

**Measured failure.** A 2026 robustness study reported about 0.60 forbidden-information disclosures per episode in prompt-based virtual patients (per the research log; source not yet opened).

**Prior art to beat or cite** (from the research log; titles not yet verified):

| Work | Venue | What it shows |
| --- | --- | --- |
| PatientSim | NeurIPS 2025 | Persona-driven patient simulation |
| MedConceal | COLM 2026 | Selective disclosure and concealment |
| Patients With Personality | ML4H 2026 | Personality in simulated patients |
| EasyMED | ACL 2026 | Strong native speech-to-speech patient baseline |
| DischargeSim | EMNLP 2025 | Discharge comprehension testing |
| AMIE, DoctorAgent-RL, ResidencyRL | various | RL for AI doctors, not patients for human learners |
| PAIRED | — | Adversarial environment generation with solvability |
| GEPA | ICLR 2026 | Prompt/policy evolution as a cheap alternative to RL |
| npj Digital Medicine / JMIR 2026 studies | journals | Structured evaluation of virtual patients |
| JAMA Network Open (patient nondisclosure) | journal | Why real patients withhold, e.g. cost-driven medication rationing |

**Guardrails the log enforces everywhere:** separate clinical state from LLM generation; prevent unauthorised secret leakage; do not rely on unvalidated empathy scores; benchmark against strong baselines with explicit numerators, denominators, confidence bounds and ablations.


---
Source: team knowledge base (Claude Docs), exported 2026-11-27.
