# Running VIP without an OpenAI key

Added 2026-11-28 because the Avelios OpenAI key has not arrived yet. Status: **verified** offline
(12 tests; container → stand-in OpenAI-compatible server on the host; auto demo and browser
live-voice loop in the page with a stubbed recogniser). **Not yet tried with a real provider key or
a real microphone.**

## What changes without an OpenAI key

| Part | With OpenAI key | Without it |
| --- | --- | --- |
| Patient/doctor replies, fact tagging | OpenAI chat model | Any OpenAI-compatible provider (`VIP_TEXT_PROVIDER`), or offline stubs |
| Spoken replies | OpenAI TTS with emotion instructions | Browser speech synthesis; each persona has its own pitch, rate and voice |
| Live voice | Realtime model over WebRTC, barge-in, ~1 s | Chrome speech recognition → text turn → browser speech. Turn-based, no barge-in, more delay |
| `--bench` | works | needs the OpenAI key |

The page shows a banner saying which mode it is in. Chrome's speech recognition sends the audio to
Google's speech service (free, no key). Use Chrome or Edge; Firefox has no speech recognition.

## Providers

Set with `./container.bash -r` / `.\container.ps1 -r`: leave the OpenAI key empty, then choose:

| `VIP_TEXT_PROVIDER` | Key | Default model | Notes |
| --- | --- | --- | --- |
| `ollama` | none | `llama3.2` | Open-source models on your own machine. Install Ollama on the **host** (not in Docker: on a Mac only the host gets the GPU), run `ollama pull llama3.2` (~2 GB) or `qwen2.5:7b` for better role-play. The container reaches it at `host.docker.internal:11434`. |
| `groq` | free at console.groq.com | `llama-3.3-70b-versatile` | Open-weight models, very fast; free tier has rate limits |
| `gemini` | free at aistudio.google.com | `gemini-2.5-flash` | Free tier |
| `openrouter` | openrouter.ai | `meta-llama/llama-3.3-70b-instruct:free` | One key, many models, some free |
| `custom` | the provider's | required | Any other OpenAI-compatible API (Together, Fireworks, DeepInfra, Nebius, Mistral, ...): give base URL (ending in `/v1`), key and model id |
| `openai` | `OPENAI_API_KEY` | `gpt-4.1-mini` | Default; used automatically once the Avelios key is in |

Default model names come from what was current at the time of writing; providers retire models
often, so override with `VIP_TEXT_MODEL` if one returns "model not found". If a provider rejects
JSON mode (HTTP 400), the client retries without it and pulls the JSON out of the reply.

Variables: `VIP_TEXT_PROVIDER`, `VIP_TEXT_API_KEY`, `VIP_TEXT_BASE_URL`, `VIP_TEXT_MODEL`
(all in `.docker/.env`, git-ignored). Code: `vip/llm.py` (`PROVIDERS`, `text_cfg`, `text_fake`),
browser voice in `web/app.js` (`browserSpeak`, `startBrowserLive`), tests in `tests/test_providers.py`.

## Credits the owner has (identified 2026-11-28)

- **$20.00 credit on platform.openai.com (OpenAI API, "Personal" org, "Default project").** This is
  real API credit: Kartik can create his own API key there (API Keys -> Create new secret key) and
  use the normal OpenAI path now, without waiting for the Avelios key. Set a budget/usage limit on
  the project first; realtime audio is the most expensive part.
- **1,250 credits on chatgpt.com (ChatGPT Free plan, Settings -> Usage).** Shared across Codex, Work,
  Workspace Agents and ChatGPT for Excel. Not API credit: it cannot back an API key.
- The platform home page (2026-11-28) lists GPT-6.2 Astra, GPT-6.2 Sol, GPT-6.1 Terra, GPT-6 Luna
  and "Audio & Voice: GPT-Live and realtime audio". The app's defaults (`gpt-realtime`,
  `gpt-4.1-mini`, `gpt-4o-mini-tts`) predate those names; unverified whether they still work. If one
  returns "model not found", override it with `VIP_REALTIME_MODEL` / `VIP_TEXT_MODEL` /
  `VIP_TTS_MODEL` via `-r`.
