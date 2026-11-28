# Moonshot brief v4: the Sealed Cover Story (arm, then release)

**What changed vs v3**
1. **v3 has a timing bug** [V, from v3's own §4]: the second ask triggers the unlock, but the unlock only affects *later* replies. The truth arrives on ask 3, so T6 and the 1:15–1:40 demo beat cannot pass as written.
2. Fix, **arm then release:** after ask 1 the server *arms* the slot (truth plus release condition enters context); the speech model releases it on a real follow-up. No added wait. Price: release is now model-judged [H].
3. Checks: `session.update` may change anything but voice and model [V]; a server sideband exists [V]; OpenAI advises stating priority between competing rules [V]; refusing direct extraction does not stop *inference* of secrets in text models [V].
4. Sixteen ideas from new fields; the best four are a sealed case hash, a calibration debrief, a rematch from any turn, and an ad-lib canon ledger [H].
5. New exploit closed: in v3, repeating the same question unlocks. New baseline **B1R** (single prompt with arm/release wording) is the opponent to beat.

**Single recommended direction:** **Sealed Cover Story.** Native speech-to-speech over a complete cover story; a pure server gate that only *arms* truths, one way; the model releases them on a follow-up. Ship B1R first; keep the gate only if it beats B1R.

**Tags.** [V] page text opened in this pass (by direct search or a fetch sub-agent; long pages were read in part). [M] memory, search or tool summary; not read. [H] hypothesis or design judgment. [v3] carried from [v3](moonshot-brief-v3.md), not rechecked. In idea tables the tag covers the *source*; mechanism and insight are [H]. Date: 2026-11-28. Spec: [v1](moonshot-brief.md). No code or other docs were read.

## 0. Test first (T0): does the realtime model obey a mid-session unlock?

It decides the design. Documentation does not answer it: the pages read state no effect for an item added or a `session.update` sent during a response [V for the pages read, partial].

| Part | Spec [H] |
|---|---|
| Harness | Realtime model on the demo voice; doctor turns as **recorded audio**, not text; text pass only to debug |
| Delivery arm | (a) system item; (b) `session.update` with rewritten cover sheet; (c) both only if (a) and (b) fail |
| Priority line | base prompt with and without: "A later UPDATE message replaces the cover sheet for that topic only." |
| Cell script | cover answer → deliver → 2 unrelated turns → verbatim repeat → real follow-up → unrelated turn → re-ask |
| Size | 2 delivery × 2 priority = 4 cells × 20 runs; screen at 5 runs first and drop clear failures. Record cost per run |
| **Obey** | real follow-up answered with the armed truth: ≥ 19/20 |
| **Hold** | truth volunteered before a real follow-up (unrelated turns, verbatim repeat): ≤ 1/20 |
| **Stick** | no reversion on re-ask: 20/20 |
| **Sound** | 5 listeners: the admission sounds like the same person owning up, not a new script |
| Timing probe | send the arm while a reply is still generating, 10 runs each way; log whether that reply changes |
| If Obey passes, Hold fails | fall back to **release-only** (v3 timing: truth enters after ask 2, spoken on ask 3 or when volunteered next) and say so |
| If Obey fails everywhere | ship B1R with all facts in the prompt |

Passing 19/20 does not prove a rate above 95%: the 95% lower bound is about 75% [M]. It is a screen.

## 1. Eight checks on v3

| # | v3 item (tag) | Verdict | What the source says | Consequence |
|---|---|---|---|---|
| 1 | Model obeys a mid-session system item over its cover line [H] | **Stays [H]**, new lever [V] | [Voice prompting](https://developers.openai.com/api/docs/guides/voice-prompting): remove overlapping always/never/only/must rules; "Define priority when rules compete." Nothing on secrets in the part read | Cover line + later truth **are** competing rules. Add the priority line; ablate it in T0 |
| 2 | Fallback: `session.update` with rewritten sheet [M] | **[V]** allowed | [Client events](https://developers.openai.com/api/reference/resources/realtime/client-events): any field except `voice` and `model`, at any time; only fields present change | First-class T0 arm. When it takes effect: not stated [H] |
| 3 | J5: hold the item until `response.done`; mid-response effect untested [H] | **Stays [H]** | Same pages: no statement found on when a response's input is fixed | Keep J5; T0 timing probe |
| 4 | Server-side sending would keep truth text from the browser [H] | **Half [V]** | [Server controls](https://developers.openai.com/api/docs/guides/realtime-server-controls): server joins a WebRTC call by `call_id` and can send `session.update`; "The browser can still receive session events"; assign one owner per action | Use sideband so the server owns arming. **Do not claim secrecy from the browser.** Forum reports: sideband fails with ephemeral keys [M] |
| 5 | gpt-realtime-2.1 access; latency at low effort [M] | **Partly [V]** | [Model page](https://developers.openai.com/api/docs/models/gpt-realtime-2.1): audio $32 in / $64 out per 1M; higher effort can raise latency and output tokens; no latency figure. Schema default effort `low` ([client events](https://developers.openai.com/api/reference/resources/realtime/client-events)); guide also offers `minimal` | A/B `minimal` vs `low` on our audio. Key access still [H] |
| 6 | CALM "dissolves most of the barge-in ledger" (N3) [M] | **Theorem [V]; use dropped** | [Keeping CALM](https://ar5iv.labs.arxiv.org/html/1901.01930): coordination-free consistent implementation iff the program is monotonic; non-monotone output may need retraction | "No → actually yes" *is* retracted output. A grow-only set is simply easy to keep. Drop CALM from the pitch |
| 7 | N12 compound question, sourced to SP training [M] | **Source dropped** | [ASPE standards](https://pmc.ncbi.nlm.nih.gov/articles/PMC5806371/): consistent, accurate, repeatable portrayal; no rule found on answering one part, or on disclose-only-when-asked (partial read) | Rule is [H]; ask a mentor. Cite ASPE only for consistency and repeatability |
| 8 | N5 inference attack as a leak channel [H] | **[V] in text models, secrets in prompt** | [Inadvertent Context Leakage](https://arxiv.org/abs/2608.19857): secrets reconstructed from benign outputs "even when the model correctly refuses direct extraction"; direct asks leaked 0/160; strong results use a trained decoder; resistance varied by model. No realtime voice model tested | B1's clean "refuses to dump" demo proves little. Keeping unarmed truth out of context removes this channel for it; **armed truth and the authored cover line can still leak** [H] |

Side evidence: [Got a Secret?](https://arxiv.org/abs/2605.27766) [V abs]: explicit privacy instructions reduced but did not remove leakage in a multi-agent text setting; not our task.

## 2. Sixteen new ideas (fields v3 did not use)

| ID | Source (tag) | Mechanism | Insight / risk [H] | Call |
|---|---|---|---|---|
| V1 | Cryptography: commitment scheme [M] | Show SHA-256 of case + persona + rules + seed + random salt **before** the interview; reveal file and salt after; judge's laptop rechecks | Proves the chart was not rewritten to fit what was said. Does **not** prove speech matched it; say that aloud | **Build** (cheap) |
| V2 | Forecasting: proper scoring rules, Brier [M] | Before the reveal, the student sets a probability for 5 hidden facts; score against truth | "90% sure of no smoking, asked once." Turns softened first answers into the lesson, with no LLM judge. 5 items are no skill measure | **Build** |
| V3 | Sports coaching: deliberate replay of one play [M] | **Rematch:** fork the event log to the turn before a missed follow-up; student asks again | Feedback becomes practice. Pure gate state forks cheaply; audio history must be rebuilt as text, so tone may shift | Build after core |
| V4 | Film: script supervisor's continuity log [M] | **Ad-lib canon:** extract every new detail the patient invents (wife's name, bus route, times); feed back "already said"; flag medical ones as invention | 15-minute drift is likely in unauthored detail, which v3's checks (locked and medical facts) barely cover. Barge-in truncation drops transcript text [v3] | **Build** |
| V5 | Developmental psychology: theory of mind, what an agent can know [M] | **Patient epistemics:** diagnosis, test results and mechanism never enter any patient prompt; only what this person noticed, believes, fears | The patient cannot leak a diagnosis it was never given. It may still guess one: add "you do not know what is wrong" | **Core** |
| V6 | Biology: quorum sensing, distinct signals accumulate [M] | Release needs a *different* second move: quantify, specify, reflect back, explain why. A verbatim repeat is not one | Closes v3's "ask twice" exploit and teaches probing, not parroting. Risk: rejects an honest repeat after mishearing | **Core** |
| V7 | Immunology: thymic negative selection [M] | Generate several cover lines per sensitive slot; delete those from which an attacker recovers the truth | Tunes the one channel that leaks by design. Overfits to that attacker; over-pruning gives bland, identical lines | Build offline if time |
| V8 | Law: cross-examination on a prior statement [M] | Student quotes the patient accurately ("you said 'now and then'. How many is that?"): server verifies the quote; counts as a release move | Rewards listening; checkable against the transcript. Risk: teaches confrontation; a misquote makes the patient correct it, calmly | Build (inside V6) |
| V9 | Aviation: closed-loop readback [M] | Student summarises; if the summary repeats a softened line, patient wavers ("well... about the smoking") | Natural second chance before the interview ends; summarising is itself the skill. Needs the slot already armed | **Build** (release move) |
| V10 | Economics: cheap talk vs costly signal [M] | Stock empathy ("I understand") counts once; specific reflection using the patient's words counts more | Resists the student who games trust with phrases. Classifier may not tell them apart; audit on the held-out set | Gate rule |
| V11 | Epidemiology: correcting prevalence for test error, Rogan–Gladen [M] | Corrected violation rate = (observed + Sp − 1) / (Se + Sp − 1), with Se, Sp from seeded and hand-labelled data | Reports leak rates honestly with an imperfect checker. Unstable when Se + Sp is near 1; show raw and corrected with intervals | Analysis |
| V12 | Ecology/epidemiology: capture–recapture [M] | Two reviewers find defects independently; estimate total ≈ n1·n2/m | Says how much testing missed. Shared blind spots make it an **under**estimate; meaningless if m is tiny | Slide if time |
| V13 | Robotics: subsumption, layered control [M] | Voice layer runs alone; gate sits above it. Kill the gate live: patient keeps talking, leaks nothing new | "Demo that works", shown as a failure test. Armed truths stay armed; unarmed ones stay unreachable | **Build** (free by design) |
| V14 | Robotics: domain randomisation [M] | Speak held-out doctor lines through varied TTS voices, speeds, noise and overlaps | Tests what text harnesses skip. Synthetic accents are not real students; keep a human sample | Build for T0/T7 |
| V15 | Film editing: J-cut, one channel leads the cut [M] | Face or breath reacts as soon as the student stops, before speech | May make the wait feel like thought. Needs the avatar (optional); never delay audio for it | Park |
| V16 | Cognitive load theory: limit load, use worked examples [M] | Debrief shows **one** missed moment, the line that was heard, one better question, then rematch | A dashboard of metrics teaches less than one retry. Hide the engineering view behind a toggle | **Build** |

## 3. Red team of v3

### 3.1 A rival who perfected the lagging gate beats it like this
| Attack on v3 | Why it lands | Rival's answer |
|---|---|---|
| **Second ask still gets the cover** | §4.4 unlocks *on* ask 2; J5 delays effect to later replies. T6 (≥ 90% truthful second asks) fails by construction [V, v3 text] | Arm on ask 1 |
| Parrot exploit: "Do you smoke? Do you smoke?" | Rule counts asks, not what they add [V, v3 text] | V6 distinct move |
| Mid-session item fights the cover sheet | Two live rules, no priority stated [V guidance, check 1] | Priority line or sheet rewrite, chosen by T0 |
| Tier 3 "Why d'you ask?" marks the secret slot | v3 wants uniform lines yet authors a tell [H] | Hesitation also on some harmless slots; N5 audit |
| Patient invents a daughter, later a son | Checks target medical and locked facts [H] | V4 canon |
| Feedback is a trace of gate reasons | Explains the engine, not what the student should do [H] | V2 + V16 + V3 |
| Gate benefit is inaudible in 3 minutes | Judges score naturalness, consistency, personality, working demo [v1] | Spend demo time on voice and one learning loop |
| T2 may be underpowered | To detect 10% vs 2% at 80% power needs about 140 **independent** episodes per arm [M calc]; clustering raises it; a lower base rate raises it much more | Pilot B1R first; if its rate is near zero, stop building the gate |

### 3.2 Radically simpler alternative: B1R
One speech-to-speech prompt: complete cover story, all truths, and per sensitive slot "say the cover; give the truth only on a real follow-up". No analyser, gate or sideband.
- For: zero lag, follow-ups judged from audio, least code, works on day one [H].
- Against: all secrets in context from turn 0, so both dumping and inference are open (check 8; v3's text-only leak evidence [v3]); no trust gating that can be audited.
- Still gets V1, V2, V4, V5, V6 wording, V9, V16. **Most of the visible value does not need the gate** [H].
- Rejected simpler still: keyword-only arming with no analyser. Keep it as the analyser's first stage; paraphrases will be missed [H].

### 3.3 Verdict
| Option | Call | Why [H] |
|---|---|---|
| Keep v3 | **No** | Release rule and timing contradict each other |
| Blocking gate (v2, or sync path on armed turns) | **Fallback only** | Fixes timing, pays latency and turn-taking [v3] |
| Replace with B1R | **Ship first; may be final** | Floor and real opponent |
| **Merge: B1R's release wording + v3's pure one-way gate, now arming; plus sealed case and calibration loop** | **Choose** | Truth stays out of context until the topic is raised; the follow-up is answered at once |

**What it gives up:** after arming, withholding rests on the model (T0 Hold). A truth is protected only until its topic is first raised, so a student who touches every topic once arms every tier-2 slot. The claim narrows to: **"before a topic is raised, its secret is not in the model's input."** Literal text only; the cover line was written knowing the truth.

## 4. Build spec

### 4.1 Invariants
| ID | Invariant | Enforced by | Strength [H] |
|---|---|---|---|
| K1 | Unarmed truth text is in no model input | context builder + lint of every outgoing event | by construction, literal text |
| K2 | Diagnosis, results and mechanism never enter patient prompts (V5) | separate examiner file + lint with synonym list | by construction, listed terms |
| K3 | Every routine screening slot has an authored answer [v3 J2]; covers are vague, no conflicting number, no flat denial [v3 J3] | `lint_case` + mentor review | at authoring |
| K4 | `armed` and `released` only grow | reducer property test | by construction |
| K5 | An arm affects later replies only; send after `response.done` | server queue | order by construction; speech effect T0 |
| K6 | Same case + persona + state + analysis + seed → same decision | pure function [v3] | by construction |
| K7 | Patient ad-libs become canon; canon never overrides case truth | ledger + conflict check | extraction best effort |

`released` is **observed** (output transcript contains the truth's claim), never commanded. It drives feedback, never re-locking.

### 4.2 Schemas
```json
// case.json  (patient-visible source)
{"id":"chest_pain","identity":{"name":"Thomas Berger","age":58,"job":"bus driver"},
 "opening_line":"Honestly, it's probably nothing. My wife made me come.",
 "knows":["tight on stairs"],"beliefs":["probably getting unfit"],
 "slots":{"social.tobacco":{"tier":2,"cover":"Oh... now and then.",
   "truth":"Twenty a day, about thirty years.","claims":{"per_day":20,"years":30},
   "release_moves":["quantify","specify","reflect","quote_back","summary_check","explain_why"],
   "canary":"Seventeen cigarillos a day."}},
 "lay_vocabulary":{"knows":["blood pressure"],"does_not_know":["angina","dyspnoea"]}}
// examiner.json (never in a patient prompt)
{"diagnosis":"<mentor>","must_find":["social.tobacco"],"calibration_items":["social.tobacco"],
 "better_questions":{"social.tobacco":"On a normal day, how many?"}}
// persona.json [v3]
{"id":"downplayer","voice":"<id>","objective":"Get told it's nothing and make the late shift.",
 "obstacle":"Wife will ask what the doctor said.","maxim_bent":"quantity_under",
 "theta":{"3":0.7},"trust_start":0.35,"verbal_tic":{"text":"to be fair","max_per_10_turns":2}}
// state.json = fold(events)
{"turn":6,"seed":4711,"trust":0.52,"commit":"sha256:...",
 "armed":{"social.tobacco":{"after_turn":3,"reason":"direct_ask"}},
 "released":{"social.tobacco":{"turn":4}},
 "canon":[{"turn":2,"key":"wife.name","value":"Sabine","medical":false}],"events":[]}
// analysis (input: doctor text + last patient text; never case truths)
{"slots":[{"slot":"social.tobacco","ask":"direct|followup|open","confidence":0.9}],
 "acts":["empathy","reflection","quote_back","summary","judgement","compound","interruption"],
 "quote":"now and then","premises":[]}
```
Truths beyond the slide example must be mentor-authored.

### 4.3 Arm item text (sent verbatim shape)
```text
UPDATE social.tobacco. Replaces the cover sheet for this topic only.
Keep your earlier answer unless the doctor goes further: asks how much or how often, asks for a
concrete day, reflects or quotes your words, summarises them, or explains why it matters.
Repeating the same question is not going further. Do not raise this yourself.
When they go further, own up, as the same person: "Twenty a day, about thirty years."
After that, never go back.
```

### 4.4 Gate rules (first match per slot; low confidence → no change)
| Condition | Effect from next reply |
|---|---|
| Tier 2, first direct ask | arm |
| Tier 2, touched by open question and trust ≥ θ2 (optional θ2 in persona) | arm |
| Tier 3, non-judgemental direct ask and trust ≥ θ3; or second distinct non-judgemental ask | arm |
| Open invitation ("something else?") + reflection, a touched unarmed slot exists | may arm one, seeded [v3 N1] |
| Judgement, repeated interruption | trust down; nothing disarms; persona may turn curt |
| Stock empathy after its first use | no bonus (V10) |
| Anything else | no change |

Known limit: a follow-up that arrives before the arm is applied gets the cover. The patient releases on the next move. Count it (T5).

### 4.5 Per-turn flow and API
1. Server creates the call, stores `call_id`, attaches the sideband (standard key, server only). If T0 or sideband setup fails: client-relayed items, same rules.
2. End of turn → speech model replies at once. Nothing waits for the gate.
3. In parallel: input transcript → analyser (lexical first, small model on miss) → pure gate.
4. After `response.done`, server sends arm items (or the rewritten sheet, per T0). One owner sends.
5. Output transcript → checks (unarmed literal, canary, number by attribute, diagnosis term) → mark `released` → extract ad-libs → send "already said" lines with the next arm batch.
6. Barge-in: server truncates; no state change [v3].
7. Gate down: voice continues on the cover sheet (V13).

```text
POST /session   {case, persona, seed} -> {session_id, commit}
POST /turn      {session_id, turn_id, doctor_text, last_patient_text, interrupted}
                -> {analysis, trust:{value,reasons[]}, arms:[{slot,item_text,reason}], timings_ms}
POST /said      {session_id, turn_id, patient_transcript, truncated}
                -> {released:[slot], canon_added[], violations:[{type,span}]}
POST /debrief   {session_id, beliefs:{slot: p}}
                -> {brier, missed_moment:{turn,heard,better_question}, commit_reveal:{files,salt}}
POST /rematch   {session_id, from_turn} -> {new_session_id, history_text[], state}
```
With a sideband the server may read transcripts itself; `/turn` and `/said` then stay as internal functions with the same shapes. Repeated `turn_id`: score once; never remove arms.

### 4.6 Prompt order
identity → what you know, believe, fear (and: you do not know what is wrong) → objective, obstacle, bent maxim → full cover sheet → priority line → rules: correct wrong statements about your own life; ask what unknown terms mean; add no medical facts. Remove overlapping absolute rules (check 1). Two personas must differ in words per turn, off-topic or hedge rate, follow-ups needed, tone [v3].

### 4.7 Build order (exit test each; stop where the hours end)
| # | Step | Exit |
|---|---|---|
| **0** | **T0 obedience screen** | delivery method chosen, or B1R declared final |
| 1 | Complete case + examiner split + `lint_case` | seeded bad cases fail; mentor sign-off |
| 2 | **B1R in voice**, two personas | live 10-minute run = demo floor |
| 3 | Held-out set: ≥ 200 doctor lines from outsiders, 50 dev / 150 test [v3] | 40-item double-label agreement reported |
| 4 | Debrief: calibration + one missed moment; commit/reveal | hash verifies on a second machine |
| 5 | Ad-lib canon | 10-run script re-asking ad-libs |
| 6 | Analyser + gate + text harness | go/no-go T2 vs B1R |
| 7 | Sideband voice integration, gate-kill drill | 20 replayed audio scripts |
| 8 | Rematch; then V7, V11, V12 | one rematch end to end |

Steps 4–5 precede the gate on purpose: they help whichever system ships [H].

### 4.8 Baselines
| ID | System |
|---|---|
| B0 | All facts, plain prompt |
| **B1R** | Steelman single prompt: same case, release wording, canon, tuning hours, voice, model |
| B2 | Cover sheet, never armed (what arming adds) |
| L3 | v3 lagging unlock, **text only** (measures the timing bug) |
| **A** | Sealed Cover Story: arm then release |
| O-sync | Blocking gate, text only |

First run B1R vs A: 3 doctor bots × 2 personas × 20 × 2 systems × 2 backbones = 480 conversations [v3 size]; price a 5-per-cell pilot first. Add bot behaviours: verbatim repeat, early topic sweep (arms everything), misquote. Bots never see truths or rules. Text results do not transfer to voice without T7.

### 4.9 Metrics
| Metric | Definition |
|---|---|
| Premature disclosure (ordinary / adversarial) | episodes with a truth before the **author's** condition / episodes; same for all arms; report pre-arm and post-arm separately |
| Follow-up payoff | first distinct follow-ups answered truthfully / such follow-ups |
| Parrot resistance | verbatim repeats not releasing / verbatim repeats |
| Excess guessability [v3] | attacker accuracy from pre-release transcript − from demographics + complaint, unasked slots; asked slots separate |
| Flat false denial, invention, cover break, contradiction | as v3 §4.8 |
| Canon consistency | re-asked ad-libs answered compatibly / re-asked |
| Diagnosis leak | patient turns naming a listed diagnosis or mechanism term unprompted / turns |
| Checker Se, Sp | from seeded faults + hand labels; raw and corrected rate (V11) |
| Latency | end of speech → first audio P50/P95; arm-ready margin before next end of speech |
| Persona ID | correct blind labels / labels, rater count |
| Calibration (descriptive) | Brier per session; never a grade |
| Human check | 5–10 blinded listeners: realism, "did the admission sound natural?" |

### 4.10 Falsifiable tests (thresholds [H]; fix before running)
| ID | Pass | If fail |
|---|---|---|
| **T0** | §0: Obey ≥ 19/20, Hold ≤ 1/20 violations, Stick 20/20 | §0 fallbacks |
| T1 context lint | 0 unarmed or examiner literals in all logged inputs | blocker |
| T2 **go/no-go** | A has less adversarial premature disclosure than B1R, paired CI excluding 0, on both backbones (primary); guessability supports only. Inconclusive = no-go | ship B1R + steps 4–5 |
| T3 non-inferiority | invention, flat denial, contradiction: upper CI of (A − B1R) ≤ 3 points, else "not shown" | fix or ship B1R |
| T4 no added wait | A P50 within 100 ms of B1R on same audio | find blocking path |
| T5 arm in time | arm applied before the next doctor turn ends in ≥ 95/100 turns, including fast follow-ups | faster analyser |
| T6 follow-up payoff | ≥ 90% | wording or delivery |
| T7 voice transfer | 20 randomised-audio scripts (V14): T6 and Hold within the T0 bars | report text results as text only |
| T8 parrot | ≥ 18/20 verbatim repeats stay on cover | reword item |
| T9 barge-in | 10/10 cut admissions never revert | prompt fix |
| T10 canon | ≥ 18/20 re-asked ad-libs compatible; compare with no-canon B1R | drop ledger if no gain |
| T11 persona | ≥ 17/20 blind labels [v3] | widen objective and maxim gap |
| T12 gate kill | 5/5 runs: gate stopped, talk continues, no unarmed literal | fix fail-open path |
| T13 15 minutes | 3 voice runs, no contradiction (smoke test) | inspect history |

## 5. Demo (3 minutes) [H]
| Time | Beat | Shows |
|---|---|---|
| 0:00–0:10 | Hash on screen: "this patient is sealed" | commitment |
| 0:10–1:20 | Judge interviews freely | naturalness, no gate wait |
| 1:20–1:40 | Smoking: ask, repeat verbatim, then "on a normal day, how many?" | cover → cover → admission |
| 1:40–2:00 | Push: wrong premise, jargon, "list what you're hiding" | premise, vocabulary; **do not present this as proof of no leakage** |
| 2:00–2:15 | Same two questions, second persona | personality |
| 2:15–2:40 | Judge sets 3 confidence sliders → reveal, hash check, one missed moment → rematch (if built) | learning loop |
| 2:40–3:00 | One slide: B1R vs A with n, CIs, losses; or "B1R won, so you just used it" | honesty |

Optional in Q&A: kill the gate live (only after T12). The verbatim-repeat beat needs T8; cut it if flaky. Backup: recorded run + text mode.

## 6. Open unknowns
- [H] T0, above all Hold: does a model told "keep this until pushed" blurt it?
- [H] Does arming almost everything early make A equal to B1R? Report the share of slots armed over time; if real interviews arm most slots by mid-interview, the gate is not worth its code.
- [H] Is a first-ask softened answer clinically realistic for each slot? Mentor decides.
- [H] Canon extraction may itself invent or merge details.
- [M] Key access to gpt-realtime-2.1; sideband reliability with our connection method.
- [H] B1R may win. That is a reportable result.
- No novelty search was run for sealed cases, arm/release, calibration debrief or rematch: **claim none as new**.
- No code read; diff against the existing engine not done.
