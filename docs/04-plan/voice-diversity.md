# Voice diversity: a distinct voice per patient, no two replies alike (2026-11-28)

Owner: Person A. Code: `vip/voices.py`, `vip/data/voice_catalog.json`, wired in `vip/delivery.py` and
`vip/llm.py`. Tests: `tests/test_voices.py`. Builds on [voice-persona-delivery.md](voice-persona-delivery.md).

Tags: **[V]** verified (our own live API check or measurement), **[M]** memory or search summary, source
page not opened, **[H]** hypothesis or design judgment. **Nobody has listened to this yet**: no realtime
audio or TTS was generated (cost).

## Why

Two voices and one set of prosody cues means every patient a teacher adds sounds like one of two men,
and a long visit sounds uniform. Diversity needs two layers: *who is speaking* (stable) and *how they
sound right now* (moving, but never enough to sound like someone else).

## What the API allows

| Fact | Tag |
| --- | --- |
| `gpt-realtime` session mint accepts `alloy ash ballad cedar coral echo marin sage shimmer verse`; rejects `fable onyx nova` | [V] minted one client secret per voice |
| `session.audio.output.speed` accepts 0.25–1.5 (0.2 and 1.6 rejected); default 1.0 | [V] |
| No `session.audio.output.pitch` (unknown parameter); `temperature` also rejected ([voice-model-choice.md](voice-model-choice.md)) | [V] |
| `session.update` changes `speed` mid-session (checked with no response and no audio: 1.05, then 0.93) | [V] |
| Speed can change only between model turns, not during a response; the voice is locked once the model has produced audio | [M] [API reference](https://developers.openai.com/api/reference/resources/realtime/subresources/client_secrets/methods/create) |
| `speed` changes playback rate only, not how the model composes speech, so pace also needs words | [M] [realtime prompting guide](https://developers.openai.com/cookbook/examples/realtime_prompting_guide) |
| OpenAI recommends `marin` and `cedar` for quality | [M] |
| A voice does not guarantee a regional accent; accents are steered by instructions | [M] [voice prompting](https://developers.openai.com/api/docs/guides/voice-prompting) |
| Instructions can steer pace, tone, energy. How well they steer age, breath, creak (vocal fry), tremor, accent is **untested here** | [H] |

**Voices.** We found no official description of gender, age or timbre. The gender, age, energy and
warmth values in `voice_catalog.json` are starting guesses for automatic assignment [H] (male: ash,
ballad, cedar, echo, verse; female: coral, marin, sage, shimmer; neutral: alloy). The earlier "coral,
shimmer, sage sound female" is also by reputation. **Listen to each once and correct the numbers.**

## Evidence for the variation

| Effect used | Basis | Tag |
| --- | --- | --- |
| Older: slower, more pauses, less stable voice (jitter; heard as tremor, breathiness, hoarseness) | [age and voice review](https://pmc.ncbi.nlm.nih.gov/articles/5832520), [JSLHR 2019](https://pubs.asha.org/doi/10.1044/2019_JSLHR-19-00099) | [M] |
| Anxiety: higher pitch, faster rate | Scherer 2003 | [M] |
| Fatigue: **the literature does not simply say "quieter and lower"**. Vocal fatigue from heavy voice use tends to *raise* loudness and f0 ([review](https://pmc.ncbi.nlm.nih.gov/articles/PMC5409880)) | Our "late in the visit" effect (less energy, slower, tired breath) models a tired, unwell person in a long consultation, not vocal-load fatigue | [H] |
| Neighbouring turns are correlated: drift is a random walk, not independent noise | design | [H] |
| Lombard effect (louder, higher in noise): **not used**, the model gets no room-noise level | | [H] |

## Design

### Identity layer (per persona, stable all visit)

- **Base voice**: the persona's `voice` if set, else the best fit of the right gender: distance in age,
  energy vs `anxiety`, warmth vs `openness`. Using a voice another patient has costs most, using an
  AI doctor's voice (coral, echo) costs less than that, so a doctor's voice is taken before any repeat.
  Hand-set voices are reserved first and the rest assigned in file order, so **appending a patient
  never changes the others**.
- **Base speed**: `1 + 0.10 × (anxiety − 0.5)` + age (young +0.03, older −0.015, elderly −0.07) + a
  personal ±0.015, kept in 0.90–1.10. Narrow because speed is only playback.
- **Identity notes**: age, age quality, accent, timbre (register, texture, habit). Picked by a SHA-256
  of the id (same on every run); any can be set by hand. Two patients who must share a voice still
  differ in notes and usually in speed.

Shipped: downplayer = ash, 0.97, dry and gravelly, low; anxious = verse, 1.02, thin and tight, high.
Examples computed for new patients: woman 76 → sage, 0.90; man 26 (anxiety 0.7) → cedar, 1.04.

### Variation layer (per reply)

| Driver | How it moves | Effect |
| --- | --- | --- |
| Arousal | starts at `anxiety`; each turn 60% old + 40% target. Sensitive topic raises it (more if anxious), empathy and trust lower it | above own normal: faster, more energy, higher pitch; above 0.65: quick breaths, tight voice |
| Fatigue | 0 until turn ~30 (age 26), ~23 (58), ~16 (76), then rises over 30 turns | slower, quieter, flatter, tired breath, creak |
| Trust | engine or `update_trust` | high: warmer, fuller; low: guarded, clipped, flatter |
| Drift | random walk, keeps 60% each turn | small pace, energy and pitch changes with no jumps |

Each directive gets **one or two** cues ("Your voice right now (still clearly the same voice, only
slightly changed): ..."), each with two phrasings; the previous reply's cues are down-weighted. If the
plan already has a worry cue that sets the pace, no pace cue is added. This replaces the two old
generic pace cues. Plans also return `speed` (base ±2.5%) and `voice_levels` (pace, energy, pitch,
arousal, fatigue) for evaluation. Memory travels in `state.voice`, which the client already echoes
back, so no client change is needed for the cues.

## Latency

Nothing new on the reply path: identity goes into the session config once; cues ride in the directive
already sent before each reply (about 25 more words of input). All 8 variants take about 0.5 ms to
plan [V, measured in the container]. Whether the longer prompt changes model latency is unmeasured [H].

## Wiring

- `delivery.py` calls `voices.hydrate()` on import: a patient without `voice` / `tts_instructions` gets
  them filled in memory, so `server.py` works unchanged.
- `llm.realtime_secret` → `realtime_session_config`: finds the patient from the voice id plus the
  verbatim `tts_instructions` in the prompt, appends the "YOUR VOICE" block and sets base `speed`.
  A test through `/api/realtime/session` guards this: if the server stops copying `tts_instructions`
  word for word, identity and speed would drop out.
- `llm.tts` (auto demo, text mode) appends the identity notes for patients. No `speed` is sent to TTS.

### Update 2026-11-28 (later)

- Per-reply `speed` is now wired in `web/app.js` `respond()` (session.update before response.create).
- Catalog gained `accents` (10 regional pools; hash-picked for new patients; downplayer = Northern English,
  anxious = Bavarian-German English), `emotions` (anxious/sad/pain/guarded/relieved/embarrassed: directive +
  speed nudge), `disfluency` (light/some/lots, scaled by anxiety, low trust, age >= 65). Emotion is inferred
  from voice levels or passed as `state.emotion` (avatar names like `in_pain` map via `avatar_emotions`).
- Voices: downplayer = ash, anxious = verse; AI doctors thorough = coral, rushed = echo (all four differ; test).
- Browser-speech fallback: per-persona pitch/rate and male/female voice pick instead of round-robin.
- Sample clips (gpt-4o-mini-tts, about $0.01): `logs/voice_samples/*.mp3`. Not yet listened to.

### (Done, kept for history) per-reply speed in the live client

Base speed already applies. The per-reply `plan.speed` needs one line in `web/app.js`, inside
`respond(plan)`, in the `if (plan)` block, before `response.create` (not edited here: another session
owns that file). No round trip: it is one more data-channel event.

```js
if (plan.speed && !patientTalking) send({ type: "session.update",
  session: { type: "realtime", audio: { output: { speed: plan.speed } } } });
```

Add `speed: plan.speed` to the `state.plans.push({...})` entry to log it. Not tested in the browser.
No `server.py` change is needed.

## How to add a voice or a patient

**New patient** (`personas.json`, restart the server). Voice settings are optional:

```json
{"id": "frail_widow", "label": "Frail widow", "style": "...", "disclosure": "...",
 "age": 76, "gender": "female", "vector": {"trust_start": 0.5, "anxiety": 0.4, "openness": 0.7}}
```

Optional overrides: `"voice": "sage"`, `"speed": 0.92`, `"tts_instructions": "..."`,
`"voice_profile": {"accent": "...", "texture": "...", "register": "...", "habit": "...", "age_note": "..."}`.

This sets only the **voice**. Name, age, sex and facts in the prompt and the avatar still come from the
case file (Thomas Berger, 58, male): a woman of 76 also needs her own case or identity override.

**New API voice**: add it to `voices` in `voice_catalog.json` with gender, age, energy, warmth, after
minting a session with it. Age bands and timbre word pools are in the same file. Changing pools or the
catalog can move automatic assignments; pin `voice` for patients that must stay.

## Next (by ear)

1. Listen to all 10 voices; correct the catalog; A/B `ballad` and `cedar` against ash and verse.
2. Check that identity notes do not make the model act or put on an accent; shorten them if so.
3. Check cues such as creak, wobble and caught breath: keep what is audible and natural.
4. Apply the `app.js` line and check that 2.5% speed steps are not heard as jumps.
5. For evaluation: compare `voice_levels` in plans with measured pitch and rate of recorded replies.
