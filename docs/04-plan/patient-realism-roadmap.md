# Patient realism roadmap: inner state, memory of the doctor, measured naturalness

Discussed 2026-11-28 (Kartik + Claude). Owner: Person A (voice, demo), with hooks into Person B's
engine ([patient-engine-from-resume-pipeline.md](patient-engine-from-resume-pipeline.md)).
Game-design precedents: [../03-ideas/game-dialogue-mechanics.md](../03-ideas/game-dialogue-mechanics.md).

## 1. A patient who believes he is real and feels it (built 2026-11-28)

Code: `vip/inner_life.py`, data `vip/data/inner_life.json` (each line cites its evidence; checked by
`tests/test_inner_life.py`), appended to the live voice prompt in `/api/realtime/session`.

Write the persona as a lived moment in first person, present tense, not as a fact list:
"You've come straight from an early shift at the depot. You took the stairs up slowly, half-waiting
for that band round your chest to come back. It didn't, this time." (An earlier draft had a new
episode on the stairs; dropped because it would add an event the case does not contain.)

Inner state block, refreshed per turn:
- **Body**: tiredness, his back (`other_meds`: ibuprofen for his back).
- **Fear**: his father died of a heart attack at 58, his age now (`family_hx`).
- **Goal**: get it over with, back to the shift; his wife made him come.
- **Shame**: the smoking (`smoking` minimised).

Hard rule (matches the engine plan's "emotional cues tied to evidence facts"): every feeling and
sensation must come from a case fact. He may *feel* more, he may never *invent* a symptom.
Never step out of character ("as an AI ..."), never say he is simulated.

## 2. Memory of how the doctor treated him (built 2026-11-28)

Code: `vip/memory.py` (save/load in `logs/memory/`, presets, prompt block), `POST/GET /api/memory`,
`visit`/`doctor` in `/api/realtime/session`, client: Visit switch, name field, trust meter, toast,
auto-save on Stop. Tests: `tests/test_memory.py`.

After each visit, store a relationship memory per doctor (student): trust at the end, what the
doctor did (interrupted, jargon, empathy, rushed, summarised), what he already disclosed.
Next visit:
- trust starts where it ended (→ `state.trust` / `trust_start` in `/api/voice/plan`);
- greeting matches: warm ("Ah, doctor, good to see you, how are you?") vs curt ("Hi.") vs wary;
- facts already admitted stay admitted (said ledger carries over), no re-hiding.

**The bias is the feature**: real patients carry grudges and build trust over visits (continuity of
care). It stays fair because it is explicit and controllable:
- **Teacher switch** = difficulty: fresh patient · returning after a good visit · returning after a
  bad visit (harder test case). A teacher can also set the remembered history by hand.
- **Scoring**: grade the student on trust *gained* during the visit, not the absolute level, so a
  hostile start never penalises them.
- UI cue borrowed from games: "Thomas will remember that." when a moment changes the memory.

Demo moment: the same patient, warm or cold, depending on how he was treated last time.

## 3. Measured naturalness against real patients (~1–2 h)

From PriMock57 (57 real mock consultations, CC BY 4.0, already used for gaps): per patient turn,
measure filler rate, answer length, reply gap, how often the patient volunteers vs answers. Run the
same on our session logs → a naturalness score ("our patient vs real patients"). Feeds the pitch and
the tuning of `vip/data/voice_traits.json`.

## Rejected: training a voice model on House M.D.

- **Copyright**: show audio/scripts are not ours to train on, at a company's challenge.
- **Not realistic for this task**: dramatised acting, rare diseases, compressed TV timing; not a GP
  history-taking.
- **Not feasible**: the realtime voice model cannot be fine-tuned; training our own voice model
  needs weeks and GPUs (we have ~30 h).
- Instead: PriMock57 for timing/style statistics and evaluation, and prompts for behaviour.
