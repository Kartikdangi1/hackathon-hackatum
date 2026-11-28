# Anamnesis

Anamnesis is a medical education platform for practicing clinical interviewing with virtual patients. The existing VIP simulation engine powers the student interviews and educator laboratory.

Open the local app at **http://localhost:8000**. Students can choose a specialty and start an interview. Educators can manage case pools and open the laboratory. Set `ANAMNESIS_EDUCATOR_CODE` or read the generated educator code from the Uvicorn startup log.

See [the Anamnesis handoff](docs/06-prototype/anamnesis.md) for routes, persistence, the optical renderer and verification.

## Run with Docker (recommended)

Needs Docker Desktop. One command builds the image, starts the app and opens http://localhost:8000:

```bash
./container.bash          # macOS (Intel and Apple Silicon), Linux
```

```powershell
.\container.ps1           # Windows 11
```

The first run asks once for `OPENAI_API_KEY` (and optional model overrides) and stores them in
`.docker/.env`, which is git-ignored. Flags: `-t` shell, `-b` rebuild, `-s` stop, `-d` delete,
`-r` change key/models, `--test` pytest in the container, `--bench` latency benchmark.
Code edits in `vip/` reload automatically. The microphone and WebRTC run in Chrome on your machine,
in Chrome rather than the container. Localhost permits microphone access. Details:
[`docs/08-setup/docker.md`](docs/08-setup/docker.md).

## Run without Docker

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

## How the VIP laboratory works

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
- `web/`: the public site, student and educator workspaces, and the simulation laboratory. FastAPI serves the prebuilt assets.

**No OpenAI key yet?** Patient replies can come from any OpenAI-compatible provider (local
open-source models via Ollama, or Groq, Gemini, OpenRouter, or any custom endpoint) and voice then
runs on the browser's built-in speech. Pick one with `./container.bash -r`; see
[`docs/08-setup/no-openai-key.md`](docs/08-setup/no-openai-key.md).

Models are set by env vars: `VIP_REALTIME_MODEL` (default `gpt-realtime`), `VIP_TEXT_MODEL`
(`gpt-4.1-mini`), `VIP_TTS_MODEL` (`gpt-4o-mini-tts`), `VIP_TRANSCRIBE_MODEL`. Check what the
Avelios key allows and change them there.

## Status

Current version and open items: [`docs/06-prototype/current-version.md`](docs/06-prototype/current-version.md).

- Tested: the server API and the web client end to end in offline mode (`pytest`, headless browser).
- Live voice tested with a real key (2026-11-28): it connects; the first test showed slow, phantom
  turns from the semantic turn detector and noise, now fixed by new defaults (retest pending).
  Next tasks: [`docs/04-plan/tasks.md`](docs/04-plan/tasks.md).
- Disclosure is prompt-enforced in v0. The validator (reject replies whose `fact_ids` are not
  unlocked) is the first v1 task.

## Project knowledge

Everything the team knows (challenge, ideas, plan, research, decisions) lives in [`docs/`](docs/README.md). Work split: [`docs/04-plan/work-split.md`](docs/04-plan/work-split.md).
