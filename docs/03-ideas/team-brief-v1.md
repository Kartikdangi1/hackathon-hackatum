# Team brief v1 (pasted 2026-11-27) and its review

The team's first structured brief and architecture concept, followed by the review against the official slides. Corrections in the review take precedence.

## Original brief (verbatim)

Part 1: Avelios Challenge — Structured Brief
Problem & Goal
Medical students must practice clinical history-taking with realistic patients. Currently, universities hire human actors, which is expensive and hard to scale. The goal is to build an on-demand, voice-first AI patient simulator that behaves like a real person rather than a compliant Q&A bot.

Core Focus Areas (Pick 1–2 to Go Deep)
Avelios explicitly warns against building everything shallowly; pick a focused slice and engineer it deeply:

* Low-Latency Voice Pipeline: Sub-second end-to-end speech-to-speech interaction that accurately recognizes medical terminology and handles messy, real-world student speech (hesitations, mid-sentence self-corrections, disfluencies).
* Selective Disclosure & Inconsistency: The patient should hold back critical symptoms initially, give minimalistic answers, or contradict earlier statements until the student asks the right follow-up questions.
* Medical & Persona Consistency: Patient symptoms and history must remain coherent with demographics (e.g., no male patient with a female-specific condition) and stay consistent across a session.
* Post-Session Feedback & Evaluation: Automated grading on clinical questioning, empathy, and missed facts—plus reproducible statistical benchmarks (not a single cherry-picked "lucky run" out of 30 tries).
* Avatar & Affective Computing (Optional): Visual avatar, emotional voice prosody, or webcam facial-expression tracking of the student.

Hard Constraints & Judging Criteria

* Out of Scope (Do Not Build): Polished SaaS UI, login/auth flows, business plans, or broad multi-specialty coverage (focus deeply on one medical specialty/case).
* Resources: OpenAI API keys and slides are provided via Discord.
* Judging Criteria: Natural conversational flow, medical consistency, believable patient personality, and a live demo backed by quantitative evaluation metrics.
* Prizes: 1st Place: iPads for every team member + restaurant voucher; 2nd Place: Garmin smart bands + restaurant voucher.

Part 2: Your System Architecture & Concept (Structured)
Your vision maps well onto the Selective Disclosure, Persona Consistency, and Evaluation tracks. To hit the 5-minute real-time demo window and avoid scope creep, organize your build into four modular layers:

1. Dynamic Patient State & Knowledge Graph Engine (The Core Brain)
Instead of a single static prompt, model the patient as a stateful conversational graph (similar to branching RPG/dialogue AI):

* Teacher/Instructor Case Builder: Configure patient demographics (`age`, `gender`), baseline personality (`introvert` vs. `extrovert` slider), `difficulty` tier, and select a target diagnosis with a pre-scrambled medical history and ground-truth clinical path.
* Knowledge Graph Gating (`Unlock Mechanics`): Divide the patient's medical facts into tiered nodes:
   * Tier 0 (Public): Chief complaint, basic demographics (given to student upfront).
   * Tier 1 (Surface): Unlocked by standard open-ended questions.
   * Tier 2 (Sensitive / Hidden): Embarrassing habits, trauma, or key diagnostic clues gated behind a dynamic Trust Score and specific inquiry triggers.
* Adaptive Trust & Bluffing Mechanic:
   * Trust Score: Starts low for introverted personas or specific demographic/communication mismatches; rises when the student uses empathetic phrasing and open questions, and drops if the student interrupts, judges, or uses cold/clinical jargon (modeled on communication friction patterns from The Good Doctor and House M.D.).
   * Bluff / Contradiction Engine (007-style Tell): Under low trust or high defensiveness, the patient omits facts or gives a plausible lie/contradiction. The student must cross-reference against the baseline medical chart and probe gently to catch the bluff and unlock the true node.

2. Real-Time Expressive Voice & Speech Layer

* Disfluency-Tolerant STT: Handle natural student speech—pauses, filler words, and mid-sentence self-corrections—without premature turn-taking interruptions.
* Age & Emotion-Conditioned TTS: Modulate vocal prosody dynamically based on current graph state (e.g., hesitation, softness, vocal tremor, or guardedness when discussing sensitive nodes, adjusted for the patient's age and stress level).

3. Multimodal Affective Tracking (Student Side)

* Real-Time Webcam Vision: Lightweight facial expression / gaze / engagement classifier tracking the medical student's demeanor in real time.
* State Coupling: Feed detected student affect (e.g., empathetic nodding vs. distracted/frustrated expression) directly into the patient's Trust Score update loop.

4. Data Sourcing, Demo Scenario & Evaluation Suite

* Case & Dialogue Dataset: Scrape/curate transcripts from House M.D. and The Good Doctor to extract:
   1. Complex diagnostic symptom graphs with red herrings and hidden histories (for your 5-minute demo case).
   2. Dialogue patterns showing how poor doctor bedside manner triggers patient defensiveness and withholding.
* Automated Evaluation Harness (Crucial for Judging): Run simulated multi-turn rollouts (e.g., 50+ automated runs comparing an empathetic/thorough student agent vs. a rushed/blunt agent) to output hard metrics:
   * Latency: P50 / P95 voice-to-voice response time.
   * Graph Unlock Rate: % of hidden nodes unlocked and bluffs caught.
   * Demographic/Medical Consistency Score: Automated LLM-as-a-judge audit verifying zero anatomical or timeline contradictions.

Recommended Hackathon Scope Check
Since Avelios explicitly penalizes spreading too thin across features, anchor your live 5-minute demo on one deeply engineered House M.D. diagnostic case and prioritize in this order:

1. Must-Have: The Trust-Gated Knowledge Graph + Bluff Mechanic + Evaluation Dashboard (directly hits Avelios's #1 judging priority: selective disclosure, consistency, and statistical proof over lucky demos).
2. Must-Have: Low-Latency Expressive Voice Loop using the provided OpenAI Realtime/Audio APIs.
3. Nice-to-Have (if time permits): Webcam facial expression tracking feeding into the trust score + simple instructor parameter sliders.

## Review against the slides

I read all 16 slides and checked your Part 1 and Part 2 against them. You didn't ask a specific question, so I'm assuming you want to know what the slides contradict or leave out. Several things need fixing before you build.

## Where Part 1 differs from the slides

| Your brief | What the slides say (slide) |
|---|---|
| The patient may "contradict earlier statements" or tell "a plausible lie" | This is the biggest conflict. Consistency is a judged criterion: "No invented symptoms and no contradictions, even 15 minutes into the conversation" (9). Judges look for "no invented or contradictory facts" (12). What the slides model is minimising, such as "Nothing special" for the blood-pressure tablets or "Now and then" for 20 cigarettes a day (5). The ground-truth facts stay fixed. |
| Emotional voice is "Optional" under avatar and affect | "A distinct personality, with emotion in the voice" is a **must-have** (11). Only the avatar and facial expressions are nice-to-have. |
| "Pick 1–2 to go deep" and "Avelios explicitly warns against building everything shallowly" | The slides list **five** starting points, and the fifth, Case creator (a teacher tool, the "Patient Constructor"), isn't in your list. They add "These are starting points, not rules" (7). The "choose one and go deeper" wording comes from the spoken brief in the data sheet, not the slides. |
| Judging is "a live demo backed by quantitative evaluation metrics" | The four criteria are naturalness, medical consistency, personality ("two patients with the same disease feel different") and a demo that works (12). Evaluation is listed under "the hard part" (9), but it isn't a scored criterion. It's still the strongest way to show consistency. |
| "5-minute real-time demo window" and "sub-second" latency | I can't find either in the slides. A demo can be a **recording or live at your table** (11, 12). The slides only ask for "fast responses". Treat sub-second as your own target. |
| "OpenAI API keys … provided via Discord" | Keys are **capped** and you must request them. Message them with the team name, all members and one contact person (14). Slide 10 says "test cheaply and cache what you can". |
| Prizes | 1st place gets an iPad (11-inch, A16) plus a €50 Bon Bon voucher per member. 2nd place gets a Garmin CIRQA band plus a €50 voucher per member (13). |

## Corrections to my data sheet

- **Language:** English is a must-have, so remove that question.
- **Data:** No dialogue dataset is provided (5).
- **Mentors:** Avelios mentors with medical and technical backgrounds are on site all weekend (5, 16).
- **Directions:** There are five, not four.
- **Still open:** demo slot length, deadline, which OpenAI models the key allows, and any safety or disclaimer rules.

## Where Part 2 is risky

1. **Webcam tracking of the student isn't in the slides or the judging.** It also adds privacy and engineering cost. I'd cut it. Slide 10 says "Decide on day one what you will not build."
2. **Scraping House M.D. and The Good Doctor scripts** adds scraping and licensing questions, and the slides say "Your own patients and cases, designed by your team" (6). Their example is a common case: exertional chest pain in a smoker on blood-pressure tablets. A rare House-style diagnosis with red herrings is harder to keep consistent and doesn't score better. I'd write one chest-pain case with a mentor.
3. **A multi-step engine will break the latency budget.** Classify, then gate, then generate, then consistency-check is four serial LLM calls per turn. I'd use one streamed call per turn that returns the reply plus the IDs of the facts it unlocks and a trust change. A deterministic check can allow only unlocked fact IDs, and the heavy consistency audit can run offline in the eval harness.
4. **Cost.** With capped keys, run the 50+ simulated rollouts in text mode on a cheap model and keep the realtime voice API for the live demo and latency measurements.

## What I'd keep and how I'd order it

1. **Patient engine:** tiered fact gating, trust score and personality. Keep the "minimise or evade" behaviour, but never state anything that contradicts the case file.
2. **Evaluation harness:**
   - Unlock rate for an empathetic student agent versus a blunt one.
   - A contradiction rate from an LLM judge plus a check against the case file.
   - A **blind judge that guesses the persona from the transcript.** This measures "two patients feel different" directly.
   - P50 and P95 latency.
3. **Voice with emotion:** a speech-to-speech loop with a text fallback, a headset mic and a backup recording, as slide 10 advises.
4. **Free feedback coach:** the log of which facts were unlocked and which were missed doubles as the post-talk feedback (slide 7, item 3). It costs almost nothing extra.

I can update the data sheet with these corrections, or draft the chest-pain case file and the fact-gating schema. Which would you like?
