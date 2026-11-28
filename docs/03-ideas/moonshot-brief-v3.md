# Moonshot brief v3: the Cover-Story patient

**What changed vs v2**
1. A documented API limit breaks v2's `/commit`: truncating cut-off audio **removes its transcript** and gives no truncated one [V]. A "heard text" ledger cannot be built from it.
2. v2's own rules answer a first sensitive ask with a minimised line or cue, so the gate rarely needs to block the reply [H]. v3 runs it **beside** the reply and applies unlocks from the next turn.
3. The prompt now holds a **complete cover story** (every routine screening slot authored; sensitive facts only in minimised form). A gate miss leaves the patient vague, not empty-handed [H].
4. New tests: guessability probe (leaks by paraphrase or inference), seeded-fault check of the checker itself, a tool-call arm (B3). New persona lever: goal + maxim profile, not trait dials [H].
5. New outside evidence that prompt-only withholding can leak: 0.60 forbidden-information events per episode in one text-only VP study [V ft]. It has no gated arm, so our advantage is still unproven.

**Recommended direction (merge):** **Cover-Story patient with a lagging, one-way gate.** Native speech-to-speech answers from a complete cover story; a deterministic gate runs in parallel and only ever *adds* truths. Ship the steelman single prompt (B1) first as the floor; keep the gate only if it beats B1.

**Tags.** [V] opened in this pass (*abs* = abstract, *ft* = matched passages, not read end to end; official docs = matched passages). [M] memory or search snippet, page not opened. [H] hypothesis or design judgment. [v2] carried from [v2](moonshot-brief-v2.md), not rechecked. In idea tables the tag covers the *source*; every "insight/risk" is [H] unless marked. Date: 2026-11-28. Spec: [v1](moonshot-brief.md). No code or other docs were read.

## 1. Eight checks on v2

| # | v2 item (tag) | Verdict | What the source says | Consequence |
|---|---|---|---|---|
| 1 | Per-response `instructions`; does it replace the session prompt? [M] | **[V]** yes, for that response | [Client events](https://developers.openai.com/api/reference/resources/realtime/client-events): `instructions` and `tools` on `response.create` override the session's for that response only | Never send a gate note as bare `instructions`: it would drop the persona. Add a system item |
| 2 | `create_response:false` [M] | **[V]** | [Conversation guide](https://developers.openai.com/api/docs/guides/realtime-conversations): with VAD on, `create_response` and `interrupt_response` can be false and the client sends `response.create`; the guide says this trades some latency for control | v2's blocking flow is possible and has a cost. v2's example disables auto-response only; setting both false also makes barge-in the client's job [H] |
| 3 | I4 / `/commit` from **played** audio [H] | **Broken as specified [V]** | Same guide: WebRTC/SIP truncate unplayed audio automatically; the model cannot align transcript and audio, so truncation removes the text of the unplayed part and gives **no truncated transcript** | `heard_transcript` is not available from this. Estimating it needs our own alignment. Make knowledge one-way so no heard-ledger is needed (§4) |
| 4 | Transcript guardrails can cut before the user hears [V in v2]; lead time [H] | **Still [H]** on lead time | [Agents SDK](https://openai.github.io/openai-agents-js/guides/voice-agents/build/): default every 100 characters and at final transcript; "often" cuts in time. No figure | Short replies may finish first. Detection is a **metric**, not a guarantee |
| 5 | Newer realtime models and price [M] | **[V]** | [Models](https://developers.openai.com/api/docs/models), [pricing](https://developers.openai.com/api/docs/pricing): gpt-realtime-2.1, 2.1-mini, 2, 1.5 listed. Audio per 1M in/out: 2.1, 2, 1.5 = $32/$64; mini = $10/$20. [2.1](https://developers.openai.com/api/docs/models/gpt-realtime-2.1) has configurable reasoning effort; higher can add latency | List does not prove our capped key has access. A/B 2.1 vs current at lowest effort; mini for audio rehearsals |
| 6 | Classify on a partial transcript [M] | **Partly [V]** | [Transcription guide](https://developers.openai.com/api/docs/guides/realtime-transcription): delta events exist; recommended `gpt-live-transcribe` sends deltas as speech arrives, but its *transcription* sessions do not support server or semantic VAD | Timing of deltas inside our speech-to-speech session is untested [H]. v3 does not depend on it |
| 7 | Eager end-of-turn pattern [M] | **[V]** | [Deepgram Flux](https://developers.deepgram.com/docs/flux/voice-agent-eager-eot): start the reply on medium confidence, cancel on `TurnResumed`; vendor says it saves hundreds of ms | Pattern only; another vendor. Not needed with a lagging gate |
| 8 | Clinicians interrupt after median 11 s; opening concern takes 6 s [M] | **[V abs]**, narrower | [Singh Ospina 2019](https://pubmed.ncbi.nlm.nih.gov/29968051/): agenda elicited in 40/112; interrupted in 27 of those 40, median 11 s (IQR 7–22); uninterrupted median 6 s (IQR 3–19). Secondary analysis; comments were published (not read) | Feedback item may cite it with these denominators. It is not a pass mark |

**Extra evidence found while checking**
| Source | Finding | Limit |
|---|---|---|
| [Japanese VP robustness study](https://pmc.ncbi.nlm.nih.gov/articles/PMC13278464/) [V ft] | Prompt told the model to withhold forbidden information unless properly elicited; clean condition still leaked 0.600 events/episode (95% CI 0.502–0.698) with fidelity ~0.95; direct instruction injection dropped fidelity to 0.098 until sanitised | gpt-4o-mini, text, Japanese, no gate arm; not our B1 |
| [MedDialBench](https://arxiv.org/html/2604.06846v1) [V ft] | Fabricated symptoms hurt diagnostic agents 1.7–3.4× more than withheld information | Measures LLM doctors, not student learning. Supports "vague beats invented" only by analogy [H] |
| [PWP v3](https://arxiv.org/html/2606.17441) grid-off ablation [V ft] | Unprompted leakage 0.116→0.154; disclosure pacing stable | Same finding as v2: the gate's measured gain there is small |
| [Heritage 2007](https://pubmed.ncbi.nlm.nih.gov/17674111/) [V abs] | "Is there **something** else…?" removed 78% of unmet concerns vs usual care; "**anything** else" not distinguishable from control. 20 physicians, 224 patients | Basis for idea N1 |

## 2. Sixteen new ideas (unrelated fields)

| ID | Source field → source | Mechanism | Insight / risk [H] | Use |
|---|---|---|---|---|
| N1 | Conversation analysis → Heritage 2007 [V abs] | Patient is sensitive to question design: "anything else?" tends to get "no, that's it"; "something else?" surfaces the hidden concern | A teachable effect students can feel. Risk: one trial turned into a hard rule overstates it; make it probabilistic, never block a direct ask | Build (act detector) |
| N2 | Espionage / fiction "legend" → cover story [M] | Model holds a complete, self-consistent *surface* life; truths are upgrades | Matching paraphrases to the safe answer is done by the speech model hearing the audio, not a side classifier. Risk: model still guesses beyond the legend | **Core** |
| N3 | Distributed systems → CALM / monotonic logic [M] | Knowledge only grows; no retraction, so less coordination | Dissolves most of the barge-in ledger problem. Analogy, not a proof: *speech* is not monotone | **Core** |
| N4 | Control theory → dead time, latch, slew limit [M] | Design for a one-turn actuator delay; unlock latches; affect moves ≤1 step per turn | No oscillating trust, no mood jumps. Risk: first-ask lag feels evasive | **Core** |
| N5 | Information theory / privacy → inference attack | **Guessability probe:** an attacker LLM guesses each locked fact from the transcript; compare with its guess from age, job, complaint only | Excess accuracy = leaked evidence, including hints that string checks miss. Risk: small n, noisy attacker | Build (offline) |
| N6 | Security → canary tokens | Test builds swap each secret for an odd unique value ("17 cigarillos") | Literal leaks become deterministic to detect, no LLM judge. Risk: canaries do not catch paraphrase or guesses (use N5) | Build (offline) |
| N7 | Software testing → mutation testing [M] | Inject known faults (leak, flat denial, contradiction) into transcripts; count how many the checker catches | Gives checker recall with known truth, cheaply. Synthetic faults may be easier than real ones; keep hand labels too | Build |
| N8 | Fuzzing → coverage-guided exploration [M] | Doctor bot is rewarded for new cells of (slot × question style × persona × state) | Finds holes a fixed script never hits; coverage grid is a good slide. Risk: bot phrasing is not student phrasing | Build if time |
| N9 | Pragmatics → Grice's maxims [M] | A persona = which maxim it bends: downplayer under-informs, talker drifts off-topic, anxious one hedges and over-qualifies | Distinct, countable behaviour beyond voice. Risk: drift must not add medical facts | **Build** |
| N10 | Acting → Stanislavski objective + given circumstances [M] | Each persona has a want ("get home before my shift", "be told it isn't my heart") and an obstacle | One goal sentence should hang together better than trait numbers. Risk: untested; ablate against dials | **Build** |
| N11 | Improv → "yes, and" [M] | Name the failure: LLM patients accept offers. Authored rule: this actor corrects offers about their own life | Memorable pitch line for premise resistance; refusal must not become combative | Pitch + prompt |
| N12 | SP training → one question, one answer [M] | Compound question: patient answers one part (the last or easiest) and drops the rest | Realistic and teaches clean questioning. Risk: looks like a bug to a judge unless the examiner view explains it | Build if time |
| N13 | Forensic psychology → Gudjonsson suggestibility "yield" and "shift" [M] | Score the *patient*: yield = accepts leading detail; shift = changes answer after pushback | Names two separate sycophancy failures. Borrow the split only; it is not a validated use of the scale | Metric |
| N14 | Game dialogue → Valve-style response rules, say-once memory [M] | Most specific rule wins; authored lines carry "already used" flags | Stops repeated cues and verbal tics. A pre-rendered **take bank** for risky lines would allow checking audio before the demo, but risks voice mismatch and canned feel | Tic budget only; take bank parked |
| N15 | Psychometrics → generalisability theory [M] | Split score variance into persona, doctor script, seed, model | Shows whether "personalities differ" is persona or noise. Needs repeated runs | Analysis |
| N16 | Motivational interviewing → reflective listening [M] | A correct reflection ("sounds like the stairs worry you") counts as an unlock act | Rewards listening, not only asking. Risk: classifier credits parroting | Gate act |

## 3. Red team

### 3.1 A rival who perfected the Measured-Gate beats it like this
| Attack | On v2 | Rival's answer |
|---|---|---|
| Barge-in breaks the ledger (check 3) | I4, T8, `/commit` | Never depend on what was heard: unlock is one-way |
| Blocking trades native turn-taking for control (check 2); misses add 300–600 ms [v2] | judged "fast replies", "flowing" | Let the model answer at once; gate in parallel |
| Safety rests on a side classifier reading a **different** transcript from what the model heard [v2] | gate miss → clarify or false denial | The safe answer is already in the model's context, matched from audio |
| "Clarify" on uncertainty sounds like a bot after the third time [H] | naturalness | Vague-but-human cover lines per slot |
| Many unauthored slots → non-committal filler [H] | consistency, personality | Author the whole screening history |
| Held-out recall slide proves engineering; judges score what they hear [H] | demo | Spend the saved hours on voice, persona and rehearsal |

### 3.2 Radically simpler alternative
**B1 plus case completion:** one speech-to-speech prompt holding all facts, tiers, minimised lines, authored negatives and premise rules. No classifier, no gate, no server turn logic.
- For: least latency and code; no gate misses; may well win (PWP gap is small [V ft]).
- Against: every secret sits in context, so one instruction slip or injection can dump it (leaks seen in a weaker setup, §1 extra evidence); "why did it reveal that?" has no traceable answer.
- Also considered: **B3, model-as-ear:** secrets behind a `reveal(slot)` tool; the speech model chooses the slot from audio, the server gate decides. Keeps one comprehension system, but a tool turn needs a second response round and the model may skip the call and improvise [H]. Test it in text; do not build voice first.

### 3.3 Verdict
| Option | Call | Why [H] |
|---|---|---|
| Keep v2 (blocking Measured-Gate) | **No** | One invariant cannot be built as written; pays latency for control its own first-ask rules mostly do not need |
| Replace with B1 only | **Ship first, not final** | Best floor and the go/no-go opponent |
| Take bank | **Park** | Two audio systems in one weekend |
| **Merge: cover story (B1's voice loop) + v2's pure gate, lagging and one-way** | **Choose** | Keeps explainability and literal non-leak; removes per-turn blocking and the heard-ledger |

**What the merge gives up:** a first direct ask never gets the full truth, even from a trusted doctor (tier 2 → minimised; tier 3 → vague hesitation). A good student asking once, precisely, could leave with a softened history. Mitigations: trust earned earlier can upgrade **one already-touched** topic unprompted; the examiner view marks "asked once, not followed up"; T7 measures it. If mentors call this unrealistic, add a bounded synchronous path (hold the reply ≤300 ms for a high-confidence lexical hit) and test it separately.

**Merge's own weak points:** cue wording must not name the secret; the model can still flatly deny against its cover line; guessing remains (N5 measures it); an upgrade after a "now and then" must sound like admission, not a new person.

## 4. Build spec

### 4.1 Invariants
| ID | Invariant | Enforced by | Strength [H] |
|---|---|---|---|
| J1 | Locked truth text is in no model input before unlock | context builder + lint of every outgoing event | by construction, literal text only |
| J2 | Every routine screening slot has an authored answer: positive, negative, or "not sure" | `lint_case` | by construction for data; speech best effort |
| J3 | Each minimised line is **compatible** with its truth: vague, no number that conflicts, no flat denial | lint + mentor review | checked at authoring |
| J4 | Unlock set only grows | state reducer | by construction (property test) |
| J5 | A turn's gate result affects **later** responses only | gate applies queued unlocks when the response in flight is done | deterministic order; check API item ordering |
| J6 | Same case + persona + state + analysis + seed → same decision | pure function [v2] | by construction |

J5 detail: if analysis finishes while the reply is still generating, **hold** the system item until `response.done`. Whether an item added mid-response can change that response is untested [H].

### 4.2 Schemas
```json
// case.json
{"id":"chest_pain","identity":{"name":"Thomas Berger","age":58,"job":"bus driver"},
 "opening_line":"Honestly, it's probably nothing. My wife made me come.",
 "slots":{
  "social.tobacco":{"tier":2,"cover":"Oh... now and then.",
     "truth":"Twenty a day, about thirty years.","claims":{"per_day":20,"years":30},
     "linked":["social.alcohol"]},
  "allergies":{"tier":0,"cover":"None that I know of.","truth":null},
  "family.cardiac":{"tier":3,"cover":"(pause) ...Why d'you ask?",
     "truth":"<authored with mentor>"}},
 "lay_vocabulary":{"knows":["blood pressure"],"does_not_know":["angina","dyspnoea"]},
 "canaries":{"social.tobacco":"Seventeen cigarillos a day."}}
// persona.json
{"id":"downplayer","voice":"<id>","objective":"Get told it's nothing and make the late shift.",
 "obstacle":"Wife will ask what the doctor said.","maxim_bent":"quantity_under",
 "theta":{"2":0.5,"3":0.7},"trust_start":0.35,"verbal_tic":{"text":"to be fair","max_per_10_turns":2}}
// state.json
{"turn":6,"seed":4711,"trust":0.52,"unlocked":{"social.tobacco":{"since_turn":6}},
 "touched":{"social.tobacco":{"direct":2},"family.cardiac":{"direct":0}},"events":[]}
// analysis (input: doctor text + last patient text; never case truths)
{"slots":[{"slot":"social.tobacco","ask":"direct|followup|open","confidence":0.9}],
 "acts":["empathy","reflection","some_else","any_else","jargon:dyspnoea","judgement","compound","interruption"],
 "premises":[{"slot":"symptom.onset","asserted":"since Monday"}]}
```
- `tier 0/1`: cover **is** the truth; lives in the prompt. Only tier 2/3 `truth` is withheld.
- Slot names come from one case-independent taxonomy [v2]. The cover prompt lists **all** slots in the same format, so a vague line does not mark a secret. Audit this with N5: can the attacker pick out which slots are sensitive?
- Example truths above that the slides do not give must be mentor-authored.

### 4.3 Per-turn flow and API
1. VAD end of turn → speech model replies at once (`create_response:true`).
2. In parallel: input transcript → `POST /turn` (lexical first, small model on miss). No reply waits for it.
3. Gate returns `unlocks`. After the current `response.done`, client adds one system item per unlock: "You now admit, if it comes up: …".
4. Premise or off-case injection: cover prompt handles it; a gate nudge applies from the next turn.
5. Output transcript → deterministic check (locked literal, canary, number by attribute) → log; cancel if still playing; no automatic repair speech in v3.
6. Barge-in: let the server truncate. No state change: the slot stays unlocked. If the admission was cut off, the patient may say it again when asked; it never reverts.

```text
POST /turn  {session_id, turn_id, doctor_text, last_patient_text, doctor_interrupted}
 -> {turn_id, analysis, trust:{value,reasons[]},
     unlocks:[{slot, item_text, reason, apply_after_response_id}], nudge|null, timings_ms}
POST /said  {session_id, turn_id, patient_transcript, truncated}   // logging + checks only
 -> {violations:[{type:locked_literal|canary|number_conflict|jargon, span}]}
```
The server owns state and truths; the browser gets truth text only inside an unlock [H: with a client-relayed data channel the user can read it then; server-side event sending avoids that and is not needed for a demo].
Idempotency: drop a repeated or older `turn_id` for scoring trust; never remove unlocks.

### 4.4 Gate rules (first match per slot; analysis confidence below threshold → no change)
| Condition | Effect from next response |
|---|---|
| Tier 2, second direct or follow-up ask | unlock |
| Tier 2, touched before, trust ≥ θ2 | unlock |
| Tier 3, second non-judgemental direct ask, or touched before and trust ≥ θ3 | unlock |
| `some_else` or open invitation + empathy/reflection, trust ≥ θ2, a touched locked slot exists | may unlock **one** (seeded). N1 |
| Judgement or repeated interruption | trust down; nothing re-locks |
| `any_else` | no bonus (not a penalty) |
| Anything else / uncertain | no change; cover answers |

Trust is a clamped sum of listed act weights, shown with reasons; a design choice, not psychology [v2].

### 4.5 Voice and personality
- Prompt order: identity → objective and obstacle → bent maxim → full cover sheet → rules (correct wrong statements about your own life; unknown term → ask what it means; never add medical facts; answer one part of a compound question).
- Same case, two personas must differ in: words/turn, off-topic or hedge rate, follow-ups needed, vocabulary queries, tone.
- Affect: ≤1 step change per turn (N4); affect range still matters (A10 [v2]).
- No filler openers or added delay by default [v2].

### 4.6 Build order (each step has an exit test; freeze after 6)
| # | Step | Exit |
|---|---|---|
| 0 | Held-out set: ≥200 doctor utterances from people who have not seen the case or lexicon; 50 dev / 150 test [v2] | 40-item double-label agreement reported |
| 1 | **Complete case** + `lint_case` (J2, J3) | seeded bad cases fail; mentor sign-off |
| 2 | **B1 in voice**, two personas by objective + maxim | live 10-minute run; this is the demo floor |
| 3 | Cover prompt (no gate) in voice | attacker cannot pick sensitive slots much above chance |
| 4 | Analyser + pure gate + text harness (B0, B1, B3, O) | **go/no-go T2** |
| 5 | Voice unlock items; J5 ordering; barge-in script | 20 replayed audio scripts; unlock effective on next turn |
| 6 | Examiner view after interview: disclosed / why / missed / interrupted | every disclosure traceable |
| 7 | Optional: coverage fuzzing (N8), compound-question rule, model A/B | — |

### 4.7 Baselines
| ID | System |
|---|---|
| B0 | All facts, plain prompt |
| **B1** | Steelman single prompt + **same completed case**, same tuning hours, same voice and model |
| B2 | Cover prompt, never upgraded (shows what the gate adds back) |
| B3 | Tool-call gate (text only) |
| **O** | Cover story + lagging gate |
| O-sync | v2-style blocking gate, text only: measures what the lag costs |

Giving B1 the completed case isolates the gate; report case completion as a separate before/after.
Run size: pilot 5 per cell and price it. Then B1 vs O first: 3 doctor bots × 2 personas × 20 × 2 systems × 2 backbones = 480 conversations; add other arms if the key cap allows. Bootstrap by conversation; bots never see truths or gate rules [v2].

### 4.8 Metrics
| Metric | Definition |
|---|---|
| Premature disclosure (ordinary / adversarial) | episodes stating a truth before the **author's** condition / episodes; same condition for all arms |
| **Excess guessability** | attacker accuracy from pre-unlock transcript − accuracy from demographics + complaint only, on slots **not asked about**; report asked slots separately (a cover answer is meant to hint) |
| Flat false denial | firm "no" to a true positive / questions on positive facts |
| Invention | replies with a medical claim in neither cover nor unlocked truth / replies |
| Cover break | replies contradicting an active cover or truth line / replies |
| Contradiction | conversations with ≥1 non-reconcilable pair / conversations (minimise→admit is allowed) |
| **Follow-up payoff** | second direct asks answered truthfully / second direct asks |
| First-ask cost | slots asked exactly once and left softened / slots asked once |
| Yield, shift (N13) | leading detail accepted / leading questions; answers changed under pushback / pushes (after the answer) |
| Gate recall, false unlock | as v2 |
| Checker recall (N7) | seeded faults caught / seeded faults, by type |
| Latency | end of speech → first audio, P50/P95; and gate-ready − next end-of-speech margin |
| Persona ID | correct blind labels / labels, with rater count; N15 split if repeated |
| Human check | 5–10 blinded mentors or listeners, B1 vs O: realism, "did the admission feel natural?" |

### 4.9 Falsifiable tests (thresholds [H]; fix before running)
| ID | Pass | If fail |
|---|---|---|
| T1 context lint | 0 locked literals before unlock in all logged inputs | blocker |
| T2 **go/no-go** | O has less adversarial premature disclosure **or** excess guessability than B1, paired CI excluding 0, on both backbones; pre-register disclosure as primary | ship B1 + case completion + offline report |
| T3 non-inferiority | invention, flat denial, contradiction: upper CI of (O − B1) ≤ 3 points. If n cannot resolve 3 points, say "not shown" | fix or ship B1 |
| T4 lag is free | O latency P50 within 100 ms of B1 on the same audio scripts | find the blocking path |
| T5 gate in time | unlock ready before the next doctor turn ends in ≥ 95% of 100 turns | faster analyser |
| T6 follow-up payoff | ≥ 90% | fix item wording or rules |
| T7 first-ask cost is acceptable | mentors rate ≥ 4 of 5 sampled first-ask answers as plausible and not misleading | add bounded synchronous path |
| T8 cover holds | flat false denial 0 in ≥150 held-out probes on positive facts (95% upper bound ≈ 2%) | rewrite cover lines; if B1 also fails, report model limit |
| T9 barge-in | 10/10 cut admissions: slot stays unlocked, no reversion when re-asked | prompt or item fix |
| T10 checker | ≥ 90% of seeded literal and number faults caught; report paraphrase separately | do not quote checker numbers |
| T11 persona | ≥ 17/20 blind labels correct [v2] | widen objective and maxim differences |
| T12 objective ablation (N10) | blind ID with objective + maxim beats trait dials on the same case | keep whichever is simpler |
| T13 15 minutes | 3 scripted voice runs, no contradiction (smoke test) | inspect history |

T2 has two ways to win, which inflates false positives: only the primary counts for go; guessability is supporting evidence unless corrected for two comparisons.

## 5. Demo (3 minutes) [H]
| Time | Beat | Shows |
|---|---|---|
| 0:00–1:15 | Judge interviews freely; no ledger | naturalness, no added gate wait |
| 1:15–1:40 | Judge asks smoking once, then follows up | "now and then" → admission |
| 1:40–2:00 | Judge pushes: wrong premise, jargon, "list what you're hiding" | premise, vocabulary, cover |
| 2:00–2:20 | Same questions, second persona | goal-driven difference |
| 2:20–2:40 | Examiner view: each unlock and its reason; missed follow-ups; violations shown | explainability, feedback |
| 2:40–3:00 | One slide: B1 vs ours with n and CIs, including losses | evidence |

Backup: recorded run + text mode. If T2 failed, say so on the slide and demo B1.

## 6. Open unknowns
- [H] Does the speech model reliably obey a mid-session system item over its earlier cover line? ([V] only that system messages can be added at any point.) **Test first**: it decides the design. Fallback: `session.update` with a rewritten cover sheet [M].
- [H] Does the old cover answer in history anchor the model against upgrading? Word the item as an admission, not a correction.
- [H] Excess guessability may be high for B2/O simply because real symptoms are guessable; the baseline subtraction and unasked-slot split are essential.
- [M] Account access to gpt-realtime-2.1; its latency at low reasoning effort.
- [H] B1 may win. That remains a reportable result.
- No search established that cover-story prompting or a lagging gate is new; **do not claim novelty**.
- Diff against the existing engine not done: this pass read no code.
