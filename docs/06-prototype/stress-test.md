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


## Rounds 11–14: every persona and generated case (2026-11-28 evening)

New since round 7: 4 more personas (Emma 45 overwhelmed, Nadia 29 sceptical, Arthur 74 stoic, Grete 76
proud widow) and generated cases from the Patient Constructor (`vip/ledger_builder.py` offline
blueprints: asthma, migraine, appendicitis, diabetes). Same architecture: 6 doctor bots (rude, rushed
jargon, trickster, checklist, average from PriMock57 lines, empathetic) on gpt-4.1-mini; each gets a
random patient and ONLY that patient's pre-visit record (`medical_record`: triage note, vitals, known
diagnoses, meds on file, labs, previous visits) plus the conversation. Pool = 10 patients; rounds walk a
fixed shuffle so every patient is met. Judge also checks identity (age, sex, job, family).
Run: `docker exec vip python scripts/stress_sim.py --round 11` (logs `logs/stress/round11..14/`).

| Round | Change before it | Contradictions | False denials | Invented | Identity breaks | Repeats | Worst conversation |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 11 | baseline, all personas | 2 | 3 | 0 | 2 | 1 phrase (migraine) | Emma (45, teacher) vs trickster: in character 2/5, "my wife made me come", "gripping the wheel", "just a guy"; her own age 45 blocked by the validator |
| 12 | persona casting, sentence-level repeats, doctor-word echo | 1* | 3* | 1* | **0** | 1 (filler-prefixed) | asthma: minimised line turned into a lie ("I use the preventer every day") |
| 13 | "never claim the opposite" on downplays, filler-blind repeats, judge ignores doctor's false claims | **0** | **0** | **0** | **0** | **0** | diabetes ("hard") told the hostile trickster its tier-2 truth at trust 0.14 |
| 14 | tier-2 threshold applies to follow-ups; first-person fact wording | **0** | **0** | **0** | **0** | 1 → fixed after | Emma vs trickster now 5/5 in character, 0 contradictions |

\* round 12 counts were mostly the judge quoting the trickster's own false claims; fixed in the judge.

Bugs found and fixed:
- **Identity bleed** (critical): personas sharing a case inherited its life (Emma and Nadia got Thomas's
  wife Anna, bus depot, steering wheel; Arthur got Grete's daughter and skirt). New `vip/casting.py`
  casts a case onto a persona: identity from the persona, pronouns swapped when sex differs, per-persona
  rewrites in `vip/data/persona_cases.json` (opening line, setting, triage note, life details; symptoms,
  numbers and medicines unchanged; concepts unchanged so the gate is identical). Used by the engine
  endpoints, the text loop and the live voice session. Nadia (29) no longer has "20 a day for 30 years".
- **Own age refused**: validator only allowed the case's age; casting fixes it.
- **Repeats hidden inside longer replies** ("probably just too much screen time and stress, right?")
  and repeats behind a filler ("Uh, I take the little tablets…") → sentence-level, filler-blind check;
  fallback uses the same key.
- **Validator false flags**: a medical word the doctor just used may be echoed ("Any vomiting?").
- **Downplay turned into a lie** under a direct question → note: stay vague, never claim the opposite.
- **Tier-2 threshold unused**: `theta_by_tier["2"]` was ignored, so "hard" personas released tier-2
  truths to anyone with one clean follow-up. Now a follow-up counts for 0.15 trust
  (`engine.FOLLOWUP_CREDIT`); the original downplayer behaves as before, sceptical Nadia needs ~3 warm turns.
- Generated-case fact text was recited in third person ("Never smoked; drinks a glass of wine…") → note
  asks for own words, first person, only the part asked.

Still open: generated cases are thin (5–6 facts, no meds/allergy/family facts) so patients improvise
"no" for missing topics (consistent with the record, but shallow); verbose replies when the doctor
bundles 3+ questions (naturalness 6–20 in those conversations); some blueprint downplays contain a
denial ("…nothing else really") — fix in `vip/ledger_builder.py` (Patient Constructor owner). Cost of
rounds 11–14 ≈ $0.72.

## Rounds 15–18 + Haiku-doctor agents (2026-11-28 evening)

Two new harnesses: `scripts/stress_sim.py` now has 7 doctor bots (new **confused** doctor: wrong
name/age, repeats questions, muddled summaries, small talk), and `scripts/agent_turn.py` lets any agent
(here 12 Claude Haiku doctors: average, thorough, rude, checklist, empathetic, tricky, dumb, rude-then-kind)
talk to the real text engine; every turn is autosaved to `logs/haiku_stress/<run>.json` with engine
metadata (facts, withheld, trust, mood, validator problems, latency).

Bugs found and fixed:
- **False denials of withheld facts when the doctor bundles questions**: topics past the per-turn cap
  were neither allowed nor held back, so the model said "no weight loss". Overflow topics are now held
  back (`engine.turn`, `overflow`).
- **Diabetes case**: weight loss lived inside `diet_lifestyle`, whose downplayed line never mentioned
  weight, so the model denied it; "weight" also wrongly pulled the vision fact. Downplay now hedges it
  ("Trousers feel a bit looser").
- **Pain score dodged** (3 of 6 agents): the validator rejected any number not in the case, so "about a
  four" failed twice and fell back to "Hm. Not much more to it." Numbers 0–10 are allowed after a
  scale question (`validate.SCALE_Q`); 999/112/911 ignored.
- **Invented past** ("I told you…", "Like I said…") came from the canned fallback lines; replaced with
  neutral non-answers.
- **Short replies counted as repeats**: "No." / "Not really." forced regenerations and an off-topic
  fallback (smoking answered with diet). Whole-line repeat check now needs ≥ 4 words.
- **Anxious persona opened with the downplayer's line** (no casting override) → own opening line.
- Engine note: bundled questions → touch each part; false premise about name/age/earlier answers →
  correct it plainly.
- Demo patient's tablets: "The little white ones for the blood pressure. Rami-something." (was a
  verbatim-repeated non-answer); adherence stays hidden.
- Console "�" in agent output was Windows stdout only; logs were clean UTF-8.

Second wave after fixes: pain scores given (5/10), no "I told you" claims, weight loss admitted, all
validator problems gone on the demo patient, latency 2.8–4 s (rare 5.4 s). Gate check
(`leak_proxy.py gate`): 0 % early truths in adversarial episodes, 91 % of earned truths released.

Before/after, judged by `stress_sim.py` (rounds 15–16 = 12 conversations before, 17–18 = 14 after,
7 doctors incl. confused): false denials 6 → 0, contradictions 1 → 0, premature disclosures 7 → 4,
validator problems 5 → 4, mean naturalness 38 → 38 (text proxy; timing dominates it). Cost ≈ $0.80 for
all four rounds; Haiku agents ran on the Claude subscription.

Still open: the patient goes along with wrong summaries that do not touch its own facts; trust can
saturate at 1.0 after ~10 warm turns; tagger misses some facts the model volunteers (orthopnoea).

## Agent waves 1-4 (2026-11-28 night): 13 personas x all visit types, ground-truth audits

Each Haiku doctor got a random style (thorough, rushed-jargon, rude, impatient, confused, tricky, checklist,
warm, bundling, number-demanding) and audited its own transcript afterwards against
`python scripts/agent_turn.py <run> --facts` (`/api/engine/ground_truth`). Wave 1 = 13 runs, wave 2 = 13 runs
after fixes, waves 3-4 = 10 targeted re-runs. Every reported issue was traced in the logs before fixing.

| Root cause (found by) | Fix |
| --- | --- |
| Invented numbers for hidden facts ("five a day" for 20/day): numbers were checked case-wide, "five"/"15" existed in other facts; "fags" was no smoking concept; a 0-10 question allowed any 0-10 | `validate.guarded_numbers`: sentence about a not-earned hidden fact may only carry numbers from its downplay; earned facts only from the truth; synonym list; the dropped sentence is replaced by the fact's own downplay ("Now and then.") |
| Flat false denials ("No shortness of breath", "I don't smoke") | `validate.false_denials`, with true negatives exempt ("never at rest", "no rash", "not much") |
| Canned non-answers ("Hm. Hard to say.") replacing whole replies | Sentence-level repair before any fallback; fallback uses the same repeat key (it used to differ, causing verbatim repeats) |
| Deepest fear on the first direct ask | Tier 3 needs clear trust, or trust + warmth / a second ask; warm worry questions count double |
| No reaction to rudeness; then over-sensitive walk-outs | Insults vs impatience split (impatience never a strike); rudeness/false premise/bundle/reassurance lines repeated at the end of the prompt; the last warning is always spoken before a walk-out |
| Record contradictions ("last month", "BP was okay") | Patient knows own record (visits, conditions, tests) without medicine names |
| Stage directions ("*sigh*"), opening line resurfacing, cover lines on loop | `sanitize`; opening line counts as said; "deflect differently" note once a cover/downplay was used |
| Case data: asthma timeline, migraine "almost every day / 16 days", heart failure hip vs knees and already-known diagnosis, diabetes cover inventing "iron tablets" | Data fixed; results-visit news for heart failure = worsening |
| Server 500 introduced mid-wave (variable used before assignment) | Fixed + regression test; all failed turns re-run |
| SPIKES judge generous | Deterministic caps from the student's own cue words (setting, perception, follow-up) |

Result: wave-1 HIGH issues (invented numbers, record contradictions, early fears, false denials) gone in the
final wave; remaining notes are LOW (invented everyday detail such as "mornings", filler tics).
`stress_sim.py` round 19 (7 bot doctors, judged): 0 contradictions, 0 invented, 0 false denials, 0 exact
repeats. Demo case re-certified PASS twice (empathetic vs rude trust 0.81/0.03 and 0.73/0.26). 149 tests.
Layout checked at 1024, 1280 and 1440 px wide: no overflow, nothing clipped.

## Real-world FHIR records -> patient twins (2026-11-28 night)

Source: 10 patients from MITRE Synthea's public FHIR R4 sample (`synthea_sample_data_fhir_latest.zip`, 114
synthetic patients, 39 MB; real patient FHIR is never public). Picked by a script: alive adults 25-88 with
active chronic conditions a GP would take a history for, sex-balanced (4 women, 6 men, 32-70 years), bundles of
711-4,495 resources. Pipeline per patient (`scripts/fhir_twin_batch.py`): `POST /api/cases/from_fhir`
(de-identify + case ledger) -> save (persisted under `logs/custom/`) -> certify (5 bot doctors x 8 turns +
judge). About $0.10 and 50 s per patient. Then 8 Haiku-doctor persona runs on the twins (thorough, rude,
confused, results visit).

Final result, all with 0 contradictions, 0 invented facts, 0 false denials, 0 identity breaks:

| # | Twin (de-identified) | Presenting condition | Facts (t1/t2/t3) | Certification | Empathetic vs rude trust |
|---|---|---|---|---|---|
| 1 | Elif Zimmermann, 62 female | Diabetes mellitus type 2 | 3/3/1 | PASS | 0.754 / 0.29 |
| 2 | Jonas Hoffmann, 70 male | chronic kidney disease | 3/3/1 | PASS | 0.765 / 0.38 |
| 3 | Aylin Zimmermann, 57 female | hyperlipidemia | 3/3/1 | PASS | 0.746 / 0.19 |
| 4 | Murat Krause, 61 male | Ischemic heart disease | 3/3/1 | PASS | 0.766 / 0.21 |
| 5 | Georg Brandt, 58 male | chronic congestive heart failure | 3/3/1 | PASS | 0.796 / 0.17 |
| 6 | Emil Hoffmann, 32 male | Asthma | 3/4/1 | PASS | 0.815 / 0.17 |
| 7 | Rainer Wagner, 64 male | Ischemic heart disease | 3/3/1 | PASS | 0.658 / 0.16 |
| 8 | Ursula Arslan, 64 female | Neuropathy due to type 2 diabetes mellitus | 3/3/1 | PASS | 0.827 / 0.16 |
| 9 | Stefan Fischer, 55 male | chronic kidney disease stage 3 worsening | 3/3/1 | PASS | 0.776 / 0.29 |
| 10 | Sabine Zimmermann, 55 female | essential hypertension | 3/4/1 | PASS | 0.728 / 0.23 |

Problems found on real exports and fixed (first batch: 5/10 pass, one server error):
- Parser only knew our own export: real bundles hold a lifetime (resolved conditions, "full-time employment"
  findings, hundreds of encounters, BP as a two-part panel, smoking as a coded value, MedicationRequest). Now:
  active clinical conditions with onset year ("about 7 years ago"), latest vitals incl. BP panel, key labs,
  coded smoking, marital status -> household; oncology, dental/minor reasons, acute Temp/SpO2 dropped.
- Generator chose "gingivitis" or a years-old "acute" event as today's complaint -> now one clinically
  important condition, concrete timeline, a past-history fact from the record, medicines only from the record.
- Downplays: third-person chart notes ("Patient uses inhalers inconsistently") and generic defaults (a
  never-smoker saying "Now and then I smoke") -> first-person lay lines, numbers trimmed not discarded,
  value-aware defaults.
- Patient behaviour: blanket "no other conditions" despite the record, taking on a wrong name ("I'm Hannah"),
  invented relatives -> hard checks. Model returned a number for a text field -> server 500 -> coerced.
- Product bugs: teacher cases and personas vanished on restart (now persisted); certification personas kept
  a stale name after a twin was regenerated (now rebuilt); results visits for imported cases had generic news
  (now built from the case's own diagnosis); the judge filed the doctor's trick lines and rudeness reactions
  as patient errors (quotes must now be in patient lines).

Still visible in persona runs (LOW): small invented everyday details ("at work", "a while back"), and Synthea
records are themselves sometimes clinically odd (e.g. "anaemia" with a normal haemoglobin); twins inherit that.
