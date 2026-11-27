# Official challenge brief (Avelios slides)

Build VIP, a Virtual Interview Patient: an on-demand, voice-first AI patient that medical students can talk to, so they can practise history-taking and breaking bad news without a human actor.

**Problem (slide 3).** Many students, one trained actor paid by the hour, a handful of 20-minute slots that are fully booked, so every slot is high-stakes. Missing: practice on demand, "at 11 pm, with no one watching".

**What the patient needs (slides 4–6).**

- A medical background story: symptoms, past illnesses, medication, a life story.
- A distinct personality: anxious, chatty, or someone who downplays everything. Shown through behaviour ("dry humour and downplaying, never stated outright").
- A conversation that flows like talking to a person, not filling in a form.
- Selective disclosure: facts come out only when asked ("Just a bit tired lately" hides chest tightness on the stairs since Tuesday; "Nothing special" hides forgotten blood-pressure tablets; "Now and then" hides 20 cigarettes a day for 30 years).
- Lay language: "tightness on the stairs", not "exertional angina".
- Your own patients and cases, designed by the team. No dialogue dataset is provided.

**Five starting points, not rules (slide 7).**

| # | Direction | What it means |
| --- | --- | --- |
| 1 | Voice-first realism | Speech in and out, low latency, handles interruptions and pauses |
| 2 | Patient engine | A consistent persona that reveals facts only to the right questions |
| 3 | Feedback coach | After the talk: what the student covered, missed, and how they communicated |
| 4 | Embodiment | Avatar, facial expressions, emotion in the voice |
| 5 | Case creator | A tool for teachers to build new patients quickly (the "Patient Constructor") |

Own ideas are welcome, including ML engineering such as patient-history extraction. Slide 8: "Surprise us."

**The hard parts (slide 9).**

1. Latency: every stage adds delay, and a long pause breaks the illusion.
2. Selective disclosure: the patient knows the whole case but reveals facts only when asked, in lay language.
3. Consistency: no invented symptoms and no contradictions, even 15 minutes in.
4. Turn-taking: students interrupt, pause, think aloud and change topic mid-sentence.
5. Evaluation: show the patient behaves correctly beyond one lucky demo run.

**Early choices (slide 10).** Speak like a patient. Fix the facts up front and never contradict them. Time each turn end to end from the first prototype. Keys are capped: test cheaply and cache. Plan for a loud room: headset mic, backup video, text fallback. Decide on day one what you will not build.


---
Source: team knowledge base (Claude Docs), exported 2026-11-27.
