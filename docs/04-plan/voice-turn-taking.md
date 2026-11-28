# Live voice turn-taking: design from first principles (2026-11-28)

Owner: Person A (Kartik). Code: `web/app.js` (`startLive`, `turnKind`), `Live` in `vip/server.py`,
`realtime_secret` in `vip/llm.py`.

## What the logs showed

| Test | Setup | Problem |
| --- | --- | --- |
| 1 (`20261128-001130`) | semantic detector "auto", server replies + interrupts | slow; replies to noise; patient cut off mid-sentence |
| 2 (`20261128-001936`) | silence detector 500 ms, server replies + interrupts | "never waits, too fast": every pause answered in ~250 ms; 4 replies to empty "…" turns and a Korean "어"; transcripts "TypeScript", "pat history" |

The model itself was never the bottleneck (230–310 ms). The turn decision was.

## Principles

1. **Silence is not the end of a turn.** People wait when a sentence is unfinished and answer quickly
   when it is finished.
2. **Only words earn a reply.** Breath, noise, coughs and "um" get nothing.
3. **Human gap ≈ 0.5–1 s**, longer for a patient thinking it over; 250 ms feels like a machine
   jumping in.
4. **Barge-in should be graceful**: soften at once, stop only if the doctor really said something.

## Design

- The realtime session no longer replies or interrupts on its own (`create_response` and
  `interrupt_response` false). The server's silence detector (550 ms, threshold 0.6) only cuts the
  audio into turns and transcribes them.
- On each transcript the browser decides (`turnKind`):
  - **noise** (no English words, or only fillers): delete the item so the model never sees it; no reply.
  - **incomplete** (ends in "a / the / and / your / ..." or "..."): wait up to 1.8 s for more speech;
    the next fragment is appended and answered together.
  - **complete** (a question, or anything else): `response.create`.
- Waiting for the transcript adds roughly 0.3–0.6 s: that is the human gap, for free.
- Barge-in: when the doctor starts speaking during a reply, the patient's voice drops to 30% at once;
  if the transcript is real words, the reply is cancelled and the patient answers the new turn;
  if it was noise, volume returns.
- Transcription is forced to English with a medical prompt (fixes "어", "TypeScript").
- Voice-only patient rules (no facts after fillers, never volunteer, one fact per answer) are
  appended to the prompt in `/api/realtime/session`.
- Latency panel: "you stopped → patient audio" = silence + transcript + model.

Verified: session config accepted by the live API; classifier on 14 transcripts from the logs;
simulated event flow (noise, unfinished, barge-in, hold). **Not yet verified by ear.**

## Tuning knobs and next steps

- `HOLD_MS` (1800) and the filler / open-end word lists at the top of `web/app.js`.
- Silence ms (left panel): 450–700. Lower now costs little, because noise and unfinished turns are filtered.
- `auto_respond: true` in the session request restores the old server-driven behaviour.
- If unfinished sentences still get answered: replace the word heuristic with the open smart-turn
  model (see `../05-research/github-repos.md`).

## Push-to-talk test mode (optional, 2026-11-28; default is hands-free for the live demo)

"Talking: hold Space to talk". The session has no turn detection (`vad: "none"`); the mic track is
enabled only while Space (or the big button) is held; release + 200 ms tail = `input_audio_buffer.commit`
+ `response.create`. Space while the patient talks cancels his reply (barge-in). Presses under 300 ms
are ignored. Removes every phantom turn, so voice and persona can be judged on their own. "Hands-free"
keeps the transcript-gated design above.

Delivery: `HUMAN_DELIVERY` in `vip/server.py` makes the patient start most answers with a short,
varied hesitation ("Uh...", "Hm, well...", a sigh), restart sentences now and then, and sound more
stressed near his heart or his father, plus the persona's own voice notes (`tts_instructions`).
Verified: session accepted by the live API; simulated hold/release/barge-in. Not yet by ear.
