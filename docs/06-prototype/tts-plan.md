# PLAN: Qwen3-TTS voice output

Status: Phase 1 only. No code changed. Source: Haiku explore pass; line refs not yet re-verified by me.

## Blocker
`reference/vip_patient.py` does not exist (no `reference/` dir, nothing on disk). Qwen protocol below
comes from your task description only. Please add the file or confirm the description is enough.

## Architecture (two stacks)
- **CLI persona engine** `vip/personas/`: `__main__.py` (subcommands human/auto/replay/bench) -> `engine.py`
  Consultation (state, `_commit`) -> `patient.py` `Patient.reply` -> `PatientReply.chunks` ->
  `TurnResponse.patient_utterance` (engine.py:115) -> `__main__._display/_execute`.
  v0 patient text is authored case text; the LLM only classifies asked topics. No generation call.
- **Legacy web server** `vip/server.py` (FastAPI) + `vip/llm.py` `chat_json`: LLM writes `speech`
  (non-streaming JSON), browser plays OpenAI TTS (`/api/tts`) or speechSynthesis. Stateless; `vip/data/*`.
- Different persona/case IDs between the two. Not shared.

## Hand-off point
- CLI: in `__main__._display` / `_execute`, where `patient_utterance` (or `chunks`) is printed.
- Replies are NOT truly streamed: engine.py:149-157 builds the full reply then chunks it. For TTS we send the
  chunks (phrase-sized already) as soon as the turn returns. No token streaming exists to hook into.
- Code is async (httpx, asyncio); `Consultation` has a lock.

## State -> voice
No `emotion` or `trust` fields exist. Available: `PatientPersona.style` (10 values), `voice_style`,
`speech_rate`, `pause_ms`, `expression`, HEXACO (unused at runtime), and `PatientState.rapport` (-2..2),
`disclosed` count. Mapping: trust := rapport.

`tts/voice_style.py: instruction(persona, state) -> str`, a pure function:
base text by `style` (anxious: "nervous, fast, hesitant, slightly shaky"; reserved: "quiet, guarded, short";
frustrated: "clipped, irritable"...) + modifier by rapport (<=-1 guarded/tense, 0 neutral, >=1 warmer/relieved)
+ `voice_style`/`speech_rate` hints. One table at the top of the file for tuning.

## Files
- ADD `tts/__init__.py`, `tts/qwen_tts.py` (`speak_stream(chunks, voice, instruction) -> Timings`; websockets
  is already a dependency; env `DASHSCOPE_API_KEY`, `QWEN_TTS_URL`, `QWEN_TTS_MODEL`, `QWEN_TTS_VOICE`;
  logs `session.updated` to show whether `instructions` is accepted; saves per-turn WAV to `out/tts/`;
  never raises, falls back to text).
- ADD `tts/voice_style.py`, `scripts/tts_bench.py` (5 lines x anxious/guarded/relieved, median/worst TTFA).
- EDIT `vip/personas/__main__.py`: `--tts qwen|none` (default none), open WS in parallel with the classify
  call, hand chunks to TTS, print one-line latency (first token n/a for v0; time-to-first-audio; total).
- EDIT `.env` docs only (no key in code).
- Untouched: engine, patient, schemas, server, web.

## Decisions needed
1. Which stack is the demo? Plan assumes the CLI persona engine. If the web server is the demo, audio must go
   to the browser instead (new `/api/tts/qwen` endpoint proxying PCM/WAV) and true LLM streaming is possible there.
2. Provide `reference/vip_patient.py`, or accept the protocol from the task text.
3. Server path has no persona state (client holds history), so voice instruction there would use `style` only.

## Risks noticed (not fixing)
- `/api/log` writes unsanitized `mode` into a filename; `/api/realtime/session` hands out ephemeral keys unauthenticated.
- `llm.chat_json` retries on any 400; no try/except in server -> raw 500s.
- Dead code: `TEXT_MODEL`; HEXACO unused; `PWPPatient.reply` drops kwargs.
- Your cost rules (history cap ~10, reply cap ~120): llm.py default cap is 300 (`VIP_MAX_REPLY_TOKENS`);
  server history cap unverified.

Waiting for your OK.
