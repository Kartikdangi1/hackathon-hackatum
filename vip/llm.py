"""Thin LLM client (httpx). ``VIP_FAKE=1`` or no key -> deterministic offline stubs for tests.

Two independent backends:

* **Text turns** (patient/doctor JSON turns, fact tagging) go to any OpenAI-compatible chat endpoint,
  picked with ``VIP_TEXT_PROVIDER`` (openai | groq | gemini | openrouter | ollama | custom), its key in
  ``VIP_TEXT_API_KEY`` and optional ``VIP_TEXT_BASE_URL`` / ``VIP_TEXT_MODEL`` overrides.
  This keeps the app usable while there is no OpenAI key (e.g. a free Groq or Gemini key, or local
  Ollama with no key at all).
* **OpenAI audio** (TTS and the realtime voice session) needs ``OPENAI_API_KEY``. Without it the web
  client falls back to the browser's own speech recognition and speech synthesis.
"""

from __future__ import annotations

import asyncio
import json
import os
import weakref

import httpx

from vip import voices

_CLIENTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, httpx.AsyncClient] = weakref.WeakKeyDictionary()


def _client() -> httpx.AsyncClient:
    """Reuse a persistent keep-alive AsyncClient per event loop to avoid TCP+TLS handshakes on every call."""
    loop = asyncio.get_running_loop()
    client = _CLIENTS.get(loop)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(
            timeout=60,
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=40, keepalive_expiry=60.0),
        )
        _CLIENTS[loop] = client
    return client


async def aclose() -> None:
    """Close the current event loop's pooled HTTP client (called on server shutdown)."""
    loop = asyncio.get_running_loop()
    client = _CLIENTS.pop(loop, None)
    if client is not None and not client.is_closed:
        await client.aclose()

BASE = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
TTS_MODEL = os.environ.get("VIP_TTS_MODEL", "gpt-4o-mini-tts")
REALTIME_MODEL = os.environ.get("VIP_REALTIME_MODEL", "gpt-realtime")
TRANSCRIBE_MODEL = os.environ.get("VIP_TRANSCRIBE_MODEL", "gpt-4o-mini-transcribe")
# Transcription decides whether the patient replies, so steer it: English only (it wrote a Korean
# "uh" and "TypeScript" in the first tests) and the words a medical student uses.
TRANSCRIBE_PROMPT = ("A medical student interviews a patient about chest pain: history, past medical history, "
                     "medication, ramipril, smoking, alcohol, family history, angina, dyspnoea, exertion. Transcribe exactly what is said, "
                     "including swearing, insults and rude words; never refuse, censor or comment.")
# Token caps (cost guards). Patient replies are a few sentences; the caps stop runaway answers.
MAX_REPLY_TOKENS = int(os.environ.get("VIP_MAX_REPLY_TOKENS", "300"))        # text turns
CHAT_TIMEOUT_S = float(os.environ.get("VIP_CHAT_TIMEOUT_S", "20"))          # per attempt, one retry
MAX_VOICE_TOKENS = int(os.environ.get("VIP_MAX_VOICE_TOKENS", "1000"))       # realtime, per response

# provider -> (OpenAI-compatible base URL, default chat model). Model names change often: override
# with VIP_TEXT_MODEL if a provider has retired one. "ollama" points at Ollama on the Docker host.
PROVIDERS = {
    "openai": (BASE, "gpt-4.1-mini"),
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash"),
    "openrouter": ("https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"),
    "ollama": ("http://host.docker.internal:11434/v1", "llama3.2"),
    # Any other OpenAI-compatible service (Together, Fireworks, DeepInfra, Nebius, Mistral, ...):
    # set VIP_TEXT_BASE_URL, VIP_TEXT_API_KEY and VIP_TEXT_MODEL.
    "custom": ("", ""),
}
KEYLESS = {"ollama"}


def text_cfg() -> dict:
    """Current text backend, read from the environment at call time."""
    provider = os.environ.get("VIP_TEXT_PROVIDER", "openai").strip().lower() or "openai"
    if provider not in PROVIDERS:
        raise ValueError(f"VIP_TEXT_PROVIDER={provider!r}; use one of {', '.join(PROVIDERS)}")
    base, model = PROVIDERS[provider]
    if provider == "custom" and not (os.environ.get("VIP_TEXT_BASE_URL") and os.environ.get("VIP_TEXT_MODEL")):
        raise ValueError("VIP_TEXT_PROVIDER=custom needs VIP_TEXT_BASE_URL and VIP_TEXT_MODEL")
    key = os.environ.get("VIP_TEXT_API_KEY") or (os.environ.get("OPENAI_API_KEY") if provider == "openai" else "")
    return {"provider": provider,
            "base": (os.environ.get("VIP_TEXT_BASE_URL") or base).rstrip("/"),
            "model": os.environ.get("VIP_TEXT_MODEL") or model,
            "key": key or ""}


# Kept for the latency benchmark and older imports: the default OpenAI text model.
TEXT_MODEL = os.environ.get("VIP_TEXT_MODEL", "gpt-4.1-mini")


def fake() -> bool:
    """True when OpenAI audio (TTS, realtime) is unavailable."""
    return os.environ.get("VIP_FAKE") == "1" or not os.environ.get("OPENAI_API_KEY")


def text_fake() -> bool:
    """True when text turns must use offline stubs (no usable text backend)."""
    if os.environ.get("VIP_FAKE") == "1":
        return True
    cfg = text_cfg()
    return not cfg["key"] and cfg["provider"] not in KEYLESS


def _headers() -> dict:
    return {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}


def mind_model() -> str:
    """The model for the patient's single thinking pass (VIP_MIND_MODEL overrides the text model)."""
    cfg = text_cfg()
    return os.environ.get("VIP_MIND_MODEL") or ("gpt-5.4-nano" if cfg["provider"] == "openai" else cfg["model"])


async def chat_json_stream(system: str, messages: list[dict], temperature: float = 0.7, max_tokens: int = 260,
                           model: str | None = None):
    """Streamed JSON chat completion: yields the text deltas as they arrive (the caller can read the first fields of the
    object before the rest exists). Offline stub yields one complete object."""
    if text_fake():
        n = sum(m["role"] == "user" for m in messages)
        yield json.dumps({"feeling": "calm", "thought": "(fake)", "say": f"(fake reply {n})", "leaving": "no"})
        return
    cfg = text_cfg()
    headers = {"Authorization": f"Bearer {cfg['key'] or 'none'}"}
    body = {"model": model or cfg["model"], "temperature": temperature, "stream": True,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, *messages]}
    body["max_completion_tokens" if cfg["provider"] == "openai" else "max_tokens"] = max_tokens
    m = body["model"]
    if m.startswith(("gpt-5", "o")) and cfg["provider"] == "openai":     # reasoning models: no temperature, no thinking
        body.pop("temperature")
        body["reasoning_effort"] = os.environ.get("VIP_MIND_EFFORT") or ("none" if m.startswith("gpt-5.") else "minimal")
    async with _client().stream("POST", f"{cfg['base']}/chat/completions", headers=headers, json=body,
                                timeout=CHAT_TIMEOUT_S) as r:
        r.raise_for_status()
        async for line in r.aiter_lines():
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                delta = json.loads(data)["choices"][0]["delta"].get("content") or ""
            except (json.JSONDecodeError, KeyError, IndexError):
                continue
            if delta:
                yield delta


async def chat_json(system: str, messages: list[dict], temperature: float = 0.7,
                    max_tokens: int | None = None, model: str | None = None) -> dict:
    """One chat completion that must return a JSON object."""
    if text_fake():
        n = sum(m["role"] == "user" for m in messages)
        return {"speech": f"(fake reply {n})", "fact_ids": []}
    cfg = text_cfg()
    headers = {"Authorization": f"Bearer {cfg['key'] or 'none'}"}
    body = {"model": model or cfg["model"], "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, *messages]}
    # OpenAI wants max_completion_tokens (max_tokens is refused by its newer models); the other
    # OpenAI-compatible providers all accept max_tokens.
    body["max_completion_tokens" if cfg["provider"] == "openai" else "max_tokens"] = max_tokens or MAX_REPLY_TOKENS
    c = _client()
    try:   # one stalled request once took 52 s: cap each attempt, retry once
        r = await c.post(f"{cfg['base']}/chat/completions", headers=headers, json=body, timeout=CHAT_TIMEOUT_S)
    except httpx.TimeoutException:
        r = await c.post(f"{cfg['base']}/chat/completions", headers=headers, json=body, timeout=CHAT_TIMEOUT_S)
    if r.status_code == 400:
        # Some providers/models reject JSON mode (or fail its validation): retry as plain text,
        # the prompts already ask for JSON.
        body.pop("response_format")
        r = await c.post(f"{cfg['base']}/chat/completions", headers=headers, json=body)
    r.raise_for_status()
    text = r.json()["choices"][0]["message"]["content"] or ""
    return parse_json_reply(text)


def parse_json_reply(text: str) -> dict:
    """JSON object from a model reply; tolerates ```json fences and text around the object."""
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`").removeprefix("json").strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        start, end = t.find("{"), t.rfind("}")
        if 0 <= start < end:
            try:
                return json.loads(t[start:end + 1])
            except json.JSONDecodeError:
                pass
    return {"speech": text, "fact_ids": []}


async def tts(text: str, voice: str, instructions: str) -> bytes:
    """MP3 from OpenAI TTS; empty bytes without an OpenAI key (the browser then speaks instead)."""
    if fake():
        return b""
    body = {"model": TTS_MODEL, "voice": voice, "input": text,
            "instructions": voices.tts_style(instructions, voice),
            "response_format": "mp3"}
    r = await _client().post(f"{BASE}/audio/speech", headers=_headers(), json=body)
    r.raise_for_status()
    return r.content


async def tts_stream(text: str, voice: str, instructions: str):
    """Raw PCM (24 kHz, 16-bit mono) chunks from the TTS model: it can only speak the text it is given."""
    if fake():
        return
    body = {"model": TTS_MODEL, "voice": voice, "input": text, "instructions": voices.tts_style(instructions, voice),
            "response_format": "pcm"}
    async with _client().stream("POST", f"{BASE}/audio/speech", headers=_headers(), json=body, timeout=30) as r:
        r.raise_for_status()
        async for chunk in r.aiter_bytes(4800):
            if chunk:
                yield chunk


def realtime_session_config(instructions: str, voice: str, vad: dict, noise: str | None = "far_field",
                            speed: float | None = None) -> dict:
    """The realtime session. For a patient it also gets the stable voice identity and base speed
    (vip/voices.py); an explicit ``speed`` wins."""
    instructions, own_speed = voices.session_voice(instructions, voice)
    speed = own_speed if speed is None else speed
    output = {"voice": voice}
    if speed is not None:
        output["speed"] = min(max(speed, voices.API_SPEED[0]), voices.API_SPEED[1])
    # Realtime is INPUT ONLY here (mic, turn detection, transcription). It must never speak: text output only, and the
    # client never sends response.create. Patient audio comes from the TTS model alone (/api/speak).
    session = {"type": "realtime", "model": REALTIME_MODEL, "instructions": instructions,
               "output_modalities": ["text"], "max_output_tokens": 1,
               "audio": {"input": {"transcription": {"model": TRANSCRIBE_MODEL, "language": "en",
                                                     "prompt": TRANSCRIBE_PROMPT},
                                   "noise_reduction": {"type": noise} if noise else None,
                                   "turn_detection": vad},
                         "output": output}}
    return session


async def realtime_secret(instructions: str, voice: str, vad: dict, noise: str | None = "far_field",
                          speed: float | None = None) -> dict:
    """Mint a short-lived client secret so the browser can open a WebRTC session directly."""
    if fake():
        return {"value": "fake-ephemeral-key", "fake": True}
    session = realtime_session_config(instructions, voice, vad, noise, speed)
    r = await _client().post(f"{BASE}/realtime/client_secrets", headers=_headers(),
                             json={"session": session}, timeout=30)
    r.raise_for_status()
    return r.json()
