# Final pitch script, every section except the Emma questioning (2026-11-29)

Speaking pace about 150 words per minute. The Emma questions are in
[demo-emma-script.md](../06-prototype/demo-emma-script.md). Budget: 3:00.

| Section | Time | Words |
| --- | --- | --- |
| 1. Intro + F8 tour | 0:00-0:40 | ~100 |
| 2. Emma questioning (not here) | 0:40-1:45 | (5 lines) |
| 3. After the visit | 1:45-2:00 | ~40 |
| 4. Architecture | 2:00-2:40 | ~95 |
| 5. Proof | 2:40-2:57 | ~45 |
| 6. Close | 2:57-3:00 | ~8 |

## 1. Intro + F8 tour (0:00-0:40)

- **(Thomas on screen)** "Hi, we're Team Anamnesis. This is VIP, a virtual patient you can actually talk to. This is Thomas: live 3D face, real voice, lip-synced."
- **[F8] Scenarios:** "Every one of these is a different patient: different person, voice and face, on the same engine."
- **[F8] Switch to Emma:** "Let's take Emma: 45, a teacher and mum."
- **[F8] Patient chart:** "Like in a real hospital, you get her chart first: history, medication, what other doctors wrote."
- **[F8] Doctor coach:** "These are her secrets. She won't just hand them over: each right question unlocks one."
- **[F8] Trust vector:** "And this is her trust in you. Empathy raises it; rushing or judging her drops it. Trust decides what she tells you."
- **[F8] Call starts:** "Let's see it live."

## 2. Emma questioning

Five lines from demo-emma-script.md (greeting, trust down, trust up, hidden fear, closing).

## 3. After the visit (1:45-2:00)

- "When she leaves, the visit is graded, and we simulate her next weeks from what she actually understood. Here she never admitted skipping her tablets, so she kept skipping them, and got worse. Missing one question has a consequence."

## 4. Architecture (2:00-2:40)

- **Experience:** "What you saw: video or text, a 3D face built from one portrait, lip-sync on every word."
- **Server:** "Voice runs on OpenAI realtime over WebRTC, so you can interrupt her. Every turn is logged; next visit she remembers you."
- **Patient engine:** "The core is our engine. Before she speaks, it decides what she's allowed to say: facts sit behind three trust tiers, and a validator checks every reply so she never invents a number or a person."
- **Data, Before/After:** "Everything comes from one case ledger. Cases can come from real FHIR records, certified before use, and the history goes back out as FHIR."

## 5. Proof (2:40-2:57)

- "Does it hold? Under hostile questioning a plain prompt leaked secrets 36 times out of 60. Ours: zero. Ten real FHIR records became certified patients. And she sounds human: her timing is measured against 57 real GP consultations."

## 6. Close (2:57-3:00)

- "Other AI patients answer questions. Ours decides whether you've earned the answer."
