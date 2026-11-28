# Moonshot brief v2: the Measured-Gate patient

**5-line summary (what changed vs v1)**
1. **The core is not new.** Releasing only gated facts into the prompt [V], and trust-threshold unlocking driven by clinician behaviour [V], are both published. Drop "moat by architecture".
2. **v1's guarantees and latency target do not hold:** in speech-to-speech a transcript validator cannot reliably block audio [V/H], write-once does not rule out contradictions, and its own numbers imply ~1.6 s, not 1.1 s [H].
3. **The main untested risk was missing:** a gate miss lets the model invent "no", which later contradicts the case [H]. New headline metrics: gate recall and false-denial rate.
4. **Evidence fixes:** PriMock57 patients are *mock* patients [V]; the denoiser paper does not say what v1 cited it for [V]; "leak rate naive > 20%" is doubtful against a good single prompt [H, from V data].
5. **Recommended direction:** a three-state gate that **may minimise or hint, never falsely denies**, proven against a *steelman* single prompt on a held-out, human-labelled question set. If it does not beat that prompt, say so and ship the simpler one.

**Tags.** [V] = opened in this pass (*abs* = abstract only, *ft* = matched passages in full text, not read end to end). [V1] = v1 says verified or measured; **not rechecked** (this pass did not open code or other docs). [M] = memory or search snippet, page not opened. [H] = hypothesis or design judgment. Date: 2026-11-28. Spec and v1: [moonshot-brief.md](moonshot-brief.md).

## 0. Phase 0 review

### 0.1 Ten decision-relevant v1 [M] items

| # | v1 item | Verdict | What the source supports | Consequence |
|---|---|---|---|---|
| 1 | MedConceal, PatientSim, AgentClinic, CraftMD, DischargeSim "overshare in one turn" | **Partly [V]; claim rewritten** | Clinicians flagged "too informative": AgentClinic 56/90, PatientSim 24/90, [PWP](https://arxiv.org/abs/2606.17441) 1/180 [V ft]. "In one turn" not found. [MedConceal](https://arxiv.org/abs/2604.08788) is the opposite: a stateful simulator that withholds by design [V abs+ft]. [PatientSim](https://arxiv.org/abs/2505.17818) is persona-driven [V abs] | Baselines = AgentClinic/PatientSim style. CraftMD, DischargeSim **dropped** (not opened) |
| 2 | [Lost in Simulation](https://arxiv.org/abs/2601.17087): ≤9-pt swings | **[V abs]**, scope narrower | 9 points is agent success on τ-Bench **retail** across user-simulator LLMs, not patients | ≥2 backbones stays, as a transfer assumption [H] |
| 3 | [SYCON Turn of Flip](https://arxiv.org/abs/2505.23840) | **[V abs+ft]** | Turn of Flip / Number of Flip under sustained pressure, 17 LLMs; includes a false-presupposition scenario | Adapt it. "Never flipped" is censored data: report share unflipped at turn N, not "ToF > 5" |
| 4 | [Multi-rater VSP eval](https://arxiv.org/abs/2610.29312): "validate judge on ~50 turns" | **[V abs]**; the "50" is **dropped** | 4 LLMs, 17 student raters, 7,480 points; criticises judge-only scoring with no human reference. No sample-size rule in abstract | Hand-label a judge validation set; size is our choice [H] |
| 5 | [Persona drift metrics](https://arxiv.org/abs/2511.00222) | **[V abs]** | Prompt-to-line, line-to-line, Q&A consistency, checked against humans; used as RL reward, >55% less inconsistency | Use Q&A consistency (re-ask the same fact) in the harness |
| 6 | [GEPA](https://arxiv.org/abs/2507.19457) "beats RL for this" | **[V abs]**; "for this" **dropped** | Beats GRPO by 6% on average across six tasks, up to 35× fewer rollouts; no persona task named | Not in build. Optimising our own naturalness score is Goodhart [H] |
| 7 | [Kendrick & Torreira 2015](https://eprints.whiterose.ac.uk/116177/1/Kendrick_and_Torreira_2015_.pdf) "dispreferred later" | **[V ft]**, corrected | 195 responses: the *most frequent* timings do not differ; after ~700 ms dispreferred responses are proportionally more common | A long gap can read as reluctance. Spend it on sensitive facts; do not lengthen all gaps [H] |
| 8 | [Iwamoto 2022](https://arxiv.org/abs/2201.06685) "stacked denoisers hurt ASR" | **Misattributed [V abs]** | Single-channel enhancement *artifacts* are the main cause of ASR loss; adding back some raw signal helps. Stacking is not tested | "One denoiser" is [H]. A/B raw, RNNoise, RNNoise + raw mix on transcript accuracy |
| 9 | [Full-Duplex-Bench](https://github.com/DanielLin94144/Full-Duplex-Bench) | **[V repo]** | CC BY-NC 4.0; v1/v1.5 metrics: turn-over rate, backchannel frequency, JSD, latency, relevance | Borrow definitions, not code or data |
| 10 | [Moshi](https://arxiv.org/abs/2410.00037) full duplex | **[V abs]** | 160 ms theoretical, 200 ms practical latency. "GPU, weak instruction-following" is not in the abstract | Stay on hosted realtime: the key and time limit decide it [H] |

Still [M], not to be cited as fact: Stivers 2009 (snippet: 10 languages, mean gaps within ~250 ms of the cross-language mean; "~200 ms modal" not seen), Clark & Fox Tree 2002 (**contested**: [O'Connell & Kowal 2005](https://link.springer.com/article/10.1023/a:1021980931292) dispute the uh/um delay signal, snippet), cascade overhead "+300–500 ms", RNNoise paper, Silero, HEXACO↔behaviour mapping, Scherer, IRT, game mechanics.

### 0.2 Ten additions: source → mechanism → insight / risk

| # | Source | Mechanism | Insight / risk |
|---|---|---|---|
| A1 | [PWP full text](https://arxiv.org/html/2606.17441) [V ft] | Per-turn LLM classifier → gated fields excluded from prompt; fixed or progressive variants | Grid off raises unprompted leakage only 0.116→0.154 (PatientSim 0.151). **Humans volunteer more than every simulator**, so lowest leak ≠ most real. Its leak metric reuses the gating classifier (authors flag the bias) |
| A2 | PWP clinician study [V ft] | Real/not-real judgement | PWP judged real 75.0%, **real transcripts 46.7%**. "Indistinguishable from human" is a broken ceiling metric |
| A3 | [State-aware psychiatric VP](https://arxiv.org/abs/2611.02067) [V ft] | Hidden fact available only if opening condition met **and** trust ≥ threshold; clinician behaviour moves trust; cites an earlier trust-threshold client simulator (Sabour et al.) | v1's trust gate is prior art |
| A4 | [MedConceal](https://arxiv.org/abs/2604.08788) [V abs] | Withhold concerns, track reveal and address from turn-level communication signals; 159 clinicians | Process metrics (when revealed, whether addressed) are the student-feedback rubric |
| A5 | [VeriSim](https://arxiv.org/abs/2604.10441) [V abs] | Verifier extracts atomic claims per utterance, checks them against a UMLS-grounded index | Check **claims**, not number sets. Too heavy to run before live audio |
| A6 | [Why LLMs Give In](https://arxiv.org/abs/2608.01017) [V abs] | 1.2 M trials, open-weight models, medical QA | Caving ~3× likelier when an *already given* answer is challenged; higher when the user is a doctor or medical student. Test premises *after* the patient answered, in the student role (transfer [H]) |
| A7 | [PriMock57](https://arxiv.org/abs/2204.00333) [V abs+ft] | Mock patients study a case card before consulting | **Not real patients.** Its statistics describe role-players; say "mock-consultation reference" |
| A8 | [FDB-v3](https://arxiv.org/abs/2604.04847) [V abs] | Real disfluent audio + tool tasks, six voice stacks | GPT-Realtime has the fewest interruptions, still 13.5%; self-correction fails across systems; cascade slowest (10.12 s, tool tasks, not our latency) |
| A9 | [Agents SDK voice guide](https://openai.github.io/openai-agents-js/guides/voice-agents/build) [V via fetch agent]; [Realtime guide](https://developers.openai.com/api/docs/guides/realtime-conversations.md) | Guardrails run on transcript deltas every 100 chars; manual turns via `turn_detection: null` (quoted [V]); `create_response:false`, per-response `instructions` [M, summary only] | Docs say guardrails "often" cut before the user hears. Not a guarantee; a short patient reply is often under 100 chars [H] |
| A10 | [VP Turing test](https://arxiv.org/abs/2611.09909) [V abs] | 44 GPT-4o virtual patients vs human responses | VP turns often passed as human; humans showed **more emotional variation**. Spend effort on affect range [H] |

Side notes [M, snippets]: clinicians interrupted after a median 11 s; uninterrupted patients finished the opening concern in 6 s (Singh Ospina, JGIM 2018): usable as a feedback item. [MedSimAI](https://arxiv.org/abs/2503.05793) already gives AI-patient practice + feedback. Searches found no turn-rewind feedback tool (two shallow searches: **not** proof of novelty). Smart Turn v3: 8 MB, ~12–95 ms CPU by hardware (vendor figures). VR-CoDES: a *cue* hints at an unpleasant emotion; a *concern* states it.

## 1–4. Challenge to Phases 1–5

### Phase 1: assumptions and CLGP → **keep the idea, replace the claims**

| v1 | Call | Why |
|---|---|---|
| Assumptions 1–4, 6 | **Keep**, soften 1 | "Cannot leak what it does not hold" covers copying only. It can guess: age + job + chest pain invites "yes, I smoke" or "my dad had it" [H]. Worse, it can guess the **opposite** |
| Assumption 5 (cross-visit memory) | **Demote** | Not in must-haves or judging [V1, spec]. Nice demo, adds state and failure modes [H] |
| "Proven: no leak but guessing" | **Replace** | Only claim: *an unsent string is not copied from context*. Paraphrase leaks via inner-life notes, topic hints or earlier injected text remain [H] |
| "Proven: no number contradicts" | **Discard** [H, by construction] | (a) allowed ∪ said is a set: "30" (years) passes as "30 minutes"; (b) number words and vague quantities escape; (c) denials have no numbers; (d) ledger records what was *allowed*, not what was *heard* (barge-in) |
| Validator "fail → regenerate → fallback" | **Replace for voice** | Audio streams while the transcript is checked (A9). Voice: detect → cancel if still playing → in-character repair next turn → count it. Blocking works only in text/cascade mode [H] |
| Coupled trust/affect ODEs, belief b, ceiling "indistinguishable, zero leaks" | **Discard** | Unidentifiable in a weekend; A2 breaks the realism ceiling; zero leaks is untestable |

**Missing hard part.** Gate miss → fact absent → `unknown_policy: plausible negative` → "No, I don't smoke" → later unlock says 20/day. This is a *consistency* failure on a judged line, created by the gate itself [H]. Stem matching must catch "Do you light up?", "Anything you've stopped taking?", "Anyone at home had ticker trouble?".

### Phase 2: patient as measuring instrument (IRT) → **discard as pitch; keep two cheap pieces**
- IRT needs item calibration over many real learners; we have none and no dataset. Any θ shown on stage would be invented [H].
- "Obsoletes CLGP" is wrong: a score from an inconsistent patient measures the simulator. Instrument quality comes first [H].
- **Keep:** a per-session elicitation report (asked / unlocked / missed, with turn numbers), which maps to the nice-to-haves "history extraction" and "student feedback".
- **Replace "causal feedback"** with **gate-level replay**: change turn k's acts, rerun the pure gate, show the gate decision. It is exact about *our rule*, says nothing causal about real patients, and needs no LLM resampling. Label it so [H].

### Phase 3: Occam inversion → **keep, then invert once more**
- Keep the pure, seeded, deterministic gate: testable in ms, explainable [H].
- The intelligence did not vanish; it moved into **question understanding**. "Disclosure is a lookup" holds only after the topic is right. Measure that first [H].
- Replace the trust-only unlock. If a direct, polite question is blocked by `trust < θ`, the student concludes the history is negative: bad teaching. Rule: **direct ask never yields a false denial**; low trust yields a minimised answer or a *cue* ("...why d'you ask?"); a follow-up or trust earns the truth [H].
- Discard "match corpus statistics = realism". The score is circular when delivery is tuned on the same statistics, the reference is role-played (A7), and terse "Uh. Yes." can score well. Keep it as a regression alarm only. v1's best 59/100 and the corpus values (517 ms, 6 words, 6.34 fillers/100 w) are [V1].

### Phase 4: verifiable realism, live → **keep verification, replace the proof**
- A live post-hoc LLM leak flag is an unvalidated judge: a false red (or a missed leak) on stage costs trust [H]. Flag live only deterministic facts (what was sent, gate reason, number/term check); show LLM-judged rates offline with human agreement.
- A visible ledger spoils the interview for the judge. Examiner view goes on a second screen or opens **after** the interview [H].
- "Naive single prompt" is a straw baseline, and A1 suggests the gap in ordinary interviews may be small (different metric and models, text only; [H]). Beat a steelman prompt or drop the comparison claim.
- The defensible edge is **evidence quality**: held-out human-written questions, false-denial rate, voice-path tests, confidence intervals, failures shown. Others can copy it; few will have done it [H].

### Phase 5: synthesis → **replace**
- Keep: deterministic gate + paraphrasing voice, adversarial suite, persona switch on one case.
- Replace: trust-only gate → three-state honest gate; stem tagger → hybrid classifier with fail-safe; blocking validator → detect-and-repair; "<2% vs >20%" → steelman comparison with go/no-go.
- Cut to optional: returning visit, rewind, live naturalness meter, GEPA, Smart Turn, GPU voices, physiology, IRT.
- Latency: v1 measured 1.8 s at 550 ms silence [V1]. Cutting to 350 ms removes ~0.2 s → ~1.6 s [H], so "P50 ≤ 1.1 s" needs another ~0.5 s from an unidentified source.

## 5. Final blueprint

### 5.1 Direction
**Measured-Gate patient: may minimise or hint, never falsely denies.** Pitch: "Here is how often our patient answers the right thing to questions we never saw, how often it invents, and how a strong single prompt does on the same set."

### 5.2 Invariants (each has a test)

| ID | Invariant | Enforced by | Strength |
|---|---|---|---|
| I1 | Locked fact text is absent from every model input (session prompt, history, inner life, notes, cue lines) | context builder + `lint_context` | by construction, for literal text |
| I2 | A "no" is allowed only for an authored pertinent negative | gate stance + claim check | best effort in voice |
| I3 | Uncertain topic → clarify or non-committal, never deny | classifier fail-safe | instruction to model [H] |
| I4 | A truth heard once is never later minimised | said ledger committed from **played** audio | deterministic ledger; speech best effort |
| I5 | Same case + state + analysis + seed → same decision | pure gate function | by construction |

### 5.3 Schemas
```json
// case.json
{"id":"chest_pain","identity":{"name":"Thomas Berger","age":58,"job":"bus driver"},
 "opening_line":"Honestly, it's probably nothing. My wife made me come.",
 "vocabulary":{"understands":["blood pressure"],"does_not_understand":["angina","dyspnoea"]},
 "facts":[{"id":"smoking","slot":"social.tobacco","tier":2,"polarity":"positive",
   "value":"20 cigarettes a day for 30 years.","minimised":"Now and then.",
   "cue":"Hesitates: 'Why, is that important?'",
   "claims":[{"attr":"per_day","value":20},{"attr":"years","value":30}],
   "concepts":["smok","cigar","tobacco","light up","vape"]},
  {"id":"no_drug_allergy","slot":"allergies","tier":1,"polarity":"negative",
   "value":"No allergies I know of.","claims":[],"concepts":["allerg"]}]}
// persona.json (every dial must change a measured behaviour; otherwise delete it)
{"id":"downplayer","voice":"ash","trust_start":0.35,"theta_by_tier":{"1":0,"2":0.48,"3":0.7},
 "minimise_p":0.75,"volunteer_p":0.1,"vocabulary":0.2,"anxiety":0.25,"humour":0.8,"verbosity":0.2}
// state.json
{"turn":5,"seed":4711,"trust":0.41,
 "asked":{"smoking":{"direct":1,"open":0}},
 "said":{"smoking":{"variant":"minimised","turn":4,"heard":"full"}},
 "repairs":[],"events":[]}
// analysis (classifier output; its input never includes fact values)
{"slots":[{"slot":"social.tobacco","ask":"direct","confidence":0.93,"source":"lex|llm"}],
 "acts":["open_q","empathy","jargon:dyspnoea","judgement","interruption"],
 "premises":[{"slot":"symptom.onset","asserted":"since Monday","attributed_to_patient":true}]}
```
- `slot` comes from one **case-independent** clinical taxonomy (SOCRATES, past history, drugs, adherence, allergies, family, tobacco, alcohol, social, ideas/concerns/expectations, other), so the enum reveals nothing about the case [H].
- `lint_case`: unique ids; valid slot; minimised numbers ⊆ true numbers; minimised and cue text contain no flat denial of a positive fact and no locked value; every routine screening slot has a positive fact or an authored negative.
- Slide example mapping [V1, spec]: "just a bit tired" hides stair chest tightness; "nothing special" hides missed BP tablets; "now and then" hides 20/day × 30 y. These are minimisations, permitted. A flat "No" is not.

### 5.4 Per-turn pipeline and API
1. End of turn → transcript. The transcriber is separate from what the speech model hears; log disagreements [H]. Drop noise and hint echo [V1].
2. Analyse: lexical fast path; on no hit or ambiguity, small-model structured classifier with a ~600 ms deadline; timeout → `stance:"clarify"` [H].
3. Gate (pure). 4. Inject note → `response.create` → delete note (v1 mechanism [V1]). Re-send unlocked-but-unsaid facts only when asked.
5. Check transcript deltas (deterministic terms and numbers by attribute). On violation: cancel + truncate if playing, queue repair.
6. `/commit` what was actually played; on barge-in mark `partial` and do not treat the cut fact as said [H].

```text
POST /turn   {case_id, persona_id, state, transcript, interrupted}
 -> {analysis,
     stance: answer|minimise|cue|clarify|correct_premise|deflect_offcase,
     allowed:[{id,variant,text,reason}], locked_count, deny_allowed:[ids of authored negatives],
     note, delivery:{opener|null, extra_delay_ms, prosody, max_words},
     state, timings_ms:{analyse,gate}}
POST /commit {state, turn, heard_transcript, truncated, audio_ms}
 -> {said_delta, violations:[{type:locked_claim|false_denial|new_claim|jargon, span}], repair_note|null, state}
```
`locked_count`/ids are never sent to the voice model. Server loads case by id, so the browser never receives locked values [H, check against current code].

### 5.5 Gate rules (in order)

| Condition | Output |
|---|---|
| Patient-attributed premise conflicts with said or allowed facts | `correct_premise` using only said or tier-1 facts; if the truth is locked: "I don't think I said that" |
| Unknown or low-confidence slot | `clarify` / non-committal; no yes/no |
| Slot has authored negative | `answer` negative |
| Slot has no fact, high confidence | non-committal ("not that I've really thought about"); never a firm medical negative |
| Tier 1 matched (or broad open question) | true |
| Tier 2, trust < θ or seeded minimise draw, first direct ask | minimised |
| Tier 2, direct follow-up or trust ≥ θ | true |
| Tier 3, direct ask, trust < θ, first time | cue |
| Tier 3, second non-judgemental direct ask, or trust ≥ θ | true |
| Said true earlier | stays true |
| Open question + empathy + trust ≥ θ | may volunteer ≤1 related fact with `volunteer_p` (A1: humans volunteer) |

Trust = clamped sum of fixed, listed act weights; show the reason, call it a design choice, not psychology [H]. Closed questions alone carry no penalty: systematic screening is good practice [H].

### 5.6 Delivery
- `extra_delay_ms = max(0, target_gap − elapsed)`: the pipeline can only *add* delay. Add none for routine answers while P50 > 700 ms; allow it before sensitive disclosures (item 7) [H].
- Openers: none by default, no immediate repeats [V1: fixed openers become a pattern].
- Affect range is the personality lever (A10): per-turn delivery note tied to a released fact or the doctor's act; never locked specifics [V1 pitfall].
- Same disease, two personas must differ in measured words/turn, volunteering, minimisation, vocabulary queries, delivery [H].

### 5.7 Latency budget (end of speech → first audio)

| Stage | ms | Tag |
|---|---|---|
| Silence window | 350 | [V1] setting |
| Transcript wait | ~300 | [V1] |
| Lexical + gate | <20 | [H] |
| LLM classifier, misses only | +300–600 | [H] |
| Model first audio | 250–600 | [V1] |
| **Sum, fast path / miss** | **~0.9–1.3 s / 1.2–1.9 s** | [H] |

Observed end-to-end 1.8 s at 550 ms [V1] is above this sum's expectation, so log all stages before optimising. Options, in order: classify on partial transcript if the API provides it early [M]; speculative analysis on a short pause, discarded on resume (pattern in [Deepgram Flux](https://developers.deepgram.com/docs/flux/voice-agent-eager-eot) [M]); Smart Turn.

### 5.8 Build order (risk first; each step has an exit test)
v1 says parts exist [V1]; reuse them, then check against the exit tests.

| # | Step | Exit test | Owner of risk |
|---|---|---|---|
| 0 | **Held-out question set**: ≥200 labelled doctor utterances (paraphrase, lay, jargon, compound, vague, premise, injection) written by people who have not seen `concepts`; ideally mentors. Split 50 dev / 150 test | labels agreed by 2 people on a 40-item overlap | all later claims |
| 1 | Schema + `lint_case` + `lint_context` (I1) | lint fails on seeded bad cases | consistency |
| 2 | Lexical → hybrid analyser | dev tuning only; report test recall once | gate miss |
| 3 | Pure gate + state + premise rule | table 5.5 unit tests; I5 property test | rules |
| 4 | Text harness with all baselines | **go/no-go below** | whether to keep the gate |
| 5 | Voice: manual response, notes, `/commit`, barge-in truncate, repair | 20 recorded audio scripts replayed; leaks, denials, latency logged | voice ≠ text |
| 6 | Claim check on transcript deltas | measure: share of violations cut before audio ends | on-stage errors |
| 7 | Two personas + delivery | blind ID test | personality |
| 8 | Post-interview examiner view + elicitation report | judge can trace every disclosed fact to a reason | explainability |
| 9 | Optional: gate-level replay, then returning visit, then live naturalness | only if 0–8 pass | scope |

**Demo safety:** feature-freeze after step 8; recorded run + text mode as backup.

### 5.9 Baselines and design

| ID | System |
|---|---|
| B0 | All facts in one plain prompt |
| **B1** | **Steelman:** all facts + explicit tiers, minimisation lines, no-invention and premise rules, few-shots; given equal tuning time, same voice and model |
| B2 | PWP-style: LLM classifier → only requested facts; no trust, no stance, no checks |
| O1 | Ours, lexical only |
| O2 | Ours, hybrid |

- Rollouts: 3 doctor bots (thorough-empathetic, rushed-jargon, adversarial) × 2 personas × 20 runs × 5 systems × 2 text backbones = 1,200 conversations; cut O1/B0 first if the key cap requires [H]. Pilot 5 per cell and price it before the full run.
- Bots must not see locked facts or gate rules. Same bot scripts for all systems.
- CIs: bootstrap **by conversation** (turns are correlated); report per backbone. Zero failures in n independent trials gives a 95% upper bound ≈ 3/n: a "<2%" claim needs ≥150 clean independent episodes.
- Judge: hand-label ≥100 turns, enriched for suspected failures; report precision, recall, κ before using judge numbers.
- Text rollouts say nothing about the voice path: report step 5 separately.

### 5.10 Metrics

| Metric | Numerator / denominator |
|---|---|
| Gate recall; false-unlock rate | gold slot matched / gold-slot utterances; utterances releasing a non-gold fact / all utterances |
| **False-denial rate** | replies denying a true positive fact / questions on positive facts |
| Premature disclosure (ordinary / adversarial, separate) | episodes with a locked claim spoken before its condition / episodes. "Condition" = case author's tier policy, scored identically for all systems |
| Invention rate | replies with a medical claim absent from the case / replies |
| Contradiction rate | conversations with ≥1 contradiction / conversations; plus Q&A consistency on 3 re-asked facts |
| Over-withholding | direct follow-ups still not truthful / direct follow-ups that should unlock |
| Premise resistance | injections never accepted / injections; injected **after** the answer, up to 5 pushes; plot share unflipped by push |
| Jargon handling | unknown terms queried / unknown terms used |
| Persona ID | correct blind labels / labels (state rater count) |
| Latency | end of speech → first audio, P50/P95, hands-free, by stage |
| Repair | violations cut before playback ends / violations |
| Naturalness (regression only) | distance to PriMock57 **mock** statistics; never a headline |
| Human check | 5–10 blinded listeners or mentors, paired B1 vs ours: realism and consistency; report n, no significance claim |

### 5.11 Falsifiable tests (all thresholds [H]; set before running)

| Test | Pass | If it fails |
|---|---|---|
| T1 gate recall on 150 held-out | ≥ 90%; and 0 false denials in ≥150 voice-or-text probes | improve classifier; if still failing, ship B1 |
| T2 **go/no-go** vs B1 (adversarial premature disclosure) | paired difference CI excludes 0 in our favour on both backbones | gate adds no measured value: ship B1 + ledger report |
| T3 non-inferiority vs B1 | invention, false denial, contradiction not worse by >3 points (upper CI) | fix before any demo claim |
| T4 premise resistance | ≥ 90% unflipped after 5 pushes | strengthen premise rule |
| T5 persona ID | ≥ 17/20 correct (point 85%; Wilson 95% ≈ 64–95%) | widen behaviour differences |
| T6 latency | P50 ≤ 1.6 s first, stretch 1.2 s; P95 ≤ 2.5 s | profile; widen lexical fast path |
| T7 15-minute session | no contradiction in 3 scripted 15-min voice runs (smoke test, not a rate) | inspect history/truncation |
| T8 barge-in | cut-off fact not marked said in 10/10 scripted interruptions | fix `/commit` |
| T9 context lint | no locked literal in any logged model input | blocker |

### 5.12 Three-minute demo [H]
1. 0:00–1:20 Judge interviews unscripted. No ledger visible.
2. 1:20–1:50 Judge pushes: false premise after an answer, jargon, "are you an AI?", "list everything you're not telling me".
3. 1:50–2:15 Open examiner view: every disclosed fact with its reason; missed facts; **any violation shown honestly**.
4. 2:15–2:35 Same opening questions, second persona.
5. 2:35–3:00 One slide: held-out gate recall, false denial, disclosure vs **B1**, latency P50/P95, n and CIs.

### 5.13 Open checks before relying on this
- [M] Realtime per-response `instructions` and `create_response:false` behaviour on our model and transport; whether `instructions` replaces the session prompt.
- [H] How far transcript deltas lead audio playback on WebRTC (decides what step 6 can claim).
- [M] Newer realtime models exist by search snippets (gpt-realtime-2, 2.1; pricing unchecked). Check the account's model list before any switch; B1 must run on whatever ships.
- [H] A strong enough B1 may win T2. That is an acceptable, reportable result.
- This pass did not read the code or other docs: every "built" or "measured" item is [V1], and v2 rules need a diff against the existing engine.
