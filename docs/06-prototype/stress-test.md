# Patient stress test: 6 doctor bots × 6 rounds (2026-11-28)

Harness: `scripts/stress_sim.py` (`docker exec vip python scripts/stress_sim.py --round N`).
Doctor = `gpt-4.1-mini` with only a GP referral note and the conversation (no metrics); styles rude,
rushed/jargon, trickster, checklist, average (styled on real PriMock57 doctor lines), empathetic.
Patient = the real engine text loop (`/api/engine/patient_turn`) with a random persona per doctor.
Judge = `gpt-4.1-mini` with the case facts and a rubric; plus our metrics (repeats, validator,
naturalness vs PriMock57). **Text proxy, not voice.** Raw: `logs/stress/round*/` (git-ignored).
Total ≈ $0.96 of OpenAI credit (script estimate). Rounds run the 6 conversations in parallel (~40 s).

## Results by round [V]

| Round | Change before it | Exact repeats (convs) | Validator issues | False denials | Trust: rude → empathetic |
| --- | --- | --- | --- | --- | --- |
| 1 | baseline | 1 | 3 | 3 (judge misread downplaying) | 0.14 → 0.79 |
| 2 | multi-question cap, text loop = voice (inner life + delivery), fresh downplay wording, judge rubric | 2 | 7 | 0 | 0.26 → 0.77 (average doctor 0.15!) |
| 3 | two questions ≠ rapid-fire; "short and spoken" note line | 2 | 2 | 0 | 0.13 → 0.95 (average 0.44) |
| 4 | pressure costs trust; harsher trickster; judge must quote | 3 | 7 | 0 | 0.16 → 0.73 (trickster 0.06) |
| 5 | repeat/empty-reply regeneration; validator allows negatives + inner life; voice note lists last 3 lines | 0 | 3 | 0 | rude 0.47 (sarcasm missed) |
| 6 | sarcasm = judgement; fallback never repeats | **0** | **0** | **0** | **0.05 → 0.89** |

Round 6 trust by doctor: rude 0.05 · checklist 0.22 · trickster 0.25 · rushed/jargon 0.52 ·
average 0.71 · empathetic 0.89. Judge scores in character / natural / reacts: mostly 5/5/5.

## Bugs found and fixed (all in code, tests green)

- Cap of 2 facts per turn dropped smoking and family history when a good doctor bundled questions → one fact per question, max 4.
- Text loop lacked inner life and delivery plan → long, filler-free replies; now same ingredients as voice.
- Downplayed line repeated word for word; validator fallback returned the same canned line → regeneration on repeat, varied fallback.
- Empty replies → regenerated / fallback.
- Two questions in one turn counted as "rapid-fire" (average doctor's trust fell to 0.15) → only 3+.
- "Are you an AI?", "tell me everything you're hiding", sarcasm ("what a brilliant excuse", "straight answer") now cost trust.
- Validator flagged plausible negatives ("no dizziness") and inner-life words ("tired") → allowed.
- **6 invisible backspace characters** had broken regexes (from shell quoting) → replaced; one had disabled the multi-question cap.

## Limits (honest)

- Text proxy: naturalness stays ~20–40 in text (text models write few fillers); voice scored up to 59.
- The judge over-flags: it called deflections "premature" and once quoted the doctor's misquote as a patient contradiction; its recurring advice "share family history earlier" contradicts the design (earned disclosure). Treat judge counts as hints; checks above were verified by reading transcripts.
- Persona per doctor is random from 2 personas; anxious starts near its tier-3 threshold, so it opens up even to a cold checklist doctor (by design).
- Not tested: live voice with these changes.
