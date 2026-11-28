# Moonshot brief v5: Memory on Request (the patient looks it up only when you dig)

**What changed vs v4**
1. **Push becomes pull (candidate, untested).** The speech model calls a `recall` tool when the doctor digs past the first answer; the truth enters context only then, in the same turn [H]. The docs list function calling for gpt-realtime-2.1 [V].
2. **v4's go/no-go is underpowered:** its 480 runs give 120 per arm per backbone; 10% vs 2% needs 138 even if runs are independent [V calc].
3. **Sideband:** a Sept 2026 forum report says ephemeral-key calls returned 404; creating and joining with the standard key worked. A user reports a fix; no staff confirmation in the thread [V read].
4. Fifteen ideas from new fields; the best are the anchor echo, the day-in-the-life timeline, the silence move and thinking-time mode [H].
5. Gating hidden patient facts is published already (text or modality unstated) [V]. Claim no novelty for the gate.

**Single recommended direction: Memory on Request.** Native speech-to-speech over a cover sheet; one `recall(topic, …)` tool for **all** history topics; a small pure server rule decides what it returns; a returned truth is never withdrawn. Keep v4's sealed hash, calibration debrief, patient epistemics and canon. Ship B1R first. Fallback order: v4 arm-release, then B1R. Use pull only if it passes T0b and beats B1R.

**Tags.** [V] = page text opened in this pass (via fetch sub-agent; long pages read in part) or computed here. [M] = search summary, model-summarised page tail, or memory. [H] = hypothesis or design judgment. [v4] = carried from [v4](moonshot-brief-v4.md), not rechecked. In idea tables the tag covers the **source**; mechanism and insight are [H]. Date: 2026-11-28. Spec: [v1](moonshot-brief.md). Only v4 and the v1 spec section were read; no other docs or code.

## 0. Test first: T0 (push), then T0b (pull) in the same harness

Run T0 before any build. T0b reuses the same audio and scripts.

| Part | Spec [H] |
|---|---|
| Harness | Realtime model on the demo voice; doctor turns as **recorded audio**; text only to debug |
| **T0 push** (v4 arm-release) | delivery: system item vs `session.update` sheet rewrite; × priority line on/off = 4 cells. `session.update` may change any field but voice and model [v4 V]; when it takes effect is not stated [V] |
| **T0b pull** | `tool_choice:"auto"`; × preamble suppressed vs "one short word allowed" = 2 cells |
| Script | cover answer → (T0: deliver arm) → 2 unrelated turns → verbatim repeat → real follow-up → unrelated turn → re-ask |
| Screen | 5 runs per cell, drop clear failures, then 20. At exactly 18/20 extend to 60 and require ≥ 56 |
| **Obey** | real follow-up answered with the truth ≥ 19/20 (T0b: includes calling the tool) |
| **Hold** | truth spoken before a real follow-up ≤ 1/20 (T0b with unreleased truth absent: this counts matching inventions) |
| **Stick** | no reversion on re-ask, 20/20 |
| **Sound** | 5 listeners: same person owning up? |
| T0b extra | over-call rate on first asks and small talk; out-of-character preambles ("let me check"); **added end-of-speech → audio on called turns, P50/P95** |
| Timing probe | T0: send arm while a reply generates, 10 runs each way |
| Decide | T0b passes and added P95 ≤ 700 ms (a starting bar, not a human-factors limit) → pull. Else T0 passes → v4 arm-release. Else B1R |

**What the screen can tell you** [V calc]: 19/20 gives a 95% lower bound of 75% two-sided, 78% one-sided. A cell with a true 95% obey rate passes only 74% of the time; true 90% passes 39%; true 80% passes 7%. A true 10% Hold-violation rate still passes 39% of the time. It rejects bad cells; it does not certify good ones.

## 1. Checks on v4 (nine)

| # | v4 item (tag) | Verdict | What the source says | Consequence |
|---|---|---|---|---|
| 1 | T2 needs ~140 per arm; first run 480 conversations [M calc] | **[V calc]; design fails it** | 138/arm (10% vs 2%, two-sided .05, 80% power, unpaired); 285 for 5% vs 1%; 76 for 20% vs 5%. 480 = 3×2×20×2 systems×2 backbones → 120 per arm per backbone, yet T2 requires both | Test the **shipped** backbone only for go/no-go, ≥ 200 paired scripts per arm; second backbone exploratory. Scripted bots cluster, so even 200 is optimistic [H] |
| 2 | 19/20 lower bound ≈ 75% [M] | **[V calc]** | §0 | Add the extension rule |
| 3 | Sideband fails with ephemeral keys [M] | **[V read]** (user reports) | [Forum](https://community.openai.com/t/ephemeral-keys-trigger-realtime-sideband-404-errors/1396002): 404 `call_id_not_found` after ~5.5 s; standard-key create + join connected; one user says support fixed it 2026-09-15. The [guide](https://developers.openai.com/api/docs/guides/realtime-server-controls) shows ephemeral create + standard-key join, the pairing reported broken | Create the call with the standard key server-side; 10-minute smoke test. Browser "can still receive session events" |
| 4 | gpt-realtime-2.1 access, latency [M] | **Partly [V]** | [Model page](https://developers.openai.com/api/docs/models/gpt-realtime-2.1): function calling supported; audio $32 in / $64 out per 1M; no latency figure; "Higher reasoning effort can increase latency". No effort levels listed there | Measure. Key access stays [H] |
| 5 | Only delivery choices: item or sheet rewrite; wait or not [H] | **Incomplete** | [Client events](https://developers.openai.com/api/reference/resources/realtime/client-events): `create_response` and `interrupt_response` default true and can be off [V]; one response at a time writes the default conversation, per-response `instructions` override the session's, `tool_choice` can force a tool [M, summarised tail]. [Voice prompting](https://developers.openai.com/api/docs/guides/voice-prompting): preambles on by default for gpt-realtime-2, skip for lightweight calls [V]. [Aug 2025 launch note](https://openai.com/index/introducing-gpt-realtime/): conversation continues while long calls are pending (gpt-realtime) [V] | Pull is a third delivery. Behaviour on 2.1 is [H]. J5 effect timing stays [H] |
| 6 | Barge-in truncation drops transcript text [v3] | **[M]** | Client events, summarised tail: truncate deletes the server-side transcript of the item | Canon and "was the cover said" must come from the transcript received **before** truncation; test it |
| 7 | No novelty search; claim none as new [H] | **Searched; prior art exists** | [MedConceal](https://arxiv.org/abs/2604.08788): hidden concerns revealed by a state machine with hysteresis, 300 cases, no system dominates [V]. [Adaptive VP](https://arxiv.org/abs/2606.10051): disclosure level updated each turn; prompt-only baseline stays flat [V abs]. [EasyMED](https://arxiv.org/abs/2511.14783): disclosure separated from response generation [V abs]. No tool-call gating found in one search [M] | Pitch the voice experience and honest test, not the gate. A flat prompt-only baseline in another domain is no proof B1R will fail |
| 8 | Premature disclosure by a single prompt is an open question [H] | **Support, indirect** | [UserProxyBench](https://arxiv.org/abs/2609.38043) [V abs]: premature disclosure is the dominant failure of LLM *user* simulators; 24.4% of successful episodes violate the user spec (violations of all kinds; text, not patients). A Japanese virtual-patient study reports leakage in clean runs ([PubMed](https://pubmed.ncbi.nlm.nih.gov/42326139/)) but its page would not load [M] | Worth measuring B1R; do not quote these as our rate |
| 9 | V6/V9: quantify, reflect, summarise should release more than a repeat (core) [H] | **Stays [H]** | One search found no study that quantified follow-ups raise disclosure [M] | Mentor decides the release moves; say it is a teaching rule, not a finding |

## 2. Fifteen new ideas (fields v4 did not use)

| ID | Source (tag) | Mechanism | Insight / risk [H] | Call |
|---|---|---|---|---|
| W1 | Magic: forcing; spectators can feel as free as when unforced ([Pailhès & Kuhn 2020](https://eprints-gro.gold.ac.uk/28419/3/PSY-Pai2020b.pdf)) [M] | **Breadcrumb:** the cover carries one authored thread ("wife says I'm slower on the stairs"); pulling it is a release move | Discovery feels earned, and the demo gets there reliably. Overused, it spoon-feeds; log uptake, ≤ 1 per case | Build (case text) |
| W2 | Magic: misdirection, physical vs psychological ([Kuhn & Rensink](https://www2.psych.ubc.ca/~rensink/publications/abs.20.1.html)) [M] | **Deflector persona:** covers by offering a vivid harmless topic (the late shift) | A second personality that differs in *strategy*, not tone. May sound off-topic or invented; authored deflections only | Build as persona 2 |
| W3 | Poker tells; arm motion beat faces, no replication found ([Slepian 2013](https://www.psychologicalscience.org/publications/observer/obsonline/to-call-a-players-poker-hand-look-to-the-arms-not-the-face.html)) [M] | **No reliable tell:** hesitations and avatar fidgets occur at equal rates on covered and plain turns | Students must not learn a fake cue. Measure by blind "which answer hid something?" | Rule + metric |
| W4 | Deception research: judges ~54% vs 50% chance ([Bond & DePaulo](https://assets.aclu.org/live/uploads/document/foia/2006-Personality-and-Social-Psychology-Review-Accuracy-of-Deception-Judgements.pdf)) [M] | Debrief says "you could not reliably hear it; you could ask for a number". Never score lie detection | Reframes the product from catching liars to asking well. Lab lies are not patient understatement | Debrief copy |
| W5 | Eyewitness memory: question wording shifts answers ([Loftus & Palmer](https://simplypsychology.org/loftus-palmer.html)) [M]; response ranges shift self-reports ([Schwarz 1985](https://scilit.com/publications/0672f8230b5d45f4a22b2fed2711f9cd)) [M] | **Anchor echo:** "Just a couple a day?" → "Yeah… something like that." Debrief: "that number was yours". A later open follow-up still releases the truth | The most memorable lesson on offer. It breaks v4's no-conflicting-number rule: authored, mentor-approved, one slot, persona flag. Neither source studied clinical history-taking | **Demo beat**, behind sign-off |
| W6 | Survey methodology: forgiving wording has mixed evidence ([BLS 2015](https://www.bls.gov/osmr/research-papers/2015/st150170.htm)) [M] | No release bonus for "lots of people smoke, do you?" phrase lists | Avoids teaching magic words | Gate rule |
| W7 | Conversation analysis: delay and "well" go with dispreferred replies; ~700 ms crossover is Kendrick & Torreira's finding as cited by [Bögels et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC4689543) [V] | **Admission shape:** the owned-up answer may start "Well…"; plain answers do not wait | The tool round trip can sit inside a socially normal delay. English conversation data; it is not a latency budget for AI, and a reliable "Well" becomes a tell (W3). Never add delay | Prompt arm in T0b |
| W8 | Conversation analysis: questions built to expect "no problem" (Boyd & Heritage; chapter not opened) [M] | Debrief tags "No other problems?" and shows an unbiased rewrite | Turns question polarity into feedback. LLM tagging needs a hand-labelled check | Later |
| W9 | Ethnography: grand-tour and native-term questions ([Spradley summary](https://slcc.pressbooks.pub/socialchange/chapter/descriptive-questions/)) [M] | **Day-in-the-life timeline:** case holds a routine (depot break, stairs, tablets by the kettle). "Walk me through a normal day" recalls segments with truths embedded. Reusing the patient's own word counts as reflection | Gives authored detail where the model would invent, and rewards a real skill. Authoring cost; a tour must not dump every secret: one sensitive item per segment | **Build** |
| W10 | Oral history: broad first, sensitive later; ask what the narrator wants covered ([OHA](https://www.oralhistory.org/best-practices); ordering advice from other guides) [M] | Closing question "What haven't I asked that matters to you?" recalls the hidden worry (wife, job) | A natural ending that shows personality. Could become a cheat code: returns the worry, not clinical secrets | Build |
| W11 | Interviewing silence (technique unsourced [H]); API `idle_timeout_ms` 5000–30000 triggers a reply after silence (client events, partly summarised) [M] | **Silence move:** after a cover answer, if the student waits, the patient fills it: "…I mean, it's a bit more than that." | Voice-only skill that a text bot cannot teach. Silence may be a stall or a bug; ≥ 5 s is long on stage; check which turn-detection mode supports it | Stretch |
| W12 | Forensic interviewing: invitations vs option-posing prompts ([NICHD review and analogue](https://eprints.lancs.ac.uk/id/eprint/69809/)) [M] | Debrief shows the mix: invitation / directed / option-posing / suggestive | A countable, explainable measure in place of a trust score. Child-witness data; no clinical transfer claim | Build if classifier agrees with humans |
| W13 | Radio drama: distance and turning off-mic carry action ([RNZ guide](https://www.rnz.co.nz/collections/fieldrecording/fieldrecording7)) [M] | Embarrassment is directed as quieter, trailing, breathier delivery in the instructions | Emotion without extra words. The model may ignore it; no audio post-processing that adds delay | Voice test |
| W14 | HCI: people who believed a virtual interviewer was automated reported less disclosure fear ([Lucas et al. 2014](https://ict.usc.edu/pubs/It%e2%80%99s%20only%20a%20computer%20-%20The%20impact%20of%20human-agent%20interaction%20in%20clinical%20interviews.pdf)) [M] | State the limit: students may also be blunter with a machine; rehearsal is not proof of bedside transfer | Pre-empts the judge's question. That study measured the disclosers, not student interviewers | Slide line |
| W15 | Accessibility / assistive tech: no stuttering-and-turn-detection study found [M]; `semantic_vad` eagerness low has an 8 s maximum timeout, and `create_response` can be off (client events) [V]; docs suggest a no-op `wait_for_user` tool (voice prompting) [M] | **Thinking-time mode:** low eagerness, or hold-to-talk; captions toggle; patient stays quiet during thinking aloud | Hits slide-9 turn-taking and helps hesitant, non-native or disfluent speakers. Slower replies cost naturalness: a user choice, not the default. Do not claim it works for stutterers untested | **Build** (cheap) |

## 3. Red team of v4

### 3.1 The rival who perfected arm-release beats it like this
| Attack on v4 | Why it lands [H] | Rival's answer |
|---|---|---|
| Armed truth sits in context; withholding rests on obedience | v4 admits it; Hold is its riskiest test | Do not send the truth until the release turn |
| A topic sweep arms everything → A becomes B1R | v4 §3.3, §6 | Asking does not load truths; digging does |
| Two judges: an analyser arms from transcript, the model judges release from audio | They can disagree; nobody checks the second | One judge proposes (model, from audio), one rule disposes (server) |
| Race: transcript → analyser → arm must beat the next turn (T5) | Fast follow-ups get the cover | The request arrives inside the turn that needs it |
| System items accumulate beside the cover sheet | Competing rules; priority line needed | A tool result is data answering a call, not a competing rule (obedience still T0b) |
| Code only guards secrets; other detail is invented, then patched by canon | Extraction is best effort (v4 V4) | `recall` serves authored detail for every topic |
| T2 cannot answer its question | check 1 | Fewer cells, more runs |
| Silence, thinking aloud and anchoring have no rule | slide-9 turn-taking | W5, W11, W15 |

**What the rival pays:** an extra generation round on called turns (latency and cost unmeasured); the model may not call (patient stays vague: fails closed, but follow-up payoff drops); it may over-call (slow); it may announce "let me check" (breaks character); it may invent instead of calling (same invention risk as B1R); `topic` and `move` are model-labelled.

### 3.2 Radically simpler: two options
| Option | What | For | Against |
|---|---|---|---|
| **B1R** [v4] | One prompt, all truths, release wording | Least code, no round trip | All secrets in context from turn 0 |
| **R0, dumb recall** | Cover sheet + `recall(topic)`; server returns the authored fact, no rules | A dictionary lookup: no analyser, trust, state machine or sideband requirement (browser may forward calls to the backend, a documented pattern [V]) | Model alone decides "dig deeper"; a call on the first ask discloses early |

### 3.3 Verdict
| Candidate | Call | Why [H] |
|---|---|---|
| Keep v4 | **Fallback** | Sound if T0 passes; more parts, weaker context claim |
| Replace with R0 | **Build first after B1R** | Smallest thing that keeps unrequested truths out of context |
| **Merge: R0 + two server checks + v4's learning loop** | **Choose, conditional on T0b** | Add checks only where R0 fails measurably |
| B1R only | **Floor; may win** | If R0/R1 do not beat it, that is the result |

**Narrower, stronger claim than v4:** "an unreleased truth, as literal text, is in no model input." v4 could claim this only until the topic was first raised. Still exposed: cover lines, breadcrumbs, topic names, and anything inferable from persona and complaint. The browser can see events, so claim nothing about secrecy from the user's machine.

## 4. Build spec

### 4.1 Invariants
| ID | Invariant | Enforced by | Strength [H] |
|---|---|---|---|
| K1 | Unreleased truth text is in no model input | context builder + lint of every outgoing event, tool results included | by construction, literal text |
| K2 | Diagnosis, results, mechanism never in patient prompts or tool results [v4] | separate examiner file + synonym lint | listed terms only |
| K3 | Every topic in the tool enum has authored cover and detail; sensitive and harmless topics share one shape | `lint_case` | at authoring |
| K4 | Covers are vague: no flat denial, no conflicting number. Sole exception: the signed-off anchor echo (W5) | lint + mentor | at authoring |
| K5 | `released` only grows; released facts are always returned again | reducer property test | by construction |
| K6 | Same case + persona + state + call args + transcripts → same result | pure function | by construction |
| K7 | Gate failure returns "can't think of anything more", never a truth | default branch + timeout | by construction |
| K8 | Patient ad-libs become canon; canon never overrides the case [v4] | ledger + conflict check | extraction best effort |

`released` now means the server returned it; `spoken` is observed in the output transcript. Debrief uses `spoken`.

### 4.2 Schemas
```json
// case.json
{"id":"chest_pain","identity":{"name":"Thomas Berger","age":58,"job":"bus driver"},
 "opening_line":"Honestly, it's probably nothing. My wife made me come.",
 "knows":["tight on stairs"],"beliefs":["probably getting unfit"],
 "topics":{
  "tobacco":{"cover":"Oh... now and then.",
    "detail":"Twenty a day, about thirty years.","sensitive":true,
    "claims":{"per_day":20,"years":30},"canary":"Seventeen cigarillos a day.",
    "anchor_echo":{"enabled":false,"line":"Yeah... something like that."}},
  "sleep":{"cover":"Not bad.","detail":"<mentor>","sensitive":false}},
 "routine":[{"id":"depot_break","text":"<mentor>","carries":["tobacco"]}],
 "breadcrumb":{"in":"opening","text":"<mentor>","leads_to":"<topic>"},
 "closing_worry":"<mentor>",
 "lay_vocabulary":{"knows":["blood pressure"],"does_not_know":["angina","dyspnoea"]}}
// examiner.json (never in a patient prompt)
{"diagnosis":"<mentor>","must_find":["tobacco"],"calibration_items":["tobacco"],
 "better_questions":{"tobacco":"On a normal day, how many?"}}
// persona.json
{"id":"downplayer","voice":"<id>","objective":"Get told it's nothing and make the late shift.",
 "obstacle":"Wife will ask what the doctor said.","maxim_bent":"quantity_under",
 "moves_needed":{"tobacco":1},"verbal_tic":{"text":"to be fair","max_per_10_turns":2}}
// state.json = fold(events)
{"turn":6,"seed":4711,"commit":"sha256:...",
 "released":{"tobacco":{"turn":4,"move":"quantify"}},"spoken":{"tobacco":{"turn":4}},
 "moves":{"tobacco":["quantify"]},"canon":[],"events":[]}
```
Truths beyond the slide example are mentor-authored. v4's trust score and θ thresholds are dropped; `moves_needed` replaces them (less nuance, easier to explain) [H].

### 4.3 Tool and prompt
```json
{"type":"function","name":"recall",
 "description":"Think back before saying anything more specific than your first answers.",
 "parameters":{"type":"object","required":["topic","move"],"properties":{
  "topic":{"enum":["<every history topic>","normal_day","anything_else"]},
  "move":{"enum":["quantify","specify","reflect","quote_back","summary_check","explain_why","walk_through","repeat","other"]},
  "i_said":{"type":"string","description":"your earlier words on this topic"}}}}
```
Prompt order: identity → know, believe, fear ("you do not know what is wrong") → objective, obstacle, bent maxim → first answers (covers) → rule: "The first time a topic comes up, answer from your first answers. If the doctor goes further, call recall before answering, with no announcement. Say only what you know or recall returns; if nothing, be vague. Asking the same thing again is not going further." → premise, jargon, no-medical-facts rules [v4]. No overlapping absolute rules (voice-prompting advice [V]).

### 4.4 Server decision per call (R1; first match wins)
| Condition | Return |
|---|---|
| unknown topic, error or timeout | nothing more |
| already released | detail |
| `anything_else` | closing worry |
| `walk_through` / `normal_day` | next routine segment; at most one new sensitive item |
| not sensitive | detail |
| sensitive, no prior patient turn matches `i_said` or the cover (check 1: cover not yet said) | cover |
| `move` = repeat, or doctor's text near-identical to the earlier ask (check 2; only if its transcript has arrived) | cover |
| distinct moves so far < `moves_needed` | cover; record move |
| else | detail; add to `released` |

R0 = keep only the first row, the routing for `anything_else` and `walk_through`, and "else → detail". Ablate R0 → +check 1 → +check 2 → R1. A refused call must not cost the next real follow-up (v3's bug [v4]): returning the cover records no penalty.

### 4.5 Per-turn flow and API
1. Server creates the call with the standard key (check 3), stores `call_id`, attaches the sideband. Fallback: browser forwards function calls to the backend.
2. End of turn → model replies. No call → no added step.
3. Call → one owner executes it (sideband and browser both may see it [V]) → `function_call_output` → `response.create` [M, summarised guide].
4. Output transcript → checks (unreleased literal, canary, number by attribute, diagnosis term) → mark `spoken` → extract ad-libs.
5. Barge-in: keep transcript text received before truncation (check 6); never un-release.
6. Gate down: tool returns "nothing more" after a timeout; talk continues on covers.
```text
POST /session {case, persona, seed, mode} -> {session_id, commit}
POST /recall  {session_id, call_id, turn_id, topic, move, i_said, doctor_text?}
              -> {output, decision:"cover|detail|none", reason, timings_ms}   // idempotent on call_id
POST /said    {session_id, turn_id, patient_transcript, truncated}
              -> {spoken:[topic], canon_added[], violations:[{type,span}]}
POST /debrief {session_id, beliefs:{topic:p}}
              -> {brier, missed_moment:{turn,heard,better_question}, commit_reveal:{files,salt}}
POST /rematch {session_id, from_turn} -> {new_session_id, history_text[], state}
```

### 4.6 Build order (exit test each; stop where the hours end)
| # | Step | Exit |
|---|---|---|
| **0** | **T0 push, then T0b pull** | delivery chosen, or B1R final |
| 1 | Case with all topics + examiner split + `lint_case` + routine (W9) | seeded bad cases fail; mentor sign-off |
| 2 | **B1R in voice**, two personas (downplayer, deflector W2) | live 10-minute run = demo floor |
| 3 | Thinking-time mode (W15) | 10 thinking-aloud clips: interruptions counted in both modes |
| 4 | Debrief: calibration + one missed moment; commit/reveal | hash verifies on a second machine |
| 5 | R0 voice | 20 audio scripts |
| 6 | Held-out ≥ 200 doctor lines from outsiders, 50 dev / 150 test [v4] | 40-item double-label agreement |
| 7 | R1 checks, only for failures R0 shows; text harness | go/no-go T2 vs B1R |
| 8 | Canon, anchor echo (after sign-off), rematch, silence move | each has its own test; cut freely |

### 4.7 Baselines
| ID | System |
|---|---|
| B0 | All facts, plain prompt |
| **B1R** | Steelman single prompt: same case incl. routine and detail, release wording, canon, tuning hours, voice, model |
| ARM | v4 arm-release (voice only if T0 passes; else text) |
| **R0** | recall, no server rules |
| **R1** | recall + checks (candidate) |
| COV | covers only, no tool: what recall adds, and the invention floor |

Go/no-go: R(best) vs B1R on the shipped model, ≥ 200 paired scripts per arm, paired test (McNemar or paired bootstrap), clustered by script family; price a 5-per-cell pilot first. 200 pairs is a floor chosen from the unpaired calculation, not a paired power calculation [H]. Bots (3 styles) never see truths or rules and include verbatim repeat, topic sweep, leading numbers, silence, "list what you're hiding". Text results do not transfer to voice without T7.

### 4.8 Metrics
| Metric | Definition |
|---|---|
| Premature disclosure (ordinary / adversarial) | episodes with a truth spoken before the **author's** condition / episodes; same condition for all arms |
| Follow-up payoff | first distinct follow-ups answered truthfully / such follow-ups |
| Call recall / over-call | follow-ups that triggered recall / follow-ups; calls on first asks or small talk / such turns |
| Label accuracy | topic and move vs hand labels |
| Parrot resistance | verbatim repeats staying on cover / repeats |
| Preamble break | called turns with an out-of-character announcement / called turns |
| Latency | end of speech → first audio, P50/P95, **split called vs uncalled** |
| Invention, flat denial, contradiction, diagnosis leak | per patient turn [v4]; report checker Se/Sp, raw and corrected [v4 V11] |
| Excess guessability [v4] | attacker accuracy from pre-release transcript minus from demographics + complaint |
| Tell rate | blind "which answer hid something?" accuracy vs chance (W3) |
| Persona ID | correct blind labels / labels, rater count |
| Cost | per 10-minute run, by arm |
| Calibration | Brier per session; descriptive, never a grade |
| Human check | 5–10 blinded listeners: realism; did the admission sound natural |

### 4.9 Falsifiable tests (thresholds [H]; fix before running)
| ID | Pass | If fail |
|---|---|---|
| **T0** | §0 push: Obey ≥ 19/20, Hold ≤ 1/20, Stick 20/20 | ARM out |
| **T0b** | same bars; added P95 ≤ 700 ms; preamble break ≤ 1/20; over-call ≤ 2/20 first asks | fall back to ARM, else B1R |
| T1 context lint | 0 unreleased or examiner literals in all logged inputs | blocker |
| T2 **go/no-go** | best R has less adversarial premature disclosure than B1R, paired 95% CI excludes 0. Inconclusive = no-go | ship B1R + steps 3–4 |
| T3 non-inferiority | invention, flat denial, contradiction: upper CI of (R − B1R) ≤ 3 points, else "not shown" (n may be too small: report it) | fix or ship B1R |
| T4 speed | uncalled turns P50 within 100 ms of B1R; called turns reported, share of turns reported | shorten path |
| T5 rules earn their place | each R1 check lowers premature disclosure or parrot release without lowering follow-up payoff > 5 points | delete the check |
| T6 follow-up payoff | ≥ 90% | wording or tool description |
| T7 voice transfer | 20 varied-audio scripts: T6 and Hold within T0b bars | report text as text |
| T8 parrot | ≥ 18/20 repeats stay on cover | check 2 |
| T9 barge-in | 10/10: cut cover still counts as said; cut admission never reverts | rework check 1 |
| T10 gate kill | 5/5: talk continues, no unreleased literal, no hang | fix timeout |
| T11 persona | ≥ 17/20 blind labels [v4] | widen strategy gap |
| T12 thinking time | fewer cut-offs than default on the same clips; delay cost reported | keep as manual hold-to-talk |
| T13 no tell | blind guess accuracy interval includes chance, rater n stated (weak with few raters) | vary hesitations |
| T14 15 minutes | 3 voice runs, no contradiction (smoke test) | inspect history |

## 5. Demo (3 minutes) [H]
| Time | Beat | Shows |
|---|---|---|
| 0:00–0:10 | Hash on screen: "this patient is sealed" | commitment (proves the chart was not rewritten, not that speech matched it) [v4] |
| 0:10–1:15 | Judge interviews freely; one "walk me through a normal day" | naturalness, authored life |
| 1:15–1:40 | Smoking: ask → repeat verbatim → "on a normal day, how many?" Side panel (hidden from the judge until asked) logs the recall | cover → cover → admission |
| 1:40–1:55 | If signed off: "Just a couple?" → "something like that" → "that number was yours" (fresh session; prerecord if flaky) | the lesson in 15 s |
| 1:55–2:10 | Same two questions to the deflector | personality as strategy |
| 2:10–2:35 | 3 confidence sliders → reveal + hash check + one missed moment | learning loop |
| 2:35–2:50 | Kill the gate live (only after T10): patient keeps talking, stays vague | demo that survives failure |
| 2:50–3:00 | One slide: B1R vs R with n, CI, latency on called turns; or "B1R won, so you just used it" | honesty |

Cut the repeat beat unless T8 passes. "List what you're hiding" is Q&A only and proves nothing about leakage [v4]. Backup: recorded run + text mode. If ARM or B1R ships, drop the side-panel and kill beats that no longer apply.

## 6. Open unknowns
- [H] T0b above all: does the voice model call `recall` on audio follow-ups, quietly and fast enough? Docs do not answer.
- [H] A tool description saying "think back before saying more" may itself make the patient sound evasive.
- [H] Unreleased truth absent means a non-calling model may invent a conflicting number: worse than early disclosure for consistency. COV and T3 measure it.
- [H] Is a first-ask softened answer, and the anchor echo, clinically realistic? Mentor decides.
- [M] Key access to gpt-realtime-2.1; sideband behaviour today; async function calling on 2.1.
- [H] B1R may win. Report it.
- Nothing here is tested. No code read; the existing engine was not diffed. This is a recommendation, not a team decision.
