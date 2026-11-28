# State of the code (review 2026-11-28)

Branch `personas`. Qwen TTS is parked on `qwen-tts-parked` (commit ba11223) and removed here. After removal:
`pytest` 26 passed / 5 skipped (venv with fastapi), text mode unchanged. No OpenAI key in this environment, so
**nothing hosted was run**: no Realtime, no LLM classifier, no live voice. Scores for those parts are from reading code.

## What works (verified by running vs only read)
| Thing | Status |
|---|---|
| Web server (`uvicorn vip.server:app`, fake mode) | RAN: `/`, `/static`, `/api/config`, `/api/patient_turn` (opening line + stub), `/api/realtime/session` (fake secret) all 200 |
| Web realtime voice (WebRTC, semantic VAD, barge-in, transcript, post-hoc `tag_facts`) | READ ONLY. Needs `OPENAI_API_KEY` + browser |
| Web text/auto/browser-speech modes with a real LLM | READ ONLY |
| Persona engine `list`, `human`, `auto`, `replay`, `bench` (offline) | RAN, all work. Bench: ~0.06 ms/turn (offline, no model) |
| Persona engine with hosted classifier (`ChatProvider`), `--patient-backend pwp` | READ ONLY (PWP needs an external checkout) |

## A) Web stack: how it works
Browser asks `/api/realtime/session`; server mints an ephemeral secret (`llm.realtime_secret`) with **all case facts
in the instructions** (`prompts.patient_instructions`); browser opens WebRTC straight to OpenAI. **No tools.** Facts
disclosed are tagged afterwards by a second LLM call. One case (`chest_pain`, 17 facts), 2 patients, 2 doctors.
Gating is prompt-only ("tier 1/2/3, reveal when…"). Server is stateless.

## B) Persona engine: how it works
Patient text is **authored, not generated** (v0): `Patient.reply` matches fact aliases (substring) or asks an LLM to
classify the topic, then returns the fact's pre-written `answer`. Gating = `rule` (open/asked/sensitive/unknown),
`min_turn`, `requires_privacy`, `max_facts` per persona. Rapport (-2..2) moves only on a few keyword phrases and only
changes a prefix and pause. 3 cases (11/10/11 facts), 10 patient styles, 4 doctors. State is `PatientState`, held in
`Consultation` behind a lock; turns are idempotent by `turn_id`.

## Scores (0-10; hosted parts estimated from code, not measured)
| | Naturalness | Med. consistency | Personality | Working demo |
|---|---|---|---|---|
| A Web | 7: speech-to-speech, barge-in, semantic VAD (unmeasured) | 4: prompt-only gating; `unknown_policy` tells the model to "answer with a plausible negative", i.e. invent | 6: two distinct prose personas + voices on the same case | 6: UI works; live voice needs key; auto-stops at 10 min |
| B Engine | 3: text only; stock "Could you ask me a little differently?" for anything off-list | 9: only authored text can be said; gating deterministic | 3: styles differ by a prefix + fact count; same sentences | 3: CLI only, no audio, no UI |

## Biggest gaps and bugs
1. **No stack is both safe and natural.** A is fluent but can invent; B cannot invent but is wooden and evasive.
2. B's coverage is thin: 11 facts per case. Verified: "any family history?" and "do you smoke?" on `asthma` give the generic deflection offline. Online the classifier helps, but only for the same 11 topics.
3. B personality barely exists in the output (`PREFIX` table in `patient.py`). HEXACO is only used by the PWP backend.
4. `engine._commit` never passes `portray=False`, and `first_speakable_ms == total_ms` (no real streaming; verified `engine.py:122`).
5. A: `/api/patient_turn` with an unknown case returns a raw 500 (verified); no error handling around LLM calls; disclosed-fact tracking lives only in the browser (`state.facts`).
6. Uncommitted work on `personas`: PWP (5 files, ~770 lines + edits to engine/patient/schemas/`__main__`) is untracked/unstaged. Commit or park it before the demo.

## Delete / reduce risk
- `llm.TEXT_MODEL` (unused). `reference/vip_patient.py` (untracked Qwen prototype, now moot).
- Two persona/case systems with different ids; `vip/data/*` vs `vip/personas/data/*`. Pick one before the demo.
- PWP backend + `compare.py` if not used in the demo.

## Plan check: Realtime = voice + personality only; tool `ask_patient_memory(question)` -> engine
**Feasible, and it fixes gaps 1-2 on the facts side.** Per OpenAI's Realtime docs (not tested here): session accepts
`tools`; model emits `response.function_call_arguments.done`; client replies with `conversation.item.create`
(`function_call_output`) then `response.create`. Because audio is browser-to-OpenAI WebRTC, the **browser** must relay the
call to our server, so the server stays out of the audio path (good).

Files and functions:
- `vip/llm.py` `realtime_secret`: add `tools` + `tool_choice` to `session`.
- `vip/prompts.py`: new persona-only instructions (no `_fact_lines`, no case facts) plus "say only what the tool returns".
- `vip/server.py`: `realtime_session` creates a `Consultation` (engine) per live session and keeps it in a dict; new `POST /api/patient/memory {session_id, question}` -> `Consultation.respond(TurnInput(...))`, return `patient_utterance`.
- `web/app.js` `dc.onmessage`: handle the function-call event, POST, send output + `response.create`. Show disclosed facts from the engine's `selected_facts` instead of `tag_facts`.
- `vip/personas/engine.py` `_commit`: pass `portray=False` (the Realtime model supplies personality; otherwise "Um, okay." is doubled).
- Persona prose: engine `PatientPersona` has only a short `voice_style`; write the personality text for the 10 styles (or reuse `vip/data/personas.json` prose). Biggest unfunded task.

Latency cost per tool call (estimate, unmeasured): engine 0.1 ms on keyword hit; ~300-600 ms if the classifier LLM is needed;
browser to server ~5-50 ms; plus a second Realtime generation after the tool output. Expect **+0.6 to 1.2 s** per factual
question over plain Realtime. Mitigate with a filler instruction ("say 'hm, let me think' while calling") and by widening aliases.

What could break:
- Model paraphrases the question into the tool arg: rapport phrases ("take your time") and aliases are lost. Better: send the input-audio transcript, though it can arrive after the call.
- Model embellishes the returned text and invents facts. Needs a hard instruction and a check on its transcript.
- Barge-in: user interrupts, response is cancelled, but the engine already marked the fact disclosed.
- `max_turns` (20) ends the engine session mid-conversation; unique `turn_id` per call; session dict never cleaned.
- Unknown-topic questions now get the stock deflection spoken in character; needs better `unknown` answers per case.
- Ephemeral key and `/api/patient/memory` are unauthenticated (accepted for local demo).

Better idea, if time is short: keep plan as is, but let the tool return **structured** data (`allowed_facts`, `forbidden`, `rapport`)
and let Realtime phrase it, so personality shows in wording, not just prefixes. This needs `Patient.reply` to expose chosen facts (it already returns `selected_facts`).
