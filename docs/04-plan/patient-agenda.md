# Patient agenda: the patient runs his own consultation

Branch `patient-agenda` (from `origin/main` at `364277b`; `main` untouched). Code: `vip/agenda.py`, wired in
`vip/engine_api.py`, `vip/post_visit.py`, `web/app.js`. Tests: `tests/test_agenda.py`, `tests/test_leaks.py`.
Measurements: `scripts/agenda_two_doctors.py`, `scripts/agenda_matrix.py`, `scripts/earned.py`, `scripts/stress_sim.py`.

**Principle.** CODE HOLDS THE TRUTH: the facts, what may be revealed, what he cannot know, what was said, his current
state. THE MODEL HOLDS THE PERSON: how he reads the doctor, what he feels, how he words it. No new situation rules, no
keyword-triggered behaviour, no exit by keyword.

## Phase 0: prerequisites

1. **Leak.** Topic labels reached the model ("Holding back on smoking (20/day for 30 years)") and the browser. Now:
   topics and `private` labels name the area only; every hidden fact has `leak_terms` (its decisive content);
   `engine.neutral_label` is a second lock; `lint_case` rejects a topic that names its own value;
   `vip/leakcheck.py` + `tests/test_leaks.py` check the session prompt of every persona, every withheld per-turn note,
   the student-facing config. Persona prose that named a hidden fact was rewritten (Thomas's "like his father at 58",
   Grete's "cooking for one", Sofia's cat, Mehmet's brother, the Ramipril in Thomas's literacy line).
   `/api/cases/{id}` and `/api/engine/ground_truth` are teacher-only (`vip/access.py`: `X-Teacher-Key` equal to
   `VIP_TEACHER_KEY`; unset = this machine only). The studio sends the key from `localStorage.vip_teacher_key`.
2. **Knowledge boundary.** `prompts.UNKNOWN_POLICY` / `UNKNOWN_POLICY_GATED` replace the "plausible, unremarkable negative"
   rule in every case file and in the case builder: *not sure or haven't noticed, never a firm yes or no; you know what you
   feel and have your own guess, but you do NOT know your diagnosis*. The PRIVATE TOPICS behaviour stays.
3. **One rule system.** Removed from the old DISCLOSURE RULES / LANGUAGE block (engine sessions): the tier-1/2/3 rule (the
   code gates it; kept for the non-engine legacy prompt), "fillers like well, hm" and "short, natural, spoken sentences"
   (shared rule 4 says it), "keep most answers to one to three sentences" (contradicted the per-turn word limits). Added
   to `shared_rules`: the diagnosis rule and the medicine rule (two standing character rules, below).

## Phase 1: needs, diagnosis reaction, natural closing

**Needs** (per session, in code, `state["agenda"]["needs"]`): understand / accept / plan / life / safe, each 0..1.
Weights are derived from `what_drives_them` (wants, afraid_of, will_ask), `own_theory` and `vector.anxiety`
(`agenda.derive_weights`, generic English cue families, nothing per persona):

| patient | understand | accept | plan | life | safe | why |
|---|---|---|---|---|---|---|
| Thomas (`downplayer`) | 0.10 | 0.17 | 0.23 | **0.35** | 0.15 | "be back driving on Monday", licence, job |
| Walter (`anxious`) | 0.24 | 0.11 | 0.15 | 0.18 | **0.32** | "Is it serious? Be honest", anxiety 0.85; reassurance fills `safe` at 0.7x slower |
| Grete (`proud_widow`) | 0.10 | 0.16 | 0.10 | **0.41** | 0.23 | stairs, choir, "manage on her own", "in a home" |

**Mind step.** After every doctor turn ONE structured call (`POST /api/engine/mind`, `agenda.mind`) runs in parallel with
the reply (the browser fires both; the harness `gather`s them). It reports, as data: what the doctor meant, the
diagnosis in the doctor's own words, whether a reason was given, whether he accepts, how he feels (words, never numbers),
how much each need was addressed (none/some/fully), the instructions the doctor gave (with the doctor's exact words and
how clearly they came across), whether the doctor was dismissive or wrapping up, and whether he is done. The code turns
that into numbers (`apply_mind`), verifies the quotes against the doctor's real words, and decides `done`. The state
updates the NEXT reply; the reply never waits for it.

**Per-turn note** (`agenda.block`): plain words. What the doctor said it is, whether he has accepted, what the doctor told
him to do (only the doctor's words), how he feels, how much he trusts the doctor (words), and the most pressing need
(`pressing`: weight x what is still open, among the needs his stage allows), with his own question from `will_ask`.

**Diagnosis reaction.** Standing rule in `shared_rules`: he cannot know, so he never says it is or is not what he has;
if the doctor names something with no reason he asks why in one short question, once a reason is given he accepts his own
way and moves on. Code: `doubt` counts doctor turns since the diagnosis without a reason; one or two "why?" are normal;
a third without any explanation (or two dismissive turns, or the doctor wrapping up twice before his needs are met) ends
in a polite, unconvinced exit. A wrong diagnosis is accepted like a right one; the debrief shows the case's diagnosis
next to what the doctor said (`post_visit`: `true_diagnosis` / `student_diagnosis`, which now defaults to the agenda's
`dx`).

**Medicine questions.** Standing rule: he does not know medicines, asks in everyday words from his own life, names a
drug or dose only if the doctor did, and then repeats the doctor's word (enforced, see invariants).

**Natural closing.** `done: yes` needs acceptance, weighted coverage >= 0.72 and the plan need >= 0.5; the model proposes
(`done`, its own `closing_line`), the code decides. Before closing he says the plan back (Phase 2). The browser no longer
ends on a goodbye keyword (`CLOSING_RE` and `/goodbye/` removed); walk-out stays for abuse only. A goodbye from the
doctor is just another turn the mind step reads. If his reply to the closing turn is itself a question, the visit does
not end until the doctor has answered.

**Invariants** (`agenda.check`, code only, no style checks): no flat denial of the doctor's suggestion (a sentence ending
in "?" and hopes such as "I just hope it's not serious" are fine); no invented test or visit; no hidden fact before the
gate allows it (`leak_terms`); "like I said" only for something he actually said; "you said" only for the doctor's actual
words; no assistant or meta phrases; no medicine name or dose the doctor did not say. Text path: folded into the existing
validate-regenerate-repair loop. Live voice: `POST /api/engine/audit` after each spoken reply, violations logged as
CRITICAL (`vip.agenda` logger) and kept in `state.violations`; prevention is the state in the note.

## Phase 2: teach-back

When `done` would be yes and the doctor gave instructions, the mind step hands back a follow-up line instead: he says the
plan back in one or two sentences, built ONLY from the instructions the doctor actually gave, each tagged clear / vague /
lost by how it was said (plain words, hurried or jargon, not caught). A clear explanation gives a correct summary, a poor
one a hazy or wrong one ("So... tablet when it hurts?"). A judge call grades it (correct / partly / wrong). If the doctor
corrects it he says it back once more; then he closes. Quality changes understanding and teach-back accuracy, not
acceptance (acceptance needs any reason).

## Phase 3: outcome link

`post_visit.simulate_post_visit(..., agenda=state)` (`POST /api/post_visit` takes `agenda`): accepted + plan understood +
teach-back correct + life question answered -> adherent and stable ("Safe & Empowered"); misunderstood or unconvinced ->
non-adherent, back at his shift, "At Risk — Misunderstood or Unconvinced". New row "72 hours at home". Without an agenda
the old behaviour is unchanged.

## Client

Text mode: `patientTurn` fires reply and mind step together; `onMind` shows the follow-up (teach-back, closing) as a second
bubble and opens the debrief; the Coach tab shows his needs. Live voice: `runMind` after each gate, the follow-up is spoken
as a conversation item once he has finished his reply; closing ends the call. Rewind restores the agenda from the snapshot.

## Results

See the table in `docs/06-prototype/patient-agenda-results.md`.
