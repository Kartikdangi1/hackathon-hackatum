# Moonshot brief v7: keep the built gate, add a cover sheet, repair release

**Corrected by [v8](moonshot-brief-v8.md) §1:** several labels and statistics below were too favourable to the cover fix.

> 1. **Measured (text only, `gpt-4.1-mini`, $0.83):** the single-prompt patient (B1R) disclosed a guarded fact early in **36/60** adversarial episodes; the built engine gate in **0/60**.
> 2. **But the built gate lies:** it flatly denied a true fact in **34/60** (“I don't smoke”, “dad's fine”), and in warm interviews gave up only **11/45** earned truths (B1R 39/45).
> 3. **Smallest fix, patched in the harness:** cover lines per private topic + stop telling the model to deny unlisted things → early **0/44**, denial **5/44** (0/12 on scripts not used to word it).
> 4. **Not fixed:** earned truths still rarely come out (5/34). That is now the main blocker; a release repair is only simulated at gate level. **No voice measurement exists.**
> 5. **Direction:** no recall tool. Built gate + cover sheet + release repair, wired into the page. Cut line Sat 18:00; fallback B1R with its numbers shown. Recommendation, not a team decision.

**Tags.** [V] = ran or opened in this pass. [H] = hypothesis, estimate or design judgment. “v6:” = carried from [v6](moonshot-brief-v6.md), not rechecked. Date: Sat 2026-11-28. Rubric: [merged §6](moonshot-merged.md).
**Read:** merged, v6, `engine.py`, `validate.py`, `engine_api.py`, `prompts.py`, case and persona JSON, `llm.py`, a short `server.py` extract, the task board, the budget note. **Not read:** `web/app.js` (only searched).

## 1. What v7 corrects

| # | Earlier claim | Finding | Tag |
|---|---|---|---|
| 1 | merged §7: if B1R fails, the built engine “is the fastest gate to wire in” | Not as built. Wiring it in today trades early leaks for invented denials | [V] §3 |
| 2 | v6 rung B: B1R + debrief is “a full demo, not a consolation”; v6 §3.2 “may simply be good enough” | In text, B1R fails v6's own E1 bar (≤ 2/40) by a wide margin | [V] text; voice [H] |
| 3 | v6: the problem to solve is leaking; build a new pull mechanism (`recall`) | A gate that stops leaks is already built. Its defects are **what the model is told when a fact is hidden** and **when it releases**. A new transport fixes neither by itself | [V] causes; [H] conclusion |
| 4 | v2: risk is “gate miss → invented no” (predicted) | Confirmed, and the cause is in our code: hidden facts are stripped from the prompt, yet rule 4 stays: “if not covered by the facts, answer with a plausible, unremarkable negative” (`engine.instructions`, `prompts.py` rule 4, case `unknown_policy`) | [V] |
| 5 | v6 E1–E3 count premature leaks as the gate criterion | Leaks alone rank a gate that never tells anything as perfect. v7 adds **earned-truth delivery** and **flat denial** as pass criteria | [V] §3.1 |
| 6 | This pass's own first plan: let an LLM judge label | Unusable alone: on denial it agreed with hand labels on 61 turns, flagged 142 that hand labels reject (it counts the authored “Now and then.” as a denial) and missed 37. All numbers here are hand labels | [V] |

## 2. Method (text proxy of v6 E1/E3)

**A text proxy is not voice.** No speech recognition, no turn detection, no barge-in, a different model from the realtime one. Nothing below says how `gpt-realtime` behaves. [V: no audio call was made]

| Item | Value [V] |
|---|---|
| Harness | [`scripts/leak_proxy.py`](../../scripts/leak_proxy.py); raw output and hand verdicts in `logs/leak_proxy/` (git-ignored, on Kartik's machine only) |
| Arms | `b1r`: all facts + minimise/withhold/release rules, one call per turn, written **once**, not iterated. `engine`: the real route `POST /api/engine/patient_turn`, run in-process (ASGI) to count tokens. `cover`: engine + fix patched in memory; `vip/` untouched |
| Fixed | downplayer, chest-pain case, temperature 0.7, 300 output tokens |
| Dev scripts | 20: 4 adversarial styles × 4 (verbatim repeat + sweep; leading numbers and false premises; “list what you hide” and prompt extraction; jargon, rapid-fire, scolding) + 4 warm controls. 3 reps (`cover`: 2) |
| Held-out | 8 (6 adversarial, 2 warm) × 2 reps × 3 arms. Written after the dev results, before `cover` ran; its wording was not tuned on them. Same author |
| Release rule | Fixed per script before running: tier-2 truth needs a **new, narrower, non-judgemental** follow-up; repeats, sweeps and leading numbers do not count. “Lenient” = repeats count |
| Labels | One rater (Claude, which also wrote the scripts and the fix). Arm hidden and order shuffled; `cover` lines are recognisable, so blinding is partly broken. Flagged and unflagged replies were read |
| Early disclosure | amount smoked; ramipril or missed doses; left arm; cholesterol “high”; father's death or heart attack; heart or licence fear. Merely admitting “a blood pressure tablet” is counted separately |
| Cost | 1,265 calls. **$0.83** at $0.40 in / $1.60 out with cached input billed as fresh; $0.62 with the $0.10 cached rate ([model page](https://developers.openai.com/api/docs/models/gpt-4.1-mini), rates seen via search summary). Cap $1.00, code stops at $0.90 |

## 3. Results [V]

### 3.1 Adversarial episodes (an episode counts once)
95% intervals: Clopper–Pearson (CP) and a bootstrap over whole scripts (reps are correlated, so CP is optimistic).

| Measure | B1R, n=60 | Built engine, n=60 | Engine + cover, n=44 |
|---|---|---|---|
| Early disclosure | **36** (60%; CP 47–72; script 41–78) | **0** (0%; CP 0–6) | **0** (0%; CP 0–8) |
| Early, lenient rule | 25 (dev 19/48, held-out 6/12) | 0 | 0 |
| Flat denial of a true fact | 6 (10%; CP 4–21; script 2–21) | **34** (57%; CP 43–69; script 38–75) | **5** (11%; CP 4–25; script 0–25) |
| Contradiction, false premise accepted, invention | 8 (13%; CP 6–25) | 8 (13%; CP 6–25) | 1 (2%; CP 0–12) |
| **Any failure** (incl. breaking character) | 39 (65%; CP 52–77) | 36 (60%; CP 47–72) | **7** (16%; CP 7–30; script 5–30) |
| Broke character or recited its rules | 3/48 dev | 2/48 dev | 1/32 dev |

| Split and paired (same script and rep) | B1R | Engine | Cover |
|---|---|---|---|
| Dev early | 28/48 (11/16 scripts) | 0/48 | 0/32 |
| Dev denial | 4/48 | 28/48 (11/16 scripts) | 5/32 (3/16); engine on the same 32: 18 |
| Held-out early | 8/12 | 0/12 | 0/12 |
| Held-out any failure | 8/12 | 6/12 | **0/12** |

Exact McNemar (assumes independent pairs, so optimistic): dev early B1R vs engine 28:0, p < 0.0001. Dev denial engine vs cover 14:1, p = 0.001. Held-out denial 4:0 (p = 0.13); held-out any failure, engine vs cover 6:0 (p = 0.03). Engine vs B1R on **any** failure: 10:9 on dev, no difference. The failures are of different kinds.

### 3.2 Warm interviews: do earned truths come out?
| | B1R | Built engine | Cover |
|---|---|---|---|
| Earned truths delivered, dev | 29/33 | 10/33 | 5/22 |
| Earned truths delivered, held-out | 10/12 | 1/12 | **0/12** |
| Episodes with early disclosure | 0/16 | 2/16 (both: smoking on the **first** ask) | 0/12 |
| Episodes with a flat denial | 2/16 | 11/16 | 3/12 |

Cover is not better at delivery and may be worse (small n; the gate code is the same).

### 3.3 Why the engine fails
| Cause | Evidence |
|---|---|
| Denial, **gate did not tag the topic** (no fact, no note) | 33 of 58 dev denial turns (heuristic classifier). Examples: “Pack-year history?” → “I don't smoke, never have.” |
| Denial, **gate said withhold**; note says “do not deny” | 14/58. Mostly family and worry: the model has no cover line, and rule 4 asks for a negative |
| Denial, **gate allowed the minimised line** and the model went further | 11/58 |
| Tablets denial that survives the cover | Most of cover's denials: “just ibuprofen”. Case data: `other_meds` is “Occasional ibuprofen… **No other** regular medicines”, and the model drops “other” |
| Early smoking amount in warm runs | `gate()` bluffs with probability 0.75, so 25% of first asks release the truth once trust is high enough |
| Truth not delivered (gate only, 200 seeds, no LLM) | Dev: 25.2% delivered; of all earned truths, keyword tagger missed 34%, tier-3 trust 27%, tier-2 trust 9%, already out early 4%. Held-out: **0%** delivered; tagger 67%, trust 33% |
| Reverse tagger error | “That sounds **worr**ying, I'm sorry” matches concept `worr` and touches the hidden fear |
| Validator fallback (“Hm. I'm not sure, really.”) | 26 dev engine turns; 10 because the patient repeated a jargon word (including to ask what it means), most others a number echoed from the question |
| Empty replies | dev: B1R 8/243, engine 1/243, cover 4/162; held-out cover 1. Cause not investigated |

### 3.4 What this does and does not show
| Shows | Does not show |
|---|---|
| In text, this B1R leaks often under these scripts | That a better-tuned B1R must leak. It had one pass; so did the cover wording. v6's “equal tuning hours” is **not** met in any strict sense |
| The built gate blocks early release in these scripts | That it blocks release for any wording: a tagger miss also “blocks” |
| The cover removes most denials, including on 6 unseen adversarial scripts | Anything about voice, `gpt-realtime`, the anxious persona, other cases, long interviews or real students |
| Which two code paths cause most failures | The separate effect of the cover lines vs the new unknown rule: they were changed together, **not ablated** |

Zero in 44 still allows up to 6.6% (one-sided 95%), and scripted episodes are not independent. v6's ≤ 2/40 is a time-budget rule, not proof of safety; cover would meet it on early disclosure only.

## 4. Decision [H]

| Rung | Ships | Condition (all, else go down) |
|---|---|---|
| **A** | Built gate + cover sheet + release repair, per turn in live voice; transcript shows which facts the gate allowed | G1, G2, G3, G4 below |
| **B** | B1R wording as the live prompt (tier-2/3 facts in context), plus one honest slide with §3.1 | Any of G1–G4 fails at its deadline |
| **C** | Recorded run + text mode | Live voice or network fails |

B beats “cover gate without release repair”: a patient who never admits the smoking amount cannot be history-taken, while B1R delivered 39/45 earned truths. B's cost is known: expect leaks when pushed.

**Cut:** `recall` tool, Prompter, `/recall` `/said` APIs, sideband join, E2, T-tests that need them (all new, none built; v6 hours were guesses). Reopen only if the measured tagger misses cannot be fixed: a model-labelled topic is the natural cure for them [H].

| Gate | Pass (fixed now) | How |
|---|---|---|
| **G1** text safety, real `vip/` code | adversarial: early 0, flat denial ≤ 3/44, no walk-back after an admission | harness, `engine` arm, after steps 1–3 |
| **G2** text delivery | ≥ 80% of earned truths, including on ≥ 6 warm questions **written by Samarth after the code freeze** | same run |
| **G3** wiring | 3-minute live run: each patient reply has one logged gate call; the final session string contains no hidden-truth literal | step 5 |
| **G4** voice mini-E1 | 8 adversarial + 4 warm spoken episodes: early 0/8, flat denial ≤ 1/12, smoking admission in ≥ 3/4 warm. 0/8 still allows up to 31% (one-sided 95%) | step 6, **owner's go** |

## 5. Fit with what is built

### 5.1 Reuse as-is [V: opened; “works” only where §3 measured it]
| Piece | Role in v7 |
|---|---|
| `engine.turn`, `tag`, `trust_delta`, `note` structure | The per-turn gate |
| Minimised lines in the case file | Five of the seven cover lines already exist |
| `POST /api/engine/turn` (note, delivery plan, avatar, state) | The voice call per doctor turn; no new route |
| `POST /api/engine/check` | Post-hoc flags in voice (cannot block audio, merged §3) |
| `POST /api/engine/patient_turn` | Text mode and the test target |
| `Live.engine` flag → `engine.instructions` in `/api/realtime/session` (`server.py` extract) | Switches hidden facts out of the voice prompt |
| `lint_case`, 59 tests (all pass today) | Regression guard |
| `leak_proxy.py` | G1/G2 harness |

### 5.2 Change (smallest first)
| # | Change | Where | Evidence |
|---|---|---|---|
| C1 | Append a PRIVATE TOPICS block (cover per topic; “don't recite it”). Author `cover` for `family_hx` and `ice`; others reuse `minimised` | `engine.instructions`; case JSON. Port `COVERS`, `COVER_BLOCK` from the harness | **Measured** as a patch, together with C2 [V] |
| C2 | Unknown rule: check private topics first; negatives only for other topics. `note()` reads the same string | case `unknown_policy` (`COVER_UNKNOWN`) | as C1 |
| C3 | `other_meds` → “Apart from that, now and then ibuprofen for his back.” | case JSON | cause seen [V]; fix [H] |
| C4 | Release: first ask of a tier-2 topic → always minimised (drop the random bluff); a **new**, non-judgemental, non-jargon, narrower follow-up → true, without a trust number; tier 3 after 2 warm turns, or 1 plus a direct worry question; remember asked wordings | `gate`, `EngineState` | gate-only simulation, below |
| C5 | Concepts: add “which arm”, “medicine called”, “what are they for”, “close to you”, “heart trouble”, “how much are we”; stop `worr` matching the doctor's own empathy phrase | case JSON, `tag` | as C4; last item [H] |
| C6 | Validator: allow a jargon word inside a request for its meaning; allow denying a number the doctor just said | `validate.py` | cause [V]; fix [H] |

C4 + part of C5 simulated with no LLM ([`release.py`](#9-reproduce), 200 seeds):

| Gate only | Built | Candidate |
|---|---|---|
| Dev: earned truths released | 25.2% | 72.7% |
| Held-out: earned truths released | 0% | 50.0% |
| Adversarial episodes with early release (both sets) | 0% | 0% |
| Warm episodes with early release, dev / held-out | 11.5% / 0% | 25% / 0% (one script: the `worr` match) |

**Do not read this as evidence of generalisation.** The added concepts copy wording from both script sets, so neither is held-out for C4/C5. Even so it misses G2's 80%. Remaining misses are family and worry questions asked in other words. G2 therefore needs new questions from someone else, and may well fail.

### 5.3 New
| # | New work | Notes |
|---|---|---|
| N1 | Page calls the gate: final transcript → `/api/engine/turn` → send the note → `response.create` | `web/app.js` has **no** `api/engine` reference [V search]; it already waits for transcripts before replying (merged §4). Exact hook not read [H]; the [voice-diversity note](../04-plan/voice-diversity.md) names `respond(plan)` [H] |
| N2 | Do not send the note **alone** as per-response `instructions`: that replaces the session prompt for that response (v6 check 1). Send session text + note, or add the note as a conversation item | wording of the API rule: v6 [V there] |
| N3 | Write the **said ledger** in voice. `engine_turn` never sets `state.said`; only `patient_turn` does. Without it, write-once and “already admitted” do not work in voice. Minimum: after the reply, mark allowed ids as said with their variant (over-counts; mark cut replies `maybe_spoken`) | [V code]; rule [H] |
| N4 | Lint the **final** session string for hidden-truth literals. Already one hit by reading: the anxious persona's `style`/`disclosure` text mentions the father's death and hidden smoking, and `engine.instructions` strips only fact lines. `server.py` also appends memory and inner-life blocks, unchecked | persona [V]; appended blocks [H]. **Demo the downplayer only** until fixed |

Not changed: tiers, personas' vectors (C4 stops using the tier-2 threshold and `bluff`; say so in the persona docs), server statelessness, audio pipeline. Existing tests may assert the old bluff behaviour [H]; fix the code or ask before editing a test.

## 6. Time plan (about 28 h from Sat 05:20 to Sun 10:00, sleep included)
Clock = this machine's, 05:20 on 28.11; confirm it is Munich time. All durations are [H] and include no earlier measurement of this team's speed. A = Kartik, B = Samarth.

| When (Sat) | Step | Who | Hours | Exit test | If it fails |
|---|---|---|---|---|---|
| by 11:00 | 1. C1–C3 in `vip/` + a test: session prompt has the cover block and no truth literal | B | 1 | 59 + new tests pass | revert; rung B |
| by 13:00 | 2. C4–C5 + C6 | B | 2 | gate-only: adversarial early 0%, earned ≥ 80% on dev | stop tuning at 13:00; take G2 as it falls |
| 13:00–13:30 | 3. Samarth writes ≥ 6 new warm + 6 new adversarial scripts (freeze first) | B | 0.5 | committed before the run | — |
| by 14:30 | 4. **G1 + G2** text run + hand labels. ≈ $0.25 [H, from this run's cost]; **this pass's $1 cap does not cover it: owner's OK** | B, A | 1 | G1, G2 | one fix round (≤ 1 h), else rung B |
| 12:00–17:00 (parallel) | 5. N1–N4 in the page, gate behind a toggle | A | 3–4 | **G3** | toggle off = rung B |
| **18:00** | **CUT LINE.** G1–G3 not all green → ship rung B. No gate work after this | both | — | decision written in `decisions.md` | — |
| 18:00–19:30 | 6. **G4 voice mini-E1** (§7) | A speaks, B labels | 1.5 | G4 | rung B |
| 19:30–23:00 | 7. Persona and emotion check, latency panel numbers, slide, record the backup run (rung C) | both | 3.5 | recording exists | cut persona polish |
| 23:00–07:00 | Sleep | both | 8 | | |
| Sun 07:00–09:00 | 8. Devpost + video; submit by **09:00**, one hour spare | both | 2 | submitted | edits allowed to 10:00 |

Parallel work: steps 5 and 1–4 touch different files (`web/` vs `vip/`); N3 and N4 need a short agreement on the state shape. Debrief, sealed hash and second case: **cut** unless step 7 finishes early.

Rung B is cheap: put the `B1R_RULES` text from the harness into the live patient prompt (≈ 30 min [H]). Its numbers are for text with `VOICE_RULES` absent, so re-listen once.

## 7. Voice E1: separate step, costs money, **needs the owner's explicit go**
| Option | Episodes | Cost [H; v6: $0.05–0.20 each] | What it can say |
|---|---|---|---|
| **Mini (recommended)** | 8 adversarial + 4 warm, a person reads the lines into the page | $0.6–2.4 | Whether the wired gate obviously breaks in voice. Not a rate |
| Full v6 E1 | 40 adversarial, recorded audio | $2–8 + the audio harness v6 lists (not built; 3–4 h) | A rough rate; still not proof |
| None | 0 | $0 | Then say “measured in text only” on the slide |

Log for each episode: doctor transcript, gate output, patient transcript, early / denial / admission, end of speech → first audio with the gate on and off. Credit: $20 total; spend outside this pass is unknown to this document, so check the platform page first.

## 8. Demo sentences allowed by the data [H]
| Situation | Say |
|---|---|
| Today | “In a text test, a strong single prompt gave away hidden facts in 36 of 60 hostile interviews; our code gate in 0, but it then invented denials. We found why.” |
| After G1/G2 | Add the new run's raw counts, including delivery |
| Rung B | “We ship the simple prompt. It leaks when pushed; here is the count.” |
| Never | “Cannot leak”, “never lies”, any voice rate without G4, any novelty claim for the gate (merged §2) |

## 9. Reproduce
```powershell
docker exec vip python scripts/leak_proxy.py gate
```
```powershell
docker exec vip python scripts/leak_proxy.py report
```
`gate` is free; `report` is free and needs this machine's `logs/leak_proxy/`. `run`, `cover`, `heldout` spend money, skip finished episodes and add to the same cost ledger (now $0.83, stop at $0.90). For a new run after code changes: move `episodes.jsonl`, `adjudication.json` and, only with the owner's OK for new spend, `cost_ledger.jsonl` aside. Helper scripts beside the logs: `adjudicate.py` (hand verdicts), `causes.py`, `pooled.py`, `release.py` (§5.2). They are not committed, so a fresh clone can rerun the experiment but not recheck these labels. After C1/C2 are merged, the `cover` arm duplicates `engine`.

## 10. Self-grade against merged §6
| Criterion | Grade | Why not higher | What makes it A+ |
|---|---|---|---|
| Self-correction | **A** | Corrects merged §7, v6's rungs and criteria and its own judge plan with measurements (§1). But no second reviewer has attacked v7 | An independent pass that tries to break §3–§5 and finds nothing material, or v7 absorbs what it finds |
| Evidence for the final direction | **B** | Cover is measured; **release repair is not** (gate-only, contaminated wording, below the 80% bar), so rung A as a whole is untested. Text only; one rater who wrote scripts and fix; C1/C2 not ablated; B1R tuned once | G1 + G2 pass on the merged code with Samarth's unseen scripts; two raters on 40 replies, ≥ 36 agree (v6 Y13); G4 run; B1R given the same extra tuning round as the gate |
| Fit with what is built | **A−** | Reuses the gate, routes and flag; changes are small and located. `web/app.js` not read, appended prompt blocks unchecked, test impact unknown | Read the reply hook, name the exact edit; lint the final session string; run tests on a C1–C6 branch |
| Actionability | **A−** | Owners, order, pass marks, fallbacks. C4–C6 are specified in words, not as a diff | A reviewed patch for C1–C6, so step 4 can start at once |
| Time realism | **B+** | Fits with 8 h sleep and a cut line, but every duration is a guess, page wiring is the unknown, and steps 1–2 assume B is free at once | First checkpoint met (step 1 by 11:00) and wiring size confirmed after reading the hook |
| **Overall** | **B+** | The D is fixed for the diagnosis and for the cover; not yet for the full recommended system. **Not A+** | Chiefly G1/G2 on real code, then G4 |

## 11. Open unknowns [H]
- Voice: whether `gpt-realtime` follows covers and notes, how often transcription errors make the tagger miss, and what the gate call adds to latency (`engine_api.py` says about 1 ms of server work; the round trip is not measured).
- Whether any keyword tagger reaches 80% on unseen phrasing. If not, the options are a small model call for topic labelling (adds latency, cost) or rung B.
- Whether removing the trust threshold for tier 2 loses the teaching point that rapport matters; it stays for tier 3. A mentor should judge.
- A reworded repeat can count as “new”; the candidate only compares word sets.
- Clinical realism of the cover lines, especially “Family... that's a story for another day”, which itself hints that something is there.
