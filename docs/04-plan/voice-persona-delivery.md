# Persona-driven voice delivery (2026-11-28)

Owner: Person A. Code: `vip/delivery.py` (engine), `vip/data/voice_traits.json` (dials),
`POST /api/voice/plan` (`vip/server.py`), `startLive` in `web/app.js`. Tests: `tests/test_delivery.py`.

## Problem

After the latency fixes the patient always did the same thing: pause, then "uh...", then answer.
A fixed rhythm is a pattern a jury hears within a minute. Real speakers vary how they open, how long
they wait, where they stress and how much they say, and that variation depends on who they are.

## Design

Each reply gets its own **plan**, sampled from the persona's traits and the conversation state:

| Part of the plan | Driven by | Basis |
| --- | --- | --- |
| Gap before the first sound | real distribution, × persona (anxious −15%, bluffer +20% on sensitive) | PriMock57: median 517 ms after a question ([turn-gaps](../05-research/turn-gaps.md)) |
| Opener: direct · uh · um · well · echo · oh · sigh · laugh · deflect | weights from anxiety, bluff, humour, trust, topic; never the same twice in a row, rarely within 3 | "um" before long delays, "uh" before short ones (Clark & Fox Tree 2002) |
| Prosody (≤ 2 cues): stress the key word; pitch up and faster on worry (anxious); flat and quick then trail off (bluffer); relaxed/low; one mid-sentence "uh" or restart | anxiety, bluff, topic | anxiety raises pitch and rate (Scherer); focus accent on new information |
| Length | verbosity, openness, trust (+ noise) | engine plan: "introvert trims, anxious rambles" |
| Guard | current trust (low/medium/high) | engine plan: trust gates disclosure |
| Vocabulary | `vocabulary` < 0.4 → everyday words only | brief: lay language |

The plan becomes one short system note, "DELIVERY FOR THIS REPLY ONLY: ...", sent right before
`response.create` and deleted after `response.done`. The session prompt says to follow it for that
reply only. The realtime model has no SSML, so pitch and stress are steered by these instructions.

**Latency:** the plan costs nothing on the reply path. When the doctor stops talking (or presses
Space), the client fetches all 8 variants (sensitive × empathy × jargon); when the transcript arrives
it picks one locally with patterns sent by the server (measured: transcript → `response.create`
1–17 ms). The engine itself takes ~0.05 ms per plan.

## Integration contract (for metrics and the patient engine)

`Traits` (0..1, stable per persona): `trust_start`, `bluff`, `vocabulary`, `openness` (names from
[patient-engine-from-resume-pipeline.md](patient-engine-from-resume-pipeline.md)) plus delivery-only `anxiety`, `humour`,
`verbosity`, and `voice`, `delivery`.
Layering: `voice_traits.json` ← the persona in `personas.json` (any Traits-named key, top level or
under `"vector"`; `tts_instructions` → `delivery`) ← request `traits` overrides.

`State` (per consultation, echoed by the client): `trust`, `last_opener`, `turn`, `history`.
The engine (Person B) can own trust by sending `state.trust`; until then `update_trust` applies
+0.06 for empathy and −0.05 for jargon.

```http
POST /api/voice/plan
{"patient": "anxious", "question": "Do you smoke?", "state": {...}, "traits": {"bluff": 0.9}}
-> {"directive": "...", "gap_ms": 612, "opener": "sigh", "sensitive": true, "state": {...}, "traits": {...}}
{"variants": true, ...} -> {"variants": {"000": plan, ..., "111": plan}, "patterns": {...}}
```

Every plan is saved in the session log (`plans`: opener, gap, trust, sensitive) for evaluation.

## Research and code behind it (citations from memory, not reopened: unverified)

- Clark & Fox Tree (2002), "Using *uh* and *um* in spontaneous speaking", Cognition: fillers signal
  upcoming delay, "um" longer than "uh".
- Fox Tree (1995); Bortfeld et al. (2001): disfluency rates around 6 per 100 words in spontaneous
  speech, higher under load: our mid-sentence filler probability rises with anxiety.
- Scherer (2003), vocal affect expression: anxiety/fear → higher pitch, faster rate.
- Stivers et al. (2009) PNAS; Kendrick & Torreira (2015): turn gaps, longer for dispreferred answers.
- PatientsWithPersonality (MIT, ML4H 2026; [code read](../05-research/github-repos.md)): HEXACO
  persona dials; our `bluff` ≈ low Honesty-Humility, `anxiety` ≈ Emotionality, `openness`/`verbosity`
  ≈ Extraversion.
- PriMock57 (CC BY 4.0): measured gaps (verified, ours).

## Next

- Listen and tune weights in `_opener_weights` and the prosody cues per persona.
- When Person B's engine lands: send its `trust` in `state` and its persona vector in `personas.json`.
- If directives are followed too literally ("Uh" in a stiff way), soften wording in `OPENERS`.
