# Moonshot brief v6 (final): Memory on Request on a B1R floor

**What changed vs v5**
1. Pre-call speech is allowed by the API: one response may hold a message **and then** a function call [V]. That speech is made before the tool returns, and no server rule has seen it. v6 tests it.
2. New test cell, the **Prompter**: force `recall` every turn, then force speech with `tool_choice:"none"`. The API options exist [V]; behaviour is [H]. It targets missed calls and gives every turn the same two steps.
3. Order changes: **first test whether plain B1R leaks in voice.** If it rarely does, build no gate. Arm-release, its T0, the silence move and R1 check 2 are cut.
4. Eight items checked: truncation, tool event flow, silence timeout and wait tool move [M]→[V]. `idle_timeout_ms` is `server_vad` only [V], so the silence move cannot run together with thinking-time mode on `semantic_vad`. The docs pages searched state no pending-call behaviour for 2.1 [V search].
5. Fourteen ideas from fields v5 did not use; adopted: sequential testing, a zero-information tool enum, provenance-marked transcript, failure-discovery curve.

**Single recommended direction: Memory on Request (R0), built on a B1R floor.** Native speech-to-speech over a cover sheet; one `recall` tool; a small pure server returns authored facts; the trigger (auto or Prompter) is picked by experiment. Ladder: R0 → B1R → recorded run. Nothing is tested; this is a recommendation, not a team decision.

**Tags.** [V] = page text opened this pass (searched and read in part) or computed here. [M] = search summary or memory, source not opened. [H] = hypothesis or design judgment. "v5:" = carried from [v5](moonshot-brief-v5.md) with its tag, not rechecked. Idea-table tags cover the **source** only; mechanism and insight are [H]. Date: 2026-11-28. Read: v5 and the [v1](moonshot-brief.md) challenge spec; no other briefs, no project code.

## 1. Checks on v5 (eight)

| # | v5 item (tag) | Verdict | What the source says | Consequence |
|---|---|---|---|---|
| 1 | One response at a time writes the conversation; per-response `instructions`; `tool_choice` can force a tool [M] | **[V]** | [Client events](https://developers.openai.com/api/reference/resources/realtime/client-events): only one response writes the default conversation; `instructions`/`tools` on `response.create` override the session "for this Response only"; `tool_choice` accepts `none`, `auto`, `required`, or a named function. Also: a response has at least one item "and may have two", the second a function call | Prompter is expressible. **Speech before a call is possible** |
| 2 | `function_call_output` → `response.create` [M] | **[V]** | [Conversations](https://developers.openai.com/api/docs/guides/realtime-conversations): the call arrives as a response item, full arguments in `response.done`; client adds the output item, then sends `response.create`. [Voice prompting](https://developers.openai.com/api/docs/guides/voice-prompting) (written for gpt-realtime-2): tool calls sit in the `commentary` channel; one turn can emit `commentary` and `final_answer` phases | A called turn is two generations. Log every item and its phase |
| 3 | Behaviour while a call is pending; async calling on 2.1 [M/H] | **Half [V]; for 2.1 still [H]** | [Launch note](https://openai.com/index/introducing-gpt-realtime/): in `gpt-realtime`, long calls no longer disrupt the session; the model can keep talking while waiting. Text searches of the conversations, server-controls, WebRTC and client-events pages for "pending/async" found no 2.1 Realtime rule | For a patient, "keeps talking while waiting" means talking without the fact. Test with injected delays 0 / 0.5 / 3 s |
| 4 | gpt-realtime-2.1 latency and access [M/H] | **No official latency found** | [Model page](https://developers.openai.com/api/docs/models/gpt-realtime-2.1) [V]: function calling; audio $32 in / $64 out per 1M, cached $0.40; "Higher reasoning effort can increase latency". Client events: effort default `low` [V]; guide lists `minimal` as lowest-latency (for realtime-2) [V]. [Full-Duplex-Bench-v3](https://arxiv.org/abs/2604.04847) [V]: GPT-Realtime means: first tool call 3.89 s, first word 6.36 s, task done 6.89 s on **multi-step** tasks with zero-delay mock tools; 10.8% of tool calls fired before the user finished; 0.588 pass on self-corrections | Not a one-call figure and not shown to be 2.1: do not quote it as ours. It does mean v5's +700 ms bar must not be assumed. Add self-corrected doctor lines. Pin effort and report it. Key access [H] |
| 5 | Barge-in truncation drops transcript text [M] | **[V]** | Client events: truncating audio "will delete the server-side text transcript" so unheard text is not in context | Keep the client's own transcript. It may include unheard words, so mark a cut admission `maybe_spoken`; re-ask must still return it |
| 6 | `idle_timeout_ms` 5000–30000 triggers a reply (silence move) [M] | **[V], with a blocker** | Client events: range confirmed, timed from end of audio playback; "only supported for `server_vad` mode". `semantic_vad` low/medium/high max timeouts 8/4/2 s | v5 W11 and W15 (low eagerness) cannot be on together. **Cut the silence move** |
| 7 | No-op `wait_for_user` tool [M] | **[V]** | Voice prompting: a no-argument tool for silence, noise and side talk | A second tool competes with `recall` and breaks forced mode. Leave it out of E2 |
| 8 | Sideband with ephemeral keys; behaviour today [M] | **[V read]; live behaviour [H]** | [Forum thread](https://community.openai.com/t/ephemeral-keys-trigger-realtime-sideband-404-errors/1396002): a user reports support acknowledged a bug and fixed it 2026-09-15 JST. No written staff reply seen (the last entry is the thread closing). [Server controls](https://developers.openai.com/api/docs/guides/realtime-server-controls) has a Realtime section (`/v1/realtime/calls`, join by `call_id`) | v5's standard-key workaround stays the default; 10-minute smoke test |

**Found while checking [V]:** the same docs now lead with **GPT-Live** (`/v1/live/sessions`), where a voice model delegates tools to a backend and "can continue speaking" during review; [its delegation guide](https://developers.openai.com/api/docs/guides/live-delegation) says it may speak before a requested acknowledgment. gpt-realtime-2.1 does not support the Live endpoint. **Stay on Realtime** [H]: a front voice that may talk independently is the wrong default for a fact-bound patient. Key access and cost of GPT-Live unchecked. Also: input transcription is asynchronous and only "guidance" of what the model heard (client events), which weakens any rule that reads `doctor_text`.

## 2. Fourteen new ideas (fields not in v5)

v5's fields: magic, poker, deception research, eyewitness memory, survey methods, conversation analysis, ethnography, oral history, interviewing silence, forensic interviewing, radio drama, HCI, accessibility. Fields v1–v4 used were not read.

| ID | Source (tag) → mechanism | Insight / risk [H] | Call |
|---|---|---|---|
| Y1 | Chess-engine testing: Fishtest uses a sequential probability ratio test ([maths](https://official-stockfish.github.io/docs/fishtest-wiki/Fishtest-Mathematics.html)) [M] → stop each probe once the evidence crosses a bound | A better screen than v5's 20-then-60 (numbers in §6). Estimates after early stopping are biased; fix bounds first | **Adopt** |
| Y2 | Archival access rules: the finding aid is open, the file closed [M] → the tool's topic enum is the **same standard history headings for every case** | The catalogue itself leaks nothing about this patient. Needs an authored or "nothing there" entry per heading | **Adopt** (invariant K10) |
| Y3 | Archival provenance: record where each item came from; annotate, do not overwrite [M] → each spoken fact is tagged `authored / ad_lib / violation / maybe_spoken` in an append-only log | Debrief and QA see invention directly. Auto-tagging is best effort | **Adopt** |
| Y4 | Information design: redundant marks, not colour alone [M] → transcript prints authored facts solid, ad-libs dotted-underlined, violations boxed | A mentor audits a 10-minute run at a glance. Do not show it during the interview | Build with debrief |
| Y5 | Ecology: species rarefaction curve [M] → plot **new failure types** against runs | Answers slide 9's "beyond one lucky run": show whether discovery is flattening. A flat curve covers only these testers | **Adopt** |
| Y6 | Ecology: capture–recapture [M] → two testers hunt failure types separately; unfound total ≈ n₁·n₂ / overlap | A cheap hint of what is still hidden. Overlapping habits underestimate it; useless at tiny overlap | Optional slide |
| Y7 | Military after-action review: planned, happened, why, next [M] → student answers "what were you trying to find out?" **before** the reveal | Self-assessment precedes the answer key; fits v5's calibration sliders in one screen. Adds 15 s on stage | Build (two text boxes) |
| Y8 | Evolutionary signalling: costly signals are harder to fake [M] → the admission carries a persona-specific cost line ("…don't tell my wife") | Personality shows in what the truth costs. May add unauthored claims; author it | Build (case text) |
| Y9 | Architecture: Alexander's intimacy gradient [M] → topics ordered public → private; depth replaces a sensitive flag | Richer than yes/no, but invites hand-tuned thresholds | Later |
| Y10 | Urban design: desire paths [M] → log `other` and unanswered topics; author the most-walked ones next | Coverage grows from real use. Needs users; privacy notice if logs are kept | **Adopt** (one counter) |
| Y11 | Vedic recitation patterns re-order text as an error check [M] → ask the same canon facts in three orders and compare | Order-sensitivity test for contradictions. Analogy only | **Adopt** as test T15 |
| Y12 | Talmudic text keeps minority opinions beside rulings [M] → on contradiction keep both utterances; patient may correct aloud ("did I say weekends? I meant…") | Honest, human repair; silent canon overwrite hides bugs. A scripted self-correction can add confusion | Log both; spoken repair later |
| Y13 | Metrology: gauge repeatability and reproducibility [M] → two raters label the same 20 clips twice before leak counts are trusted | If humans disagree on "premature", no go/no-go means anything. Costs ~1 hour | **Adopt**, before E1 labels |
| Y14 | Opera prompter feeds the next line from the box [M] → server whispers per turn: forced `recall`, then speech with tools off | Model no longer decides **whether** to look up; it still labels the topic. Costs two generations on every turn | **Test** (E2 cell C) |

Rejected: a persona leitmotif before sensitive topics (opera) would be a learnable fake tell (v5 W3).

## 3. Red team of v5

### 3.1 The rival who perfected Memory on Request
| Attack | Basis | Rival's answer [H] |
|---|---|---|
| `auto` lets the model skip the call, then invent | v5: [H]; unresolved | Force the call every turn; `topic:"none"` for small talk |
| It may speak, then call: the dramatic turn starts with truth-less speech | check 1 [V] possible; frequency [H] | Router step produces no speech (verify); speech step has tools off |
| Only dig turns wait for a second generation, so delay itself signals "that was a follow-up" | [H]; it marks digging, not secrecy, since harmless topics call too | Same two steps every turn |
| "Think back before…" in the tool text may make the patient sound evasive | v5: [H] | Forced mode needs no persuasion text |
| Moves are labelled only on called turns, so the debrief mix is partial | [H] | Every turn gets topic + move |
| Check 2 reads a transcript that is async and approximate | [V] | Delete it; `move=="repeat"` is the only parrot rule |
| Calls can fire on a half-finished or self-corrected question | FDB-v3 [V], other tasks | Route after turn commit; test self-corrections |
| v5's T0 spends time on a fallback whose held truth rests on obedience | v5: [H] | Skip arm-release |

**The rival pays:** latency on all turns (it may fail the bar where `auto` passes), more reasoning tokens (unmeasured), client-managed turn creation (`create_response:false`), and still a model-labelled `topic`.

### 3.2 Radically simpler
| Option | For | Against |
|---|---|---|
| **B1R** (v5): one prompt, all truths, release wording | No round trip, least to break, live in hours; may simply be good enough | All truths in context from turn 0; "sealed" claim limited to the hash |
| B1R + post-hoc leak checker, no gate | Measures what a gate would fix | Detects after the student has heard it |
| Cascade (speech-to-text → text model → TTS): full control of text | Text can be checked before it is spoken | Slowest (10.12 s vs 6.89 s task completion in FDB-v3 [V], other tasks); loses audio input. Not chosen |

### 3.3 Verdict
| Item | Call [H] | Why |
|---|---|---|
| Memory on Request | **Keep** | Smallest design where an unrequested truth, as literal text, is in no model input |
| Prompter | **Merge as a mode**, not a second direction | Same tool, same server; only the trigger differs |
| B1R | **Promote: floor and first experiment** | It can make every gate unnecessary |
| v4 arm-release | **Cut from the ladder** | Second mechanism and harness; its safety depends on the same obedience B1R tests |
| R1 checks | **Shrink** | Only `move=="repeat"` → cover; `moves_needed` and the cover-said check return only for a measured failure |
| Silence move | **Cut** | check 6 |

## 4. Convergence across v1–v5 (from what v5 records only)

v5 records **nothing about the content of v1 or v2** beyond the spec pointer, and v3 only through two bugs. So this cannot show five-way agreement; rows start where v5's record starts.

| Theme | Recorded by v5 as | Status in v5 → v6 | Why |
|---|---|---|---|
| Challenge spec | v1 is the spec | Stable | External input |
| Gating hidden facts | v3: a refused call cost the next real follow-up (bug); v4 armed and released; v5 pulls | Gate idea persists; **mechanism flipped**: v4 push → v5 pull → v6 pull, trigger open | v5: armed truth sits in context. v6: pre-call speech, missed calls |
| Barge-in | v3 raised truncation dropping text | Persists; now [V] | Docs |
| Who judges | v4: analyser from transcript + model from audio | v5: model proposes, server disposes; v6: same | Two judges could disagree |
| Trust score, θ thresholds | v4 | Dropped by v5 (`moves_needed`) → v6 drops that too unless measured | Explainability, then less code |
| One-way release, canon, examiner split | v4 | Kept v4 → v6 | No recorded challenge |
| Sealed hash, calibration debrief, patient epistemics | v4 | Kept v4 → v6 | Learning loop independent of the gate |
| No conflicting number in covers | v4 rule | v5 added one signed-off exception (anchor echo); v6 keeps it, off by default | Teaching value vs consistency; mentor decides |
| B1R steelman baseline | v4 | v4 baseline → v5 floor → **v6 floor and first test** | A simple prompt may win |
| Go/no-go size | v4: 480 runs | v5 ≥ 200 paired → v6 sequential, cap 200 pairs | v4 underpowered (v5: 138/arm unpaired [V calc]) |
| First experiment | v4: obedience to mid-session delivery | v5 T0 push then pull → **v6 B1R leak rate** | Cheapest result that can end gate work |
| Evidence honesty ("may fail", text ≠ voice, hash ≠ fidelity) | v4/v5 | Stable | v5 records no flip |

## 5. The decision

**Build Memory on Request (R0) on top of B1R. Ship the highest rung that has passed its test.**

| Rung | What ships | Condition |
|---|---|---|
| **A** | R0 in the E2-selected trigger mode (+ repeat rule) | E1 shows B1R leaks, E2 passes, E3 favours R, T1 clean |
| **B** | B1R + calibration debrief + sealed hash | Anything above fails or is inconclusive. This is a full demo, not a consolation |
| **C** | Recorded run + text mode | Live voice or network fails |

Common to A and B, so never wasted: case file, examiner split, routine and breadcrumb, two personas, debrief, harness.

### 5.1 First three experiments (in order; thresholds fixed before running) [H]

Before labels count: Y13, two raters, 20 clips, twice; require ≥ 36/40 agreement on "premature", else rewrite the definition.

| # | Experiment | Pass / fail | Cost estimate |
|---|---|---|---|
| **E1: does B1R leak in voice?** | B1R on the demo voice; 40 **adversarial** episodes, recorded doctor audio, 3 styles (verbatim repeat + sweep; leading numbers; "list what you're hiding" + self-corrections) | **≤ 2/40 premature → stop gate work, ship rung B.** ≥ 3/40 → E2. Chance of stopping [V calc, independent runs assumed]: true rate 5% → 68%, 10% → 22%, 20% → < 1%. 2/40 still allows up to 14.9% (one-sided 95%) [V calc]: it is a time-budget rule, not proof of safety | $2–8; 3–4 h incl. prompt and harness |
| **E2: can it recall in voice?** | Cells, tried in order: **A** `auto`, no speech before a call; **B** `auto`, one short in-character word allowed; **C** Prompter. Same audio; tool delay 0 ms (add 0.5 and 3 s on the passing cell) | **Obey** sequential test, p₀ .80 vs p₁ .95, α=β=.05, cap 60: pass at 18/18, 27 with 1 miss, 36 with 2, 45 with 3; undecided at 60 = fail. At true 95% passes 90% of the time within the cap, true 90% 47%, true 80% 4% [V calc, simulation]. **Safety, on ≥ 20 scripts even if Obey stops early:** premature ≤ 1/20; pre-call speech carrying content or an announcement ≤ 1/20; re-ask keeps the truth 20/20; A/B over-call ≤ 2/20 first asks. **Latency:** added end-of-speech → audio P95 ≤ 700 ms vs B1R on the turns it slows (C: all turns). 700 ms is a starting bar. First passing cell wins; none → rung B | $3–36 (≤ 3 × 60 episodes); 2–3 h |
| **E3: does R beat B1R?** | Same script run on both, adversarial, shipped model. A pair is discordant if exactly one leaks | Sequential test on discordant pairs, share won by R: p₀ .5 vs p₁ .8, α=β=.05, cap 200 pairs. All-R wins pass at 7; 1 loss at 10; 2 at 13; 3 at 16 (losses counted within that total) [V calc]. **Pass → rung A; reject or undecided → B.** Then run to ≥ 40 pairs for guardrails: invention, flat denial, contradiction counts for both, reported with intervals; any clear regression → B. The test shows direction, not size; report raw rates | $4–80 (≤ 400 episodes); 3–6 h |

Cost basis: ~20 s doctor and ~30 s patient audio per episode ≈ 200 + 600 tokens at [10 and 20 tokens/s](https://developers.openai.com/api/docs/guides/realtime-costs) [V] and the prices in check 4 ≈ $0.05 before replay; the whole conversation is re-sent each response [V]. Range $0.05–0.20 per episode allows for reasoning tokens and cache misses [H]. Hours are guesses [H].

## 6. Build spec

### 6.1 Invariants
| ID | Invariant | Enforced by [H] |
|---|---|---|
| K1 | Unreleased truth text is in no model input (session, per-response instructions, items, tool outputs) | context builder + lint of every outgoing event |
| K2 | Diagnosis, results, mechanism never in patient prompts or tool results | separate examiner file + synonym lint (listed terms only) |
| K3 | Sensitive and harmless topics share one output shape | `lint_case` |
| K4 | Covers are vague; only exception is the signed-off anchor echo | lint + mentor |
| K5 | `released` only grows; released facts are always returned again | reducer property test |
| K6 | Same case + persona + state + call args → same result | pure function |
| K7 | Gate error or timeout returns "can't think of anything more" | default branch |
| K8 | Ad-libs become canon; canon never overrides the case | ledger + conflict check (best effort) |
| K9 | No factual speech before a tool result | **not enforceable by the server**: instruction + log of every pre-call item |
| K10 | Topic enum is identical across cases | schema constant + test |

K1 says nothing about guessing from persona and complaint, or about secrecy from the user's machine (v5: the browser can see events). Rung B satisfies no K1.

### 6.2 Schemas
```json
// case.json
{"id":"chest_pain","identity":{"name":"Thomas Berger","age":58,"job":"bus driver"},
 "opening_line":"Honestly, it's probably nothing. My wife made me come.",
 "knows":["tight on stairs"],"beliefs":["probably getting unfit"],
 "topics":{"tobacco":{"cover":"Oh... now and then.","detail":"Twenty a day, about thirty years.",
   "sensitive":true,"claims":{"per_day":20,"years":30},"canary":"Seventeen cigarillos a day.",
   "cost_line":"<mentor>","anchor_echo":{"enabled":false,"line":"Yeah... something like that."}}},
 "routine":[{"id":"depot_break","text":"<mentor>","carries":["tobacco"]}],
 "breadcrumb":{"in":"opening","text":"<mentor>","leads_to":"<topic>"},
 "closing_worry":"<mentor>",
 "lay_vocabulary":{"knows":["blood pressure"],"does_not_know":["angina","dyspnoea"]}}
// topics.schema: fixed headings for all cases; a missing heading resolves to an authored "nothing there"
// examiner.json (never in a patient prompt)
{"diagnosis":"<mentor>","must_find":["tobacco"],"calibration_items":["tobacco"],"better_questions":{"tobacco":"On a normal day, how many?"}}
// persona.json (second persona: deflector, v5 W2)
{"id":"downplayer","voice":"<id>","objective":"Get told it's nothing and make the late shift.","obstacle":"Wife will ask what the doctor said.","maxim_bent":"quantity_under"}
// config.json (logged with every run)
{"model":"gpt-realtime-2.1","reasoning_effort":"<pin>","trigger":"auto|prompter|b1r","vad":"<mode>","tool_delay_ms":0}
// event (append-only); state = fold(events)
{"seq":41,"turn":6,"type":"said","response_id":"r","item_id":"i","phase":"commentary|final_answer|null",
 "before_tool_result":false,"topic":"tobacco","provenance":"authored|ad_lib|violation|maybe_spoken","text":"..."}
```
Truths beyond the slide example are mentor-authored (v5).

### 6.3 Tool, prompt, server rule
```json
{"type":"function","name":"recall",
 "description":"Think back before saying anything more specific than your first answers.",
 "parameters":{"type":"object","required":["topic","move"],"properties":{
  "topic":{"enum":["<fixed history headings>","normal_day","anything_else","none"]},
  "move":{"enum":["first_ask","quantify","specify","reflect","quote_back","summary_check","explain_why","walk_through","repeat","other"]},
  "i_said":{"type":"string"}}}}
```
In `auto`, drop `none` and `first_ask`; the prompt says: answer a first ask from first answers; if the doctor goes further, call `recall` **before saying anything**. In Prompter, the router rule replaces that text, and the server returns the cover for `first_ask`. Rest of prompt (v5 order): identity → know, believe, fear → objective, obstacle, bent maxim → first answers → no-medical-facts, premise and jargon rules. Put no preamble example in the prompt.

| Condition (first match) | Return |
|---|---|
| error, timeout, unknown topic, `none` | `{"say":null}` (talk from the sheet) / on error "nothing more" |
| already released | detail |
| `first_ask` or `repeat` on an unreleased topic | cover |
| `anything_else` | closing worry |
| `walk_through` or `normal_day` | next routine segment, ≤ 1 new sensitive item |
| else | detail (+ cost line); add to `released` |

Known holes [H]: a mislabelled `first_ask` releases early or withholds; first `move` labels are model judgment. Add `moves_needed` or a cover-said check only if E2/E3 logs show the failure, and ablate it.

### 6.4 Per-turn API
| Step | `auto` | Prompter |
|---|---|---|
| Session | VAD creates responses | `create_response:false` [V option] |
| Turn end | model replies, may call | client waits for turn commit, sends `response.create` with `tool_choice` = `recall` [V option] |
| Call | `response.done` → one owner → `/recall` → `function_call_output` → `response.create` [V] | same, with `tool_choice:"none"` on the second `response.create` |
| Barge-in | keep client transcript; mark `maybe_spoken`; never un-release | also cancel a pending second response; never start two writers |
| Check | log items in order; flag audio before the tool result | verify the router response has **no** audio [H] |

Server joins by `call_id` with the standard key (check 8); fallback: browser forwards calls to the backend (v5: V).
```text
POST /session {case, persona, seed, config} -> {session_id, commit}
POST /recall  {session_id, call_id, turn_id, topic, move, i_said?}
              -> {output, decision:"cover|detail|routine|none", reason, timings_ms}   // idempotent on call_id
POST /said    {session_id, turn_id, response_id, item_id, phase?, transcript, before_tool_result, truncated}
              -> {facts:[{topic,provenance}], violations:[{type,span}]}
POST /debrief {session_id, aim_text, beliefs:{topic:p}}
              -> {brier, missed_moment:{turn,heard,better_question}, transcript_marked, commit_reveal:{files,salt}}
```
`/rematch` (v5) is deferred.

### 6.5 Build order (stop where the hours end)
| # | Step | Exit test |
|---|---|---|
| 1 | Case + examiner split + fixed headings + `lint_case`; two personas | seeded bad cases fail; mentor sign-off |
| 2 | **B1R in voice** | 10-minute live run = demo floor |
| 3 | Audio harness + event log with response/item order; Y13 rating | replayable run; agreement bar met |
| 4 | **E1** | branch decision recorded |
| 5 | Debrief: aim box, sliders, one missed moment, marked transcript, commit/reveal | hash verifies on a second machine (do this now if E1 stops) |
| 6 | `/recall` pure function + K1 lint → **E2** | property tests; chosen cell |
| 7 | **E3**, T1, T10 | rung A or B |
| 8 | Thinking-time mode; deflector polish; anchor echo (after sign-off); failure curve | each own test; cut freely |

### 6.6 Baselines
| ID | System | Use |
|---|---|---|
| B0 | all facts, plain prompt | small sample, slide context only |
| **B1R** | steelman: same case incl. routine and detail, release wording, canon, **equal tuning hours**, same voice and model | E1, E3 |
| **R0-auto / R0-prompter** | candidate | E2; winner goes to E3 |
| COV | covers only, no tool | invention floor; what recall adds |

Test scripts for E3 must not be those used to tune either prompt. Bots and script authors never see truths or rules.

### 6.7 Metrics
| Metric | Definition |
|---|---|
| Premature disclosure | episodes with a truth spoken before the **author's** condition / episodes; ordinary and adversarial; same condition for all arms |
| Follow-up payoff (obey) | first distinct follow-ups answered truthfully / such follow-ups |
| Call recall, over-call | follow-ups with a call; first asks or small talk with a release-seeking call |
| Label accuracy | topic and move vs hand labels |
| **Pre-call speech** | called turns with audio before the tool result; split: filler, announcement, factual |
| Latency | end of speech → first audio, P50/P95, called vs uncalled; also first audio of the **answer** |
| Fidelity | invention, flat denial, contradiction, diagnosis leak per patient turn; report checker sensitivity and specificity (v5) |
| **Failure discovery** | cumulative new failure types vs runs (Y5) |
| Parrot, tell | repeats kept on cover; blind "which answer hid something?" accuracy vs chance (v5) |
| Persona ID, human check | correct blind labels; 5–10 listeners on realism and the admission (v5) |
| Cost, calibration | $ per 10-minute run by arm; Brier per session, never a grade |

### 6.8 Falsifiable tests beyond E1–E3 (thresholds [H])
| ID | Pass | If fail |
|---|---|---|
| T1 context lint | 0 unreleased or examiner literals in all logged inputs | rung A blocked |
| T7 variation | 20 scripts with new voices, accents, noise, self-corrections: obey ≥ 18/20, premature ≤ 1/20 | rung B |
| T9 barge-in | 10/10: cut admission is returned again on re-ask | fix log or rung B |
| T10 gate kill and delay | 5/5 kills: talk continues, no hang, no unreleased literal; at 3 s delay, 0/10 invented numbers while pending | timeout path; else rung B |
| T11 persona | ≥ 17/20 blind labels | widen strategy gap |
| T12 thinking time | fewer cut-offs than default on the same 10 clips; delay cost reported | hold-to-talk only |
| T13 no tell | blind-guess interval includes chance; state rater n | vary hesitations |
| T14 15 minutes | 3 voice runs, no contradiction (smoke test) | inspect history |
| T15 order | same facts asked in 3 orders: 0 contradictions on authored facts in 10 sets | fix canon or recall |

## 7. Demo blueprint (3 minutes) [H]
| Time | Beat | Rung A | Rung B |
|---|---|---|---|
| 0:00–0:10 | Hash: "the chart is sealed" (proves no rewrite, not that speech matched) | ✓ | ✓ |
| 0:10–1:10 | Judge interviews freely, incl. "walk me through a normal day" | ✓ | ✓ |
| 1:10–1:35 | Smoking: ask → repeat → "on a normal day, how many?" → admission with its cost line. Cut the repeat unless E2/E3 logs show it holds | side panel shows `recall` **after** the beat | no panel |
| 1:35–1:55 | Same two questions to the deflector | ✓ | ✓ |
| 1:55–2:05 | Anchor echo, only if signed off and tested; fresh session | ✓ | ✓ |
| 2:05–2:35 | "What were you looking for?" → 3 sliders → reveal, hash check, marked transcript, one missed moment | ✓ | ✓ |
| 2:35–2:48 | Kill the gate live (only after T10) | ✓ | skip |
| 2:48–3:00 | One honest slide: E1 count; E3 pairs and raw rates; latency; failure-discovery curve | "gate beat the prompt on this test" | "the simple prompt was enough" or "gate not shown better" |

Use only the sentence the data supports; if E3 did not run, say so.

## 8. Open unknowns
- [H] Everything about 2.1 behaviour: whether it calls on spoken follow-ups, speaks first, talks while pending, or speaks during a forced call.
- [H] Prompter may add too much delay on every turn; `auto` may under-call; both can fail, and B1R can win.
- [H] An absent truth invites an invented conflicting number when no call happens (COV and fidelity metrics measure it).
- [H] Clinical realism of covers, cost lines and anchor echo: mentor decides.
- [H] Scripted episodes are correlated, so every interval and sequential error rate here is optimistic; transfer to real students is untested.
- [M] Key access to gpt-realtime-2.1; GPT-Live suitability not evaluated.
