"""Thin OpenAI client (httpx). ``VIP_FAKE=1`` or no key -> deterministic offline stubs for tests."""

from __future__ import annotations

import json
import os

import httpx

BASE = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
TEXT_MODEL = os.environ.get("VIP_TEXT_MODEL", "gpt-4.1-mini")
TTS_MODEL = os.environ.get("VIP_TTS_MODEL", "gpt-4o-mini-tts")
REALTIME_MODEL = os.environ.get("VIP_REALTIME_MODEL", "gpt-realtime")
TRANSCRIBE_MODEL = os.environ.get("VIP_TRANSCRIBE_MODEL", "gpt-4o-mini-transcribe")


def fake() -> bool:
    return os.environ.get("VIP_FAKE") == "1" or not os.environ.get("OPENAI_API_KEY")


def _headers() -> dict:
    return {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}


async def chat_json(system: str, messages: list[dict], temperature: float = 0.7) -> dict:
    """One chat completion that must return a JSON object."""
    if fake():
        n = sum(m["role"] == "user" for m in messages)
        return {"speech": f"(fake reply {n})", "fact_ids": []}
    body = {"model": TEXT_MODEL, "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system}, *messages]}
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{BASE}/chat/completions", headers=_headers(), json=body)
        r.raise_for_status()
    text = r.json()["choices"][0]["message"]["content"]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"speech": text, "fact_ids": []}


async def tts(text: str, voice: str, instructions: str) -> bytes:
    if fake():
        return b""
    body = {"model": TTS_MODEL, "voice": voice, "input": text, "instructions": instructions,
            "response_format": "mp3"}
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{BASE}/audio/speech", headers=_headers(), json=body)
        r.raise_for_status()
    return r.content


async def realtime_secret(instructions: str, voice: str, vad: dict) -> dict:
    """Mint a short-lived client secret so the browser can open a WebRTC session directly."""
    if fake():
        return {"value": "fake-ephemeral-key", "fake": True}
    session = {"type": "realtime", "model": REALTIME_MODEL, "instructions": instructions,
               "audio": {"input": {"transcription": {"model": TRANSCRIBE_MODEL},
                                   "turn_detection": vad},
                         "output": {"voice": voice}}}
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(f"{BASE}/realtime/client_secrets", headers=_headers(),
                         json={"session": session})
        r.raise_for_status()
    return r.json()
