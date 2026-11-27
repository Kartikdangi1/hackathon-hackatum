# Devpost submission

Status: **registration due Sat 28.11.2026, 10:00** (title + team + sponsor is enough). Final
submission due **Sun 29.11.2026, 10:00** (edits allowed until then). Rules: `../01-challenge/hackatum-rules-and-deadlines.md`.

## Step 1 · Manage team (done)
Kartik Dangi (@1kartik-dangi), Samarth Shetty (@shettysamarth23). Both must be registered hackaTUM 2026 participants.

## Step 2 · Project overview
**Project name** (final once registered, max 60 chars; 52 used):
```
Anamnesis: The Patient Who Won't Tell You Everything
```
Alternatives: `VIP: A Virtual Patient That Never Breaks Character` · `Thomas: Your 11 pm Practice Patient`

**Elevator pitch** (max 200 chars; 196 used):
```
A voice-first virtual patient for history-taking practice. It hides facts until you ask the right way, never contradicts itself, pushes back on leading questions, and proves it across many runs.
```

**Thumbnail:** 3:2 JPG/PNG, max 5 MB. TODO: screenshot of the live voice screen or a simple title card.

## Step 3 · Project details
**About the project** (Markdown; placeholder is allowed for registration, final by Sunday 10:00):
```markdown
## Inspiration
Medical students practise history-taking with trained actors: one actor, many students, a handful of 20-minute slots. Avelios asked for a patient that is always ready to talk, at 11 pm, with no one watching. Our question: what makes a simulated patient feel *real*? Real patients don't recite their chart. They say "it's probably nothing", minimise their smoking, forget their tablets, and only mention that their father died of a heart attack when they trust you.

## What it does
- **Talk to Thomas by voice.** A 58-year-old bus driver with chest tightness on the stairs. Low-latency speech in and out; you can interrupt him.
- **Facts only on request.** 17 facts in three tiers: surface facts come with the right question, sensitive ones start minimised ("now and then" = 20 a day for 30 years), and his hidden fear only comes out with warmth.
- **Same disease, different person.** A dry-humoured downplayer and an anxious catastrophiser share one case file, so judges can hear the same history told two ways.
- **Lay language.** He doesn't know "angina" or "dyspnoea" and will ask what you mean.
- **Auto mode.** An AI doctor persona (thorough or rushed and jargon-heavy) interviews the patient with two voices, which feeds our evaluation.
- **Live panels.** Latency (P50/P95) and which facts have been disclosed.

## How we built it
FastAPI backend and a single static web page. Live voice runs browser-to-model over WebRTC with OpenAI's realtime speech API and a short-lived key, so no audio passes through our server. Auto and text modes use a chat model plus expressive TTS with per-persona emotion instructions. The case file is the single source of truth; the patient prompt is generated from it. We mapped 1,624 papers across 29 research areas (patient simulation, sycophancy, turn-taking, LLM-judge reliability…) with our open-source literature tool Eidothea to find what is already solved and what isn't.

## Challenges we ran into
- LLMs are trained to be agreeable, which is the opposite of a real patient: they accept false premises and volunteer everything.
- Keeping facts consistent 15 minutes into a conversation.
- Latency and turn-taking in a loud hackathon room.

## Accomplishments that we're proud of
TODO after testing: measured latency, consistency and leak rates over many runs.

## What we learned
Personality plus selective disclosure is already in the literature (e.g. Patients With Personality, 2026). What is still missing is a voice-first patient whose consistency is *measured*, not assumed.

## What's next for Anamnesis
A fact validator outside the model, a write-once memory of everything the patient has said, an evaluation harness with confidence intervals, post-visit consequences, and a debrief that lets students rewind a turn and try again.
```

**Built with** (tags, max 25):
`python` `fastapi` `uvicorn` `javascript` `html5` `css3` `webrtc` `openai` `openai-realtime-api` `gpt-4o-mini-tts` `httpx` `pytest` `playwright` `arxiv` `semantic-scholar`

**"Try it out" links:** https://github.com/Kartikdangi1/hackathon-hackatum (make sure the branch is merged or linked before judging).

**Video demo link:** TODO: record the backup demo video (the slides ask for one) and upload to YouTube (unlisted).

**Image gallery:** TODO: live voice screen, persona contrast, metrics dashboard, architecture diagram (3:2).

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
