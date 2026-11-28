# One mind per reply: THINK -> CHECK -> SPEAK

Branch `patient-agenda` (backup of the previous agenda-layer design: branch `patient-agenda-v1`, see `patient-agenda.md`).
Code: `vip/mind.py`, `vip/hardcheck.py`, `web/thinking.js`, `web/app.js` (live path), `vip/engine_api.py` (`/api/mind/turn`,
`/api/engine/patient_turn`). Tests: `tests/test_mind.py`, `tests/test_leaks.py`.

**Why.** Many systems each controlled part of every reply (regex behaviour categories, trust, gate, priority lines, mood machine,
an async agenda mind step, the validator) while Realtime spoke before any of them finished. Live failure: an insult was ignored,
then an unsolicited second message arrived before the doctor could answer, and he kept talking after his goodbye.

**Now.** One doctor turn -> at most one patient reply.
1. The gate (`vip/engine.py`, kept: single-prompt leaks were 36/60 vs gate 0/60) decides which facts he may use and which he
   keeps to himself. Regex stays only as a soft trust input to it.
2. ONE streamed LLM call (`mind.run_turn`, default model `gpt-5.4-nano`, `VIP_MIND_MODEL` overrides) sees persona, the whole
   conversation, the allowed facts and what he keeps to himself with the persona's own reason (never hidden values), his earlier
   private thoughts, trust in words. It returns `feeling` (streamed first, the avatar reacts to it), `thought`, `say`, `leaving`.
3. Two hard checks in code on `say` (`hardcheck.py`): no medical fact outside the allowed facts (invented symptom, number, test,
   visit, medicine, dose, unreleased hidden fact), no confirming or denying a diagnosis or cause (a question or a hope is fine).
   Regenerate once with the reason, then a short non-answer ("I don't know... why?"). Nothing about style or length.
4. Leaving only from `leaving`: `satisfied` -> goodbye + debrief, `fed_up` -> walk-out outcome. After that reply the state holds
   `ended` and no further reply is produced.
5. Shared rules: five short ones in `personas.json` (diagnosis, facts, patient-not-assistant, non-medical freedom, spoken turns).

**Removed:** agenda mind step and needs numbers (`vip/agenda.py`, its notes, `/api/engine/mind`, `/api/engine/audit`), the
per-turn note builder with its priority lines (judgement, leading, bundled questions, impatience, reassurance), mood bands and the
mood machine, strikes and code-decided walk-outs/warnings, keyword goodbye detection (`CLOSING_RE`, `/goodbye/`), silence nudges
(unsolicited patient messages), the delivery directive and repeat-line checks in the patient path, `/api/engine/turn`.
**Parked (live on `patient-agenda-v1`):** teach-back, the 72-hour outcome link from needs/teach-back (`post_visit.py` is back to
main's version), the needs weights, the agenda eval scripts. The visit-memory block is passed to the thinking pass.

**Voice.** `create_response` and `interrupt_response` are false (docs: then the model never replies on its own). On the
doctor's turn the browser streams `/api/mind/turn` (server text model: faster than a text-only Realtime response and the gate and
hard checks live on the server); only the checked `say` is voiced by an out-of-band response (`conversation: "none"`,
`output_modalities: ["audio"]`, instructions "say exactly ... He feels: ..."). Verbatim voicing: 12/12 in
`scripts/realtime_verbatim.py`, 57/57 in the side-by-side run; first audio ~350-400 ms after the response is sent. If the doctor
speaks again while he thinks: abort, wait for the whole turn, think again.

**Avatar.** `web/thinking.js` on the existing SDK only: generic thinking start at once (gaze breaks away, inhale, slower blink),
feeling-driven blend (shocked: freeze, eyes drop, swallow, lips press; offended: brows down, head back, jaw; relieved; unsure:
eyes up/side, frown, tilt; embarrassed: down and away, flush), persona flavour from the vector (contained / restless / composed),
long pauses grow into the full sequence, gaze returns to the doctor before the first audio, cancel -> attentive listening.

**Teacher view.** `state.head` per turn (doctor said / patient said / thought / feeling) is saved with the session log; shown in
the debrief ("Inside his head", after the visit) and in the studio (`/api/sessions`, `/api/sessions/{name}/head`, teacher only).

## Measurements (2026-11-28)
See `docs/06-prototype/one-mind-results.md`.
