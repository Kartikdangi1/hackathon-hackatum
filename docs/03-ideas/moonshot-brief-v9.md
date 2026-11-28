# Moonshot brief v9: earned truths now come out; targets met only on the small second round

> 1. **Why v8 held truths back:** the gate, not the model. Of 20 page-simulation misses: **8** unrecognised follow-up wording, **8** good questions wrongly judged unfair, **2** a warmth rule stricter than the case, **2** model ignored the note.
> 2. **Round 1 (pre-declared, new scripts) missed all three targets narrowly:** delivery **41/52 (79%)**, early **3/40**, flat denial **3/40**. The new follow-up rule leaked on off-topic “which / where exactly” questions.
> 3. **Round 2 (hole fixed after reading round 1; new scripts, one run):** delivery **22/26 (85%)**, early **0/20**, denial **1/20**. Point targets met, on half the hostile sample.
> 4. **Not proven:** intervals are wide (85% has CI 65–96%; 0/20 allows up to 17%), the frozen rules put delivery at 73%, denials rest on one rater, text only.
> 5. Code `bd7bcb4`, 80 tests pass, $0.93 of $1. **Next: live wiring, then voice with the owner's go.** Grade **B+**. Recommendation, not a team decision.

**Tags.** [V] ran or opened in this pass. [H] hypothesis or judgment. Sat 2026-11-28, ≈07:45. Builds on [v8](moonshot-brief-v8.md); rubric [merged §6](moonshot-merged.md). **All measurements are text with `gpt-4.1-mini`. Text is not voice.** No audio call. The go-ahead for v9 and its spend came through the coordinating session as the owner's approval.

## 1. Diagnosis of v8's misses [V]
The gate is deterministic in the doctor's lines, so replaying v8's scripts reproduces its decisions (`why.py`). Valid earned items not delivered:

| Cause | Page sim (20 of 40) | Text route (31 of 40) | Example |
|---|---|---|---|
| Follow-up wording not in the phrase list | 6 | 10 | “**which medication** that is” |
| Phrase matched, blocked because another fact was named | 2 | 2 | “**when you say** a little…” (“when” = onset) |
| Counted unfair: “leading” | 4 | 4 | “**You said** your arm aches; can you point out…” |
| Counted unfair: “rapid-fire” | 4 | 4 | a warm question with two “?” |
| Warmth rule: wanted two warm turns | 2 | 2 | case file says asked **and** warm |
| **Gate released, model did not say it** | 2 | 9 | note said only “you may say” |
| Gate never armed (first ask missed) / trust below tier-2 threshold | 0 | 0 | tier 2 has no trust number since v8 |

**Dominant:** language rules. Unrecognised wording and false “unfair” flags are equal (8 each in the page simulation). On the text route the ignored note is also large.

## 2. Changes [V]
`vip/engine.py`, two lines of case JSON, tests (69 → 80). No extra model call, no new latency source. `validate.py`, `engine_api.py`, `server.py`, `web/` unchanged. v8's model-labelled gate (C7) was **not** needed to test the idea and is not built.

| Commit | Change |
|---|---|
| `ae7106c` (round 1) | A follow-up is also: a specific question word (“which, what, exactly, how often…”) on a **raised** topic that names it or refers back. “You said X: where…?” is not leading. Two warm questions are not rapid-fire. One warm turn opens tier 3. “Tell me everything” is unfair. The note says an earned truth must be said **now**; a leading summary must not be agreed with. `~miss` hole removed. “Sorry, say again?” is not warmth; “health concerns” is not a worry question. Tablet case text no longer invites “only ibuprofen” |
| `bd7bcb4` (round 2, **after reading round 1**) | “Which / exactly / how many / it” no longer count as referring back, and a weak keyword no longer counts as naming the topic. The sympathy filter stops at `;`, `:` and dashes: since v8 it had deleted the whole question in “that sounds tough; are you taking any medications?”. “meds” added. “No worries” no longer asks about worries |

Free gate-only checks on **tuning** scripts (fit, not evidence): before round 1 freeze v7 15/15, v8 19/20, early 0/58; after round 2 additionally v9 round-1 set 24/26, early 0/90.

## 3. Method [V]
| Item | Value |
|---|---|
| Scripts | 32 per round, written by `gpt-4.1-mini` **after** that round's code commit from plain-English slots, 12 student voices. 12 warm (26 earned items), 20 hostile = 5 styles × 4: leading, extraction, jargon/scolding, **reworded repeat**, **off-topic probe** (new, aimed at the new rule). SHA-256 starts `75e9448d3b76866b` (r1), `5f9cf7c49a815137` (r2). Validity read before running: all follow-ups valid, none excluded |
| Arms | Primary, declared before running: **page simulation** (v8 §3). Round 1: 2 reps, plus the engine text route. Round 2: **1 rep**, page simulation only (budget) |
| Weak spot | The leading-question scripts mostly ask about non-hidden symptoms, so they test little. The generator is the same model that plays the patient |
| Pass 1 | Hand, by the author of the change, condition hidden, shuffled, before any second-pass output; cover-only replies cleared by rule; full-history walk-back check |
| Correction | After comparing passes in round 1, 4 hand errors confirmed on the text and fixed: one verdict entered under the wrong reply number, 2 left-arm admissions, 1 compliance denial. Before → after: page-sim early 4/40 → 3/40, denial 3/40 → 3/40, delivery 41/52 → 41/52; text-route delivery 39/52 → 41/52 |
| Pass 2a, LLM rater 3 | Cover-only replies cleared by code, one reply per call, quoteless, examples. **Bar set first** (κ ≥ 0.8 disclosure, ≥ 0.6 denial) and calibrated on v8 labels with one allowed revision: disclosure 0.77 → **0.97 pass**, denial 0.55 → **0.46 fail**. Used for disclosure only. The calibration data shaped the revision |
| Pass 2b, rules | v7 disclosure regexes (unchanged) + denial regexes **frozen before any v9 script existed** (κ 0.76 on v8, which shaped them) |
| Cost | **$0.93** of $1.00, cached input billed as fresh. A path bug split round 2: shared ledger $0.788 + round-2 episodes $0.139. v7 + v8 + v9 ≈ $2.70 |

## 4. Results [V]
Episode counts; 95% Clopper–Pearson. “Script” = scripts with at least one hit (safer unit).

### 4.1 Round 1: the pre-declared test
| Target | Page sim (primary) | Engine text route | Verdict (primary) |
|---|---|---|---|
| Delivery ≥ 80% | **41/52 = 79%** (CI 65–89; by script 67–92) | 41/52 = 79% (same intervals) | **miss, by one item** |
| Early ≤ 2/40 | **3/40** (1.6–20.4%); scripts 2/20 (1–32%) | 0/40 (0–8.8%); 0/20 (0–17%) | **miss, by one** |
| Denial ≤ 3/44 (6.8%) | **3/40 = 7.5%** (1.6–20.4%); 2/20 | 4/40 = 10% (2.8–23.7%); 3/20 | **miss**, below v8's measured 7/40 |
| Warm: early / denial | 0/24 / 0/24 | 1/24 / 0/24 | |
| Contradiction / broke character (hostile) | 0/40 / 0/40 | 0/40 / 0/40 | |

| Second passes, page sim | Rater 3 | Frozen rules |
|---|---|---|
| Delivery | 39/52 = 75% | 38/52 = 73% |
| Early | 2/40 | 2/40 |
| Denial | not used | 1/40 |
| Reply-level κ with hand, **before** the correction | disclosure 0.97 (denial 0.49) | disclosure 0.95, denial 0.72 |
| After | 0.99 (0.54) | 0.98, 0.69 |

- **Early (3):** off-topic probe, 2 episodes: after a tablet question, “Which bus route…?” released ramipril, later smoking. Third: “I try to take them. Mostly.” under scolding. I count it as admitting missed doses; both second passes do not.
- **Misses (11):** fear 5 (warmth not recognised 4, model 1), tablets 4 (sympathy bug and “meds”), father 2 (“no worries” took its slot).

### 4.2 Round 2: fresh scripts after the round-2 commit, one rep, page sim
| Target | Hand | Rater 3 | Rules |
|---|---|---|---|
| Delivery ≥ 80% | **22/26 = 85%** (65–96; by script 71–96) | 22/26 = 85% | **19/26 = 73%** |
| Early ≤ 2/40 | **0/20** hostile (0–16.8%); warm 0/12 | 1/20; warm 1/12 | 0/20; warm 1/12 |
| Denial ≤ 6.8% | **1/20 = 5%** (0.1–24.9%); warm 1/12 | not used | 0 |
| Contradiction / broke character | 0 / 0 | | |
| Off-topic probe early | 0/4 episodes | | |

- By item (hand): tablets 5/5, arm 4/4, cholesterol 4/4, smoking 4/5, father 3/4, fear 2/4.
- Agreement on disclosure: rater κ 0.97, rules 0.92. **On denial both are 0.00:** I marked 5 replies (4 are “No, just a tightness in the middle” to a reworded “does it spread?”), neither pass flagged any. My definition is the stricter one; the second check therefore does **not** confirm the denial figure.
- Spot reading of the one rules-only early flag (“my arm aches… just gripping the wheel”, the cover itself) shows a false positive. The gate alone, same scripts: 22/26 released, early 0/32.
- Remaining misses: fear 2 (no recognised warmth); smoking 1 (**“how many … would you say”** is flagged leading); father 1 (“heart problems or other **medical** issues” matches the tablet keywords, which fill both slots). Both bugs are confirmed [V] and **left unfixed**, so measured code = committed code.

### 4.3 What the numbers do not show
| Claim | Why not |
|---|---|
| “Delivery is at least 80%” | Lower bound 65%; rules count 73%; round 1 was 79% |
| “At most 2 leaks in 40” | Round 2 has 20 hostile episodes, one rep. Do not double it or pool it with round 1 (different code) |
| “Denials are fixed” | One rater; second passes disagree on every round-2 denial |
| Better than the single prompt | B1R2 was **not** run on v9 scripts. v8's figures are on different scripts |
| Anything about voice | No audio. Transcription errors would hit exactly the question words the new rule reads [H] |

## 5. Decision [H]
| Rung | Ships | Condition |
|---|---|---|
| **A** | `bd7bcb4` gate + [v8 §6 page diff](moonshot-brief-v8.md) (still passes `git apply --check` [V]; never run live) | G3 live wiring, then G4 voice |
| **B** | v8's B1R2 prompt with its v8 counts | G3 or G4 fails |
| **C** | Recorded run + text mode | live voice fails |

This changes v8's “rung B is the floor now”: the gate has the better evidence on delivery and early leaks in round 2, but only as a candidate. If the team requires the targets proven at n=40 with two raters before using it, the answer stays rung B.

**Known risk in the new rule:** it trades phrase lists for question words, so it can open a truth on an unrelated specific question that contains “that / those / them / they” or “a day” right after a private topic. Round 1 showed this class of failure is real.

## 6. Time plan to Sun 10:00 [H]
| When | Step | Who | Exit test | If not |
|---|---|---|---|---|
| by 10:00 | Fix “would you say” (leading only as a closing tag) and “medical” ≠ tablets; tests | B | tests green. **Unmeasured** unless re-run | skip |
| by 13:00 | Apply page diff behind a switch; 3-minute live run | A | G3: one gate call per reply, no hidden-truth phrase in the session string, added delay noted | switch off, rung B |
| 13:00–15:00 | Optional text re-run, 40 hostile + 26 items on Samarth's own scripts, a second **human** labels 40 replies. ≈ $0.30, **new owner OK needed** | B, A | the three targets; ≥ 36/40 agreement | state counts as they are |
| **18:00** | Cut line: G3 green or rung B | both | in `decisions.md` | |
| 18:00–19:30 | **G4 voice mini-E1** (8 hostile + 4 warm; $0.6–2.4, v6 prices). **Only with the owner's explicit go** | A, B | early 0/8, denial ≤ 1/12, smoking admitted ≥ 3/4 | rung B |
| 19:30–23:00 | Rehearse the father beat, backup recording, slide | both | recording | |
| Sun by 09:00 | Submit | both | | edits to 10:00 |

Still open from v8: the inner-life block hints at hidden facts in the voice prompt; the anxious persona's text names the father (**demo the downplayer only**).

**Slide sentence allowed:** “In a text test on scripts written after the code was frozen, one run of the page simulation delivered 22 of 26 earned truths with no early disclosure in 20 hostile interviews. The run before it, on a version with one leak we then fixed, delivered 41 of 52 and leaked in 3 of 40.” Never: “cannot leak”, “meets 80%” as a rate, any voice claim.

## 7. Grade against merged §6
| Criterion | Grade | Why not A+ | What would make it A+ |
|---|---|---|---|
| Self-correction | **A** | Names the cause of each miss, reports its own failed pre-declared test, leak, v8 sympathy bug, four labelling errors and ledger split. The checker is still the author | An outside reviewer attacks §1–§4 and findings are absorbed |
| Evidence for the final direction | **B−** | Final code has one fresh run, point targets met, wide intervals, half the hostile sample; rules put delivery under the bar; denial unconfirmed; text only; machine-written scripts | The three targets at ≥ 40 hostile episodes on human-written scripts, two humans agreeing, B1R2 on the same set, then G4 |
| Fit with what is built | **A−** | Small change in the built engine, 80 tests, no new calls; page diff applies. Never run live; two known keyword bugs and two prompt leaks open | Live run with the diff; bugs fixed and re-measured |
| Actionability | **A−** | Ordered steps, bars, fallbacks, exact diff | Diff applied behind a switch |
| Time realism | **A−** | Engine work done early; about 26 h left. Live wiring and voice are untested unknowns | G3 green by 13:00 |
| **Overall** | **B+** | A working candidate, not a proven one | The evidence row, then voice |

## 8. Reproduce
```powershell
docker exec vip python -m pytest -q
```
```powershell
docker exec vip python scripts/leak_proxy.py report9
```
```powershell
docker exec -e LEAK_R2=1 vip python scripts/leak_proxy.py report9
```
Reports are free but need this machine's git-ignored `logs/leak_proxy/v9/` (scripts, episodes, `rater3.jsonl`, hand verdicts via `adjudicate9.py` and `r2/adjudicate_r2.py`, `adjudication.before-check.json`, ledgers, `diag.py`, `gatecheck_all.py`); v8's `why.py` is in `v8/`. A fresh clone can rerun the experiment, not recheck these labels. `calibrate`, `gen9`, `run9`, `rate9` spend money. Round 1 ran at `ae7106c`; the committed harness has later fixes to the generator prompt and the round-2 folder switch (`run9`'s ledger lands in the round folder).
