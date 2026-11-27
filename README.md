# VIP – Virtual Interview Patient (hackaTUM 2026, Avelios challenge)

v0: a voice-first simulated patient for history-taking practice, with configurable patient and
doctor personas.

## Run

```bash
pip install -r requirements.txt
export OPENAI_API_KEY=...        # the capped key from Avelios (ask on Discord)
uvicorn vip.server:app --port 8000
```

Open http://localhost:8000 in Chrome and use a headset mic. Without a key the app runs in offline
mode with stub replies, so the UI and tests still work.

| Mode | What happens | Latency path |
| --- | --- | --- |
| **Live voice** | You are the doctor; speak to the patient | Browser ⇄ OpenAI realtime model over WebRTC; no audio through our server |
| **Auto demo** | AI doctor persona interviews the AI patient, two voices | Text turn (chat model) → TTS with emotion instructions |
| **Text fallback** | Type questions; optional spoken reply | Text turn → TTS |

The right panel shows voice-to-voice latency (end of your speech → first patient audio, P50/P95)
and which case facts the patient has disclosed (text and auto modes).

## How it works

- `vip/data/case_chest_pain.json`: the case is the single source of truth. Each fact has an id, a
  tier (1 surface, 2 minimised first, 3 hidden until warmth or the right question), an optional
  minimised answer, and an unlock rule. Plus the patient's vocabulary (terms he does not understand).
- `vip/data/personas.json`: 2 patients (dry-humoured downplayer, anxious catastrophiser) on the
  **same** case, and 2 doctors (thorough/empathetic, rushed/jargon). Each persona has a voice and
  TTS emotion instructions.
- `vip/prompts.py`: builds patient and doctor instructions from case + persona; the same patient
  prompt drives voice and text modes.
- `vip/server.py`: FastAPI. `/api/realtime/session` mints an ephemeral key (semantic or silence
  VAD, barge-in on); `/api/patient_turn` returns `{speech, fact_ids}`; `/api/doctor_turn`;
  `/api/tts`; `/api/log` saves sessions to `logs/` for evaluation.
- `web/`: one static page, no build step.

Models are set by env vars: `VIP_REALTIME_MODEL` (default `gpt-realtime`), `VIP_TEXT_MODEL`
(`gpt-4.1-mini`), `VIP_TTS_MODEL` (`gpt-4o-mini-tts`), `VIP_TRANSCRIBE_MODEL`. Check what the
Avelios key allows and change them there.

## Status

- Tested: the server API and the web client end to end in offline mode (`pytest`, headless browser).
- **Not yet tested against the real OpenAI API** (no key in the build environment). First thing to
  do with the key: start live voice, check WebRTC connects, read the latency panel.
- Disclosure is prompt-enforced in v0. The validator (reject replies whose `fact_ids` are not
  unlocked) is the first v1 task.

## Work split for two people

The contract between the two halves is the API above plus the JSON schemas in `vip/data/`.
Either person can work without blocking the other.

| | Person A: voice and demo | Person B: patient engine and evaluation |
| --- | --- | --- |
| Owns | `web/`, `/api/realtime/session`, `/api/tts` | `vip/data/`, `vip/prompts.py`, `/api/patient_turn`, `/api/doctor_turn`, `logs/` |
| Day 1 | Connect live voice with the real key; measure P50/P95; tune VAD (semantic vs silence, eagerness, ms) in a noisy room | Mentor-review the case; expand facts with negatives; tune the two personas until they clearly differ |
| Day 1–2 | Persona-matched filler while the patient thinks; patient emotion per state via TTS instructions; interruption handling | Fact validator outside the LLM; write-once ledger of what was said; false-premise and jargon handling |
| Day 2 | Debug panel for judges (facts unlocked live in voice mode via transcript tagging); record a backup demo video | Evaluation harness: doctor personas × patient personas × N runs → contradiction, leak, unlock, false-premise, persona-ID metrics with confidence intervals |
| Demo | Runs the live voice part | Shows the metrics dashboard and persona contrast |

Shared: one 15-minute sync every 3 hours; never change a JSON field name without telling the other.
