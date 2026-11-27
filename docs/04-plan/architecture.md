# Final synthesis and recommended architecture

Build a canon-locked patient whose consultation is an event in a persistent life (PROOF), with per-turn snapshots for counterfactual replay (PALIMPSEST), proven by an adversarial benchmark. Borrow VITA's precompilation only where latency benchmarks justify it.

**Central thesis:** stop treating the patient as a standalone conversation. The student should see what their communication actually enables or breaks after the visit, and be able to rewind a pivotal moment to try again.

```mermaid
flowchart LR
  subgraph Before[Before the visit: compile the case]
    A[Case spec] --> B[Patient compiler<br/>expands to ~300 facts] --> C[Closed fact ledger<br/>negatives, personas, artefacts]
  end
  subgraph Turn[Each turn: one validated reply]
    S[Student speech] --> E[One LLM call<br/>reply + fact IDs] --> V{{Validator<br/>unlocked IDs only}} --> T[Emotional voice<br/>filler, then reply]
    V --> ST[State snapshot every turn] --> E
  end
  subgraph After[After the visit]
    X[Post-visit executor<br/>acts on advice, no key]
    R[Counterfactual replay<br/>rewind a pivotal turn]
    H[Evaluation harness<br/>metrics with 95% CIs]
  end
  C -- fixed facts --> V
  S -- advice given --> X
  ST -- snapshots --> R
  T -- replies scored --> H
```

The validator is the one guarantee: every reply may only use fact IDs the student has unlocked, and any new claim is checked against the ledger and then frozen as canon.

**Per-turn contract.** One structured, streamed model call returns `{speech, fact_ids, new_claims, rapport_delta, jargon_flags}`. Disclosure rule: reveal fact *f* if it was asked about and rapport ≥ θ\_f(persona). A persona is a θ vector, a vocabulary list and a voice style.

**Why rivals miss it.** They invest in voice and avatars, treat consistency as prompting and judge by feel. Agreeableness is the failure nobody tests for, and judges hit it within 30 seconds.

**Stripped out:** unvalidated cognitive twins, heavy RL, arbitrary trust or empathy scores, 3D or photorealistic avatars.


---
Source: team knowledge base (Claude Docs), exported 2026-11-27.
