# Devpost submission

Status: **registered** (Kartik, confirmed 2026-11-28). Final submission due
**Sun 29.11.2026, 10:00** (edits allowed until then). Rules: `../01-challenge/hackatum-rules-and-deadlines.md`.

## Step 1 · Manage team (done)
Kartik Dangi (@1kartik-dangi), Samarth Shetty (@shettysamarth23). Both must be registered hackaTUM 2026 participants.

## Step 2 · Project overview
**Project name** (final once registered, max 60 chars; 52 used):
```
Anamnesis: The Patient Who Won't Tell You Everything
```
Alternatives: `VIP: A Virtual Patient That Never Breaks Character` · `Thomas: Your 11 pm Practice Patient`

**Elevator pitch** (max 200 chars; 190 used):
```
A voice-first virtual patient with a 3D face. She hides facts until you earn her trust, never invents one, and lives with your mistakes afterwards. 0/60 fact leaks under hostile questioning.
```

**Thumbnail:** 3:2. Use `docs/06-prototype/architecture-visual/assets/emma-call.png` or a crop of
`vip-architecture.png`.

## Step 3 · Project details (FINAL, 2026-11-29)
**About the project:**
```markdown
## Inspiration
Medical students practise history-taking on trained actors: one actor, many students, a handful of slots. Avelios asked for a patient who is always ready to talk, at 11 pm, with no one watching. Every AI patient we tried said: "Doctor, I have chest pain radiating to my left arm, I smoke 20 a day and my dad died at 58." Real patients say: "It's probably nothing." So we built a patient who makes you earn the history.

## What it does
- **Video call with a patient.** A live 3D face (built from one portrait, lip-synced on every word) and a real voice you can interrupt. Or type, if the room is loud.
- **Trust decides what she tells you.** Every case is a ledger of facts in three tiers. Surface facts come with the right question; sensitive ones start minimised ("now and then" = 20 a day); the deepest fear only comes out with warmth. Rush or judge her and trust drops: she clams up, warns you, and eventually walks out.
- **Same disease, different person.** Seven personas share the engine. Thomas, 58, downplays with dry humour and asks if he can still drive Monday; Emma, 45, apologises, talks more and worries who would mind the kids.
- **She lives with your mistakes.** After the visit you enter a diagnosis and plan and see her next 72 hours: if you never asked about adherence, she keeps skipping her tablets; if you gave no safety-netting, she would "sleep off" chest pain at rest.
- **Built for a hospital.** Import a real FHIR R4 record, get a de-identified patient twin, certified by adversarial AI doctors before any student sees it. After the visit: Calgary-Cambridge grading, OSCE marking, a SPIKES bad-news visit, a scribe check, and the history exported back as FHIR.
- **For teachers.** Teacher Studio builds a new case and persona; a presenter-ready coach panel shows which secrets are still locked.

## How we built it
FastAPI in one Docker container and a static web client. Live voice runs browser-to-model over WebRTC on OpenAI `gpt-realtime` with a short-lived key; text turns, the certification judge and grading use `gpt-4.1-mini`. The 3D avatar is Three.js on an ARKit rig (52 blendshapes, 15 visemes) with a face baked from one AI portrait. The core is our own **patient engine** in Python: a fact gate (three trust tiers with thresholds), a trust vector (rapport, safety, clarity) moved by empathy, jargon, judgement and interruptions, and a **validator** that checks every reply before it is spoken (numbers, false denials, invented people, wrong names) and repairs it. The case ledger is the single source of truth: the model never sees a hidden fact until the gate releases it. Visit memory carries trust into the next visit.

## Challenges we ran into
- LLMs are trained to be agreeable: they accept false premises and volunteer everything. A single prompt leaked hidden facts 36 times out of 60 under hostile questioning.
- Keeping a patient consistent 15 minutes in, across voice and text, without her inventing numbers or relatives.
- Making two patients with the same disease feel like two different people.
- Lip-sync that matches the words, in real time, in a browser.

## Accomplishments that we're proud of
- **0 / 60** premature fact leaks with our fact gate (vs **36 / 60** for a single prompt).
- **10 / 10** real Synthea FHIR records turned into certified patient twins.
- Waves of adversarial AI doctors (rude, confused, trickster, checklist, dumb, warm) against every persona: contradictions and hallucinations driven to zero, with every log autosaved.
- Personality you can measure: same case, 5.5 vs 15 words per turn between personas; turn timing grounded in 57 real GP consultations (PriMock57, 517 ms gaps).
- 156 automated tests, all offline.

## What we learned
Personality and selective disclosure alone are not new. What makes a simulated patient trustworthy as a teaching tool is control *outside* the model: a gate that decides what she may say and a validator that checks what she did say. And a patient feels real when your mistakes have consequences.

## What's next for Anamnesis
Rewind-and-retry debriefs, more specialties and languages, a multi-patient OSCE circuit, and running inside the Avelios hospital OS so every practice session also benchmarks the clinical AI scribe.
```

**Built with** (tags, max 25):
`python` `fastapi` `uvicorn` `docker` `javascript` `html5` `css3` `three.js` `webrtc` `openai` `gpt-realtime` `gpt-4.1-mini` `gpt-4o-mini-tts` `gpt-4o-mini-transcribe` `fhir` `synthea` `pytest` `playwright`

**"Try it out" links:** https://github.com/Kartikdangi1/hackathon-hackatum (branch `final-submission`).

**Video demo link:** upload the 2026-11-29 recording (or a re-take under 3:00) to YouTube, unlisted.

**Image gallery (3:2):** `docs/06-prototype/architecture-visual/vip-architecture.png` (architecture),
`assets/emma-call.png` (live call), the clay → live strip, the results screen (post-visit world).

## Step 4 · Additional info
- **Sponsor / Special Prizes:** Avelios. Up to two sponsors are allowed if the project fits both challenges; we have no second challenge identified (open question). Do not pick Wildtrack (it is exclusive).
- **Names of team members:** `Kartik Dangi, Samarth Shetty`

## Step 5 · Submit
Only one team member submits. Devpost's generic judging reminder (separate from Avelios's criteria):
- Innovation / ambition: unique idea, what makes it special, ambitious, fits the theme.
- UI/UX: easy to use, professional look, intuitive workflow.
- Overall quality: works end to end, no bugs in the presentation, critical feature implemented, sensible scope.
- Presentation: prepared presenters, clear communication, overall pitch.

Note: Avelios said a polished UI is *not needed*, but Devpost's checklist includes UI/UX. Spend a little time making the live screen clean.
