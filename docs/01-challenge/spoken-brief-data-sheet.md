> First data sheet, compiled from the spoken brief before the slides were available (stored verbatim). Where it conflicts with `official-brief.md` (slides), the slides win: five directions not four; English is required; prizes are known.

# hackaTUM 2026: Avelios VIP (Virtual Interview Patient), everything we know

Compiled 2026-11-27 for the team's chosen challenge. Everything under "Challenge" comes from the spoken brief in avelios-vip-challenge.md (spoken-brief transcript; not in this repo yet, send it to add) (verbatim text there). "Company" comes from public sources. "Domain background" and "Build plan" are my own general knowledge and suggestions, clearly labelled, and are not Avelios requirements.

## 1. Challenge (from the spoken brief)

**Name:** VIP, Virtual Interview Patient. **Aim:** give every future doctor a patient to practise on.

**Problem:** simulated-patient actors are the bottleneck in medical training. Students get one slot, sometimes none, to practise hard conversations, there are many students and few actors, and slots are fully booked. Missing: an on-demand option, with no single high-stakes try and no one watching.

**Build:** a virtual patient a student can talk to. It should have:
- A **background**: symptoms, past illnesses, medications and a life story.
- A **distinct personality**: for example anxious, "catty", or downplaying symptoms.
- A **natural conversation** that flows and does not feel like filling in a form.
- **Realistic disclosure**: patients rarely say everything up front. "I've been feeling a bit off" might hide chest tightness on stairs, which could be serious.
- **Lay language**: patients may not know medical terms, so the student must adapt.

**Four directions, "choose one that excites you and go deeper":**
1. **Voice** for realism: low latency, handling interruptions and pauses.
2. **Patient engine**: turn scenarios into consistent personas.
3. **Feedback coach**: show students where they can improve.
4. **Embodiment**: emotion in the voice, natural facial expressions.

**Judging (as spoken):**
- Does the conversation feel natural?
- Are there inconsistent medical facts?
- The same medical history should feel different across patients with different personalities.
- **The most important thing is a live demo**: they want to talk to the patient.

**Logistics:** come to their booth and to their room for a more in-depth presentation later. Not captured in the transcript: room, time, prizes, deliverables, judging day.

**What was not said (ask them):**
- Any provided data (case files, scripts, patient records), APIs or keys, or a required stack.
- Conversation language (English, German, or both).
- Prizes, deadline and demo format, and whether a short write-up or slides are needed.
- Any rules on medical accuracy or disclaimers (this is training, not diagnosis).

## 2. Company (public sources)

The transcript never names the company. The description matches **Avelios Medical** (see the Discord channel `avelios-medical`): "an AI-native OS company for intelligent patient care", Munich, three founders, owner-founded since 2020. Please still confirm in their room.
- Munich healthtech building a modular hospital information system, positioned as a hospital "operating system". Founded in 2020 by Christian Albrecht, Nicolas Jakob and Dr. Sebastian Krammer. Sources: [Munich Startup](https://www.munich-startup.de/en/news/avelios-medical-digitizing-the-hospital-of-the-future), [DMEA](https://www.dmea.de/en/news-blog/exhibition-highlight-avelios-the-data-and-ai-driven-hospital-operating-system.html).
- Raised €30M in a Series A (February 2025) led by Sequoia Capital, with existing investors including HTGF. Sources: [TechCrunch](https://techcrunch.com/2025/02/06/avelios-nabs-31m-led-by-sequoia-to-fix-the-ailing-world-of-healthcare-it), [tech.eu](https://tech.eu/2025/02/06/avelios-raises-30m-series-b-led-by-sequoia-for-hospital-data-system-overhaul/).
- Reported customers include Sana Kliniken and the LMU hospital in Munich. Reported size ranged from about 180 (a job-board listing) to "300+" (the speaker in the brief). Figures may be out of date.
- The product covers treatment documentation, administration and billing, and a patient portal, with a strong data and AI focus.

**Career note:** your job sheet has Avelios Medical working-student and internship rows (frontend and ML roles among them), so talking to them this weekend is also networking. (The ImFusion offer is separate, and nothing in the sheet needs changing.)

## 3. Domain background (general knowledge, not from Avelios)

- Medical schools practise history-taking with **standardized patients** (trained actors) and in **OSCE**-style exams. The VIP replaces or supplements that practice.
- Common structures students are taught: a **history of presenting complaint**, then past medical history, medications, allergies, family and social history. For pain, the mnemonic **SOCRATES** (site, onset, character, radiation, associations, time course, exacerbating or relieving factors, severity). **Calgary-Cambridge** is a widely taught framework for communication (open questions, summarising, signposting, empathy).
- Real patients: give a vague chief complaint, minimise symptoms, mix up terms, wait to be asked, and give emotional cues that a good doctor picks up. These are the behaviours the brief asks you to simulate.
- A coach would reward open questions, checking understanding, empathy, safety-netting, and asking about red flags, and would flag leading questions and jargon.

## 4. Build plan (my suggestion, unvalidated)

**Pick a direction.** My recommendation: **patient engine plus a thin voice layer**, because consistency and personality are what they judge, and a live voice demo is what impresses. Add a very small coach summary only if time allows.

**Case file (the heart of it).** A structured record the language model must obey, for example:
- `identity`, `chief_complaint_spoken` (what the patient volunteers) and `true_condition` (hidden).
- `facts`: each with a value and a **disclosure rule** (volunteer, only if asked, only if asked in lay terms, only if the student shows empathy, never unless directly asked).
- `personality`: traits (anxious, dismissive, chatty) that change wording, length and how readily facts are shared.
- `vocabulary`: lay terms the patient uses (and medical terms they do not know).
- `timeline` and `medications`.

**Conversation engine.** Each turn: (1) classify the student's question, (2) look up which facts it unlocks, (3) generate the reply in the persona's voice using only unlocked facts, (4) run a **consistency check** that compares the reply to the case file and repairs or blocks contradictions. Keep state across turns (what has been revealed).

**Personality test for the demo.** Run the same case with three personalities and show the same history coming out differently.

**Voice layer.** A realtime speech pipeline: speech-to-text, the engine, then text-to-speech, with interruption handling. Options include a realtime speech API from the model providers or separate speech services. Check first which keys and models Avelios provides (unknown), and test latency on the venue network.

**Frontend.** A clean page: a talk button, live transcript, optional hidden "debug panel" showing which facts were unlocked (great for judges), and persona selection.

**Team split (suggestion).** Kartik: case file, disclosure logic and consistency checker. Samarth: the voice pipeline and latency. Third member: frontend, demo and pitch.

**Time plan (suggestion).**
1. First hours: confirm what is provided, pick one case (for example chest tightness on stairs) and get a text-only patient talking.
2. Next: personalities, disclosure rules and the consistency checker, plus a test set of tricky questions.
3. Then: voice, the frontend and the debug panel.
4. Last: rehearse a 2 to 3 minute live demo with a backup recording, and fix the worst failures.

**Risks.**
- Voice latency or interruption bugs on the venue network (have a text fallback).
- The model leaking hidden facts too early or contradicting itself (the consistency checker and tests address this).
- Medical content: have a short, plausible case, mark it as training, and avoid giving diagnoses.
- Crowded field: many teams will build a voice patient, so the visible consistency and personality contrast is the differentiator.

## 5. Questions to ask Avelios in their room
1. Are case files, scripts or sample conversations provided? Which models, keys and voice services can we use?
2. English, German, or both?
3. Is there a preferred direction, or do they favour a deep single focus over breadth?
4. What exactly is judged in the live demo, and how long is the demo slot?
5. Prizes, deadline and any required documents.
6. Medical safety expectations (disclaimers, no real patient data).
