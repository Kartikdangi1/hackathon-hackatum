# Winning Avelios: what they asked, what they need, and how VIP becomes theirs

Source: Avelios challenge slides (`Avelios_Presentation.pdf`, 16 slides, Nov 2026), our code and stress
data as of 2026-11-28 evening. Written for the team and the pitch.

## 1. What the slides actually say (and what they don't)

| Slide | Literal ask | What it really tells us |
| --- | --- | --- |
| 2 | "Building the AI-native OS for hospitals"; 300+ staff, >50 % devs & doctors; partners SAP, NVIDIA, **AMBOSS, Thieme** (med-ed publishers), **TUM, LMU Klinikum, Charité, Harvard, Yale** | Avelios sells software to (teaching) hospitals. Their partners already include the two biggest German med-ed publishers. A training product is a wedge into the same buyers. |
| 3 | Actors are the bottleneck; students practise "**history-taking and breaking bad news**"; "practice on demand, at 11 pm, no one watching" | Two skills, not one. Every team will build history-taking. Almost nobody will build breaking bad news. Also: psychological safety (private practice) is a feature. |
| 4–6 | Background story, distinct personality, flowing conversation; Thomas the bus driver example | They wrote our demo patient for us. Matching their example exactly proves we listened. |
| 7 | Five tracks: voice realism, patient engine, feedback coach, embodiment, case creator; "**ML engineering such as patient-history extraction**" welcome | The one technical idea they volunteer is history extraction, which is the core of an EHR company's AI scribe. |
| 9 | Hard parts: latency, selective disclosure, consistency at 15 min, turn-taking, **evaluation "beyond one lucky demo run"** | Evaluation is explicitly judged. Numbers beat anecdotes. |
| 10 | Speak like a patient, keep story straight, measure latency, watch costs, loud room, cut scope | Practical engineering taste is judged too. |
| 11 | Must: story, English, personality **with emotion in the voice**, reveals only when asked, working demo. Nice: extraction, feedback, teacher tool, avatar. Not needed: login, polish, business plan | We already cover every must and every nice-to-have. The differentiator has to be depth and proof, not breadth. |
| 12 | Judged on naturalness, medical consistency, personality ("two patients with the same disease feel different"), a demo that works | Four criteria. Each needs one visible proof moment in the demo. |
| 15 | "Thousands of students. Never enough actors. One patient who is always ready to talk." | Their pitch line. Ours should complete it, not repeat it. |

**What Avelios does not say, but needs.** A hospital OS lives or dies on (a) clinicians adopting it,
(b) high-quality structured data entering it, and (c) trusted AI inside it. VIP can serve all three:

1. **Structured data in.** A history taken in VIP becomes a FHIR record (built tonight). The same pipeline,
   pointed at a real consultation, is an AI scribe that writes the anamnesis into Avelios OS.
2. **Trusted AI.** Every VIP session is a conversation with complete ground truth: a labeled test set for
   that scribe, generated on demand, with zero patient-privacy risk (built tonight: 85 conversations,
   471 labeled disclosures from today's runs alone).
3. **Adoption.** Residents and new staff onboard to Avelios OS by practising on virtual patients whose
   records live in Avelios OS. Training becomes the first contact with the product.

**Our pitch line:** *"Every student gets a patient at 11 pm, and every conversation teaches Avelios'
AI to write the record."*

## 2. Pipeline problems and limitations (honest list)

| # | Problem | Impact | Status / mitigation |
| --- | --- | --- | --- |
| 1 | **Latency** 1.56 s median vs 0.5 s human (VAD silence ~0.8 s + transcript ~0.45 s + model ~0.67 s). Rare text-turn outliers up to 52 s (API stall) | Judged ("fast responses") | Lower VAD silence for demo; text path now 20 s per attempt + one retry (`VIP_CHAT_TIMEOUT_S`); show latency live on screen |
| 2 | **Two engines**: live voice = realtime model + per-turn gate note (600 ms race); text = full gate → LLM → validator → retry. Voice has no hard validator after generation | Voice can still leak or contradict under pressure | Text proxy stress-tested; voice spot-checked. Post-hoc `tag_facts` flags leaks live |
| 3 | **Fact tagger is keyword/concept-based** | Paraphrased questions can miss the fact; volunteered facts not tracked (orthopnoea) | Concept lists per fact; overflow fix; embedding tagger would be the real fix |
| 4 | **LLM judges are not ground truth** | Naturalness/SPIKES numbers can be gamed or unfair | SPIKES judge now verified in code (quotes must exist, S/P/I must precede the news); hand adjudication for leak numbers |
| 5 | **Generated cases are thin** (5–6 facts, no meds/allergy/family) | Patients improvise "no" | Fix in `ledger_builder.py`; demo uses hand-written cases |
| 6 | **Trust saturated** at 1.0 after ~10 warm turns | No headroom for late mistakes | Fixed: gains shrink above 0.6 (`engine.TRUST_SOFT_CAP`) |
| 7 | **Single vendor** (OpenAI realtime + gpt-4.1-mini) and capped key | Outage = no demo | Text fallback, recorded backup video, provider switch in `llm.py` |
| 8 | **Cost** per 10-min voice session not yet measured on the final model | Scale story | Measure with `--bench`; text mode is ~1/10 the cost |
| 9 | **English only**, one accent per persona | Fine for the brief; German hospitals need more | Persona voices; multilingual later |
| 10 | **No persistence beyond JSON files**, no multi-user | Not needed (slide 11) | Logs autosave per session now |
| 11 | **Branch hygiene**: demo case file untracked, work split across two branches | Demo patient could be lost | Commit + merge before demo (owner: other session) |

## 3. Built tonight to stand out

1. **Results visit: breaking bad news with SPIKES scoring** (`vip/bad_news.py`). The same patient comes back
   for test results; the student must deliver the diagnosis. The patient never says it first (hard check,
   regenerated if they do), braces at a warning shot, goes blank at jargon, shows shock, then the life hit
   (Thomas: his bus licence), then the hidden fear (father died at 58) only if the student makes room.
   Debrief: six SPIKES steps scored 0–2, each with the student's own words and a "next time" line;
   verified so late setup and fake quotes score 0. Blunt doctor scored 4/12, careful doctor 10/12.
   UI: Visit → "Results visit: break bad news (SPIKES)"; the coach pane shows the results to deliver.
2. **FHIR R4 history export** (`vip/fhir.py`, button "⬇ FHIR R4" in the EHR pane). Document bundle
   (Composition 34117-2 + Patient, Encounter, Observation, MedicationStatement, FamilyMemberHistory,
   Condition, AllergyIntolerance). Downplayed answers are flagged "patient-reported, likely minimised";
   topics never asked appear as empty sections with `emptyReason = notasked`, a completeness check.
3. **History-extraction benchmark** (`scripts/export_extraction_benchmark.py`): every conversation +
   ground truth as JSONL for scoring an AI scribe (recall, no hallucinated facts, minimisation flags).
4. **Persona contrast, measured** (`scripts/persona_contrast.py`): same 8 doctor lines, four chest-pain
   personas. Words/reply 5.5 (downplayer) vs 15.1 (anxious) vs 16.8 (overwhelmed); minimising words 18.2
   vs 5.0 per 100 words; worry words 0 vs 3.3; doubt markers only in the sceptic; end trust 0.40–0.73.
5. **Agent stress testing** with random doctor styles (rude, dumb, tricky, checklist, warm) and
   autosaved logs; false denials 6 → 0 after fixes (see `docs/06-prototype/stress-test.md`).

## 4. Built in round two (2026-11-28 night), all integrated in the app

| Feature | Where | Proof |
| --- | --- | --- |
| **Case certification** (`vip/certify.py`, shared with `stress_sim.py`): 5 bot doctors (empathetic, rude, trickster, confused, checklist) interview a case through the real engine; a judge checks every patient line; pass / warn / fail tied to the case's sealed hash (goes "outdated" when the case changes); offline runs never issue a certificate | Teacher studio → Case ledger → 🛡️ Certify Case (live progress, per-doctor table, transcripts) | Demo case PASS (0 contradictions / invented / false denials / identity breaks; trust empathetic 0.72 vs rude 0.19; 22 s, $0.08). Asthma PASS from the UI ($0.10) |
| **Patient twins** (`vip/twin.py`): FHIR R4 Bundle in → de-identified draft case out (new name, age/gender kept, dates dropped; facts in lay first-person wording, downplays, hidden fear; deterministic fallback offline) | Teacher studio → 📥 Import FHIR record → review → save → certify | Round trip of VIP's own export: lint-clean twin with the same hidden diagnosis |
| **AI-scribe check** (`vip/scribe.py`): a scribe model writes the record from the transcript alone; a grader compares with ground truth: recall, invented findings, "truth leaks" (real value of a fact the patient only downplayed), downplays flagged | EHR pane → 🤖 AI scribe check; bulk: `scripts/eval_scribe.py` | 12 benchmark conversations: recall 87.5 %, 10 invented findings, 15 truth leaks, 9/16 downplays flagged (gpt-4.1-mini as scribe): exactly the failure an AI-scribe team must measure |
| **OSCE station mode** (`vip/osce.py`): 8- or 5-min timer, hints hidden, auto-end; examiner sheet = Calgary-Cambridge six domains 0-2 with quoted, code-verified evidence + history coverage + pass / borderline / fail | Mode → "OSCE station · 8 min"; sheet in the debrief | 2-question, 30-second station → FAIL (4/12, 33 %), with evidence and next-time lines |
| **Spouse in the room** (`vip/companion.py`): collateral history wired into the gate: the companion may only correct a tier-2 downplay, and only when the student addresses them or returns to the topic; tier-3 fears stay the patient's | Visit → "Spouse in the room" (text and live voice) | "Do you smoke?" → "Now and then."; "Anna, what have you noticed?" → "20 a day for 30 years"; family fear stays hidden. Limit: the model rarely uses reported speech ("Anna says…") |
| **Live voice, results visit** | Visit → Results visit, Start Video Call | End-to-end WebRTC test with synthesized doctor speech: "I figured it's probably my blood pressure" → "So... how bad is it, then?" Found and fixed: the doctor's "I'm afraid the results…" unlocked the hidden fear (`engine.SOFTENER`) |
| Engine limits | `engine.py`, `llm.py`, `ledger_builder.py` | Trust soft cap; 20 s timeout + retry; topic-aware default downplays (no more "Nothing major" for every topic) |

## 5. Still open ideas (effort / value to Avelios)

| Idea | Why Avelios cares | Effort |
| --- | --- | --- |
| **Cohort dashboard** across OSCE stations (weakest Calgary-Cambridge domain per student group) | Faculty reporting | M |
| **Second voice** for the companion (two realtime voices) and an interpreter variant | More natural three-way talk | M |
| **Handover / SBAR to the next doctor** scored against ground truth | Communication in the hospital = Avelios' world | S (SBAR exists) |
| **Spaced practice plan**: weak SPIKES/history steps → next suggested patient | "Practice on demand" becomes a curriculum | S |
| **Emotion from voice** (pitch/energy of the student) feeding trust | "Emotion in the voice" both ways | M |
| **Multilingual patient** (German/Turkish grandmother via interpreter) | German hospitals; Avelios' home market | M |

## 6. Demo script additions (3 minutes)

1. 0:00 Thomas, first visit, voice, avatar lip-sync (exact words, lips close on M/B/P).
2. 0:50 Show disclosure: "Do you smoke?" → "Now and then." Warm follow-up → "Twenty a day, thirty years."
3. 1:30 Switch to **Results visit**: deliver the news; Thomas: "...Narrowed. Right." then "Can I still drive?"
4. 2:10 Debrief: SPIKES card with the student's own words; click **FHIR R4**: the history as a hospital record,
   with "not asked: family history" visible.
5. 2:40 One slide of numbers: leaks 36 vs 0, false denials 6 → 0, persona contrast table, 85-conversation
   benchmark. Close with the pitch line.
