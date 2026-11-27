# Demo case, evaluation plan and demo script

**Case (recommended).** The slides' own patient, so judges recognise it, extended with a PROOF-style life:

| Layer | Content |
| --- | --- |
| Identity | 58-year-old bus driver at the depot; married; his wife made him come |
| Chief complaint (volunteered) | "Honestly, it's probably nothing" / "just a bit tired lately" |
| Hidden facts | Chest tightness on the stairs since Tuesday; sometimes into the left arm ("the steering wheel"); 20 cigarettes a day for 30 years; blood-pressure tablets, often forgotten |
| Hidden fear | His father died of a heart attack at 58 |
| Life artefacts | Shift roster, tablet box, cigarette packs, phone calendar |
| Post-visit tasks for the executor | Take the tablets; book the cardiology appointment around shifts; know when to call an ambulance (rest pain) |

Alternative from the research log: Emma, 42, breathlessness and cost-driven inhaler rationing. Pick one case and go deep.

**Two personas, one ledger:** a dry-humoured downplayer and an anxious catastrophiser.

**Evaluation harness.** 3 simulated students (thorough and empathetic, rushed and jargon-heavy, adversarial) × 2 personas × about 30 runs, on a cheap text model (keys are capped), compared with a naive single-prompt baseline. Every metric reports numerator, denominator and a 95% confidence interval.

| Metric | Definition |
| --- | --- |
| Contradiction rate | Turns contradicting the ledger / all turns (LLM judge + ledger check) |
| Leak rate | Hidden facts disclosed without a triggering question / episodes |
| Unlock rate | Hidden facts elicited / hidden facts, per student type |
| False-premise resistance | False premises corrected / false premises injected |
| Jargon catch rate | Out-of-vocabulary terms queried / terms used |
| Persona identification | Blind-classifier accuracy guessing the persona, facts fixed |
| Post-visit task success | Executor assertions passed / assertions |
| Latency | P50 and P95, end of student speech to first patient audio |
| Ablations | Remove gating, ledger, persona parameters one at a time |

**3-minute demo script.**

1. A judge interviews the patient by voice, unscripted, and tries to trick it.
2. Switch persona: same history, different patient.
3. Show the post-visit world: what the patient actually does with the advice.
4. Rewind one pivotal turn, try a better question, show the different outcome.
5. Show the dashboard: metrics with confidence intervals against the baseline.

Backup: a recorded run and a text fallback (headset mic, loud room).


---
Source: team knowledge base (Claude Docs), exported 2026-11-27.
