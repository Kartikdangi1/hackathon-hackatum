# Architecture slide: 1-minute spoken script (2026-11-29)

About 150 words, about 60 s at a calm pitch pace. Point at each layer as you say it.

1. **Experience:** "The student sees a live video call with Emma, or types if they prefer. She's a real 3D model: a portrait baked onto a rigged head, with lip-sync on every word."
2. **Server:** "Voice runs over WebRTC on OpenAI's realtime model, so you can interrupt her like a real person. One model hears the doctor and speaks as Emma, steered by our engine every turn. Every turn is logged, so next visit she remembers you."
3. **Patient engine (the core):** "Before Emma says anything, our engine decides what she's allowed to say. Facts sit behind three trust tiers: be rude and she hides her smoking; earn trust and she tells you about her father's heart attack. A validator checks every reply, so she never invents a number or a person."
4. **Data:** "All of it comes from one case ledger: the only source of truth."
5. **Before / After:** "Cases come from real FHIR records, certified before use. After the visit: a grade, OSCE marking, and the history exported back as FHIR."
