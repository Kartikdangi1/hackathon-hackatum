# Fast 3-Minute Pitch Masterplan (Rehearsal-Calibrated, 2026-11-29)

## Why Live Voice Demos Overflow 3 Minutes (And How We Fix It)
In a normal pitch, 3 minutes = ~400 words. In a **live voice-AI demo**, **WebRTC connect + VAD + the patient speaking takes ~50 seconds of wall-clock time.** That leaves **only ~115 seconds (~225 words max)** for you to speak!
- **Rule 1:** Click **Start Video Call BEFORE your 3:00 starts** (already connected, Spacebar PTT or muted mic) — saves 8–10 seconds immediately.
- **Rule 2:** Do **ONE continuous 65-second call with Thomas (only 2–3 short exchanges)**. Do **NOT** disconnect and start a second live WebRTC call mid-pitch! Show persona switch visually in 3 seconds (or let Slide 2 carry the contrast metric).
- **Rule 3:** Use the built-in 2-slide fullscreen deck at `http://localhost:8000/static/pitch.html` (`web/pitch.html`) so **the slides show 15 engineering details visually in 2 seconds** while you say **one punchy sentence per slide**.

---

## Fast 2:40 Flow (~220 Spoken Words + ~50s Patient Audio = 2:40 Total, 20s Buffer)

| Wall Clock | Screen (Samarth = Operator) | What Kartik Says (~220 words total!) |
| --- | --- | --- |
| **Pre-start** | Tab 1: `http://localhost:8000` (`125%` zoom), **already in active call** with Thomas (`Coach` tab open so Trust bar + Tiers show).<br>Tab 2: `http://localhost:8000/static/pitch.html` (`F` fullscreen). | *(Ready on mic)* |
| **0:00–0:10**<br>*(10s)* | Thomas breathing live on screen. | *"Standard AI patients dump their textbook chart on turn one. Real patients say 'it's probably nothing.' Meet Thomas—live."* |
| **0:10–0:32**<br>*(22s)* | **Turn 1 (Jargon + Tier-2 Bluff):** Watch `Coach` trust bar dip + Thomas furrow brow (`puzzled`). | **Ask Thomas:** *"Morning Thomas—any exertional angina, and do you smoke?"*<br>*(~12s: Thomas asks what angina means in plain English & bluffs smoking: "Now and then.")* |
| **0:32–1:02**<br>*(30s)* | **Turn 2 (Empathy + Tier-2/3 Unlock):** Watch Trust cross `θ₂` & `θ₃` ticks; 3D lip-sync (`M/B/P` visemes) & expression soften. | **Ask Thomas:** *"Sorry—chest tightness on the stairs. That sounds scary, take your time. How much is 'now and then', and what worries you most?"*<br>*(~16s: Thomas opens up—"20 a day for 30 years"—and reveals Tier-3 secret fear: father died of a heart attack at 58.)* |
| **1:02–1:22**<br>*(20s)* | Operator clicks **Finish Call**, flashes **Emma 45F** in dropdown (instant `0s` meshopt 3D swap!), then clicks **🏥 Patient Chart → ⬇ FHIR R4**. | *"Exact same sealed case cast onto Emma swaps 3D avatar and personality in zero seconds. We also built **SPIKES bad-news** visits and timed **OSCE exams**—and one click exports an **HL7 FHIR R4** bundle flagging minimised answers."* |
| **1:22–1:55**<br>*(33s)* | Switch to Tab 2 → **Slide 1 (`pitch.html` #1: Architecture)**. | *"How did we stop Thomas from leaking his diagnosis? **Architectural separation.** Browser RNNoise and our 52-blendshape Avatar SDK stream WebRTC audio to OpenAI Realtime—which **never sees hidden facts**. Every turn, our Python **Patient Engine** gates Tiers 1-to-3 via a 3D Trust Vector, injects `'facts for this reply only'`, and validates against contradictions."* |
| **1:55–2:30**<br>*(35s)* | Press `→` → **Slide 2 (`pitch.html` #2: Proof + Avelios OS Flywheel)**. | *"And we proved it beyond one lucky run: **0 out of 60** secret leaks versus 36 for a single prompt, and PriMock57 human timing. In our **Teacher Studio**, faculty import hospital **FHIR charts** into de-identified **Patient Twins**, certified by **5 adversarial bot doctors**—**10 out of 10 passed with zero hallucinations**. Every student gets an 11 pm patient, and every call benchmarks **Avelios's AI scribe**."* |
| **2:30–2:40**<br>*(10s)* | Stay on Slide 2 (or flip back to Thomas). | *"Other bots answer questions. Ours decides if you've earned the answer. Thank you."* |
