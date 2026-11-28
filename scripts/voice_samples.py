"""Render the same 3 lines per persona with every Realtime voice, so you can pick by ear.

Needs OPENAI_API_KEY (costs a few cents of Realtime audio). Output: out/voices/<persona>_<voice>_<n>.wav
Protocol (OpenAI Realtime docs): WebSocket wss://api.openai.com/v1/realtime?model=..., session.update with
audio.output.voice (a voice cannot change once audio was emitted, so one connection per voice),
conversation.item.create (user text), response.create, then response.output_audio.delta (PCM16 24 kHz mono)
until response.done. UNTESTED when written: no key was available.
"""
import asyncio
import base64
import json
import os
import sys
import wave
from pathlib import Path

import websockets

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vip import llm, memory, prompts  # noqa: E402

VOICES = ["alloy", "ash", "ballad", "coral", "echo", "sage", "shimmer", "verse", "marin", "cedar"]
LINES = {  # style-only lines (no case facts), same three for both personas
    "downplayer": ["Morning.", "If it's serious, the depot'll want my sick days back.", "Say that in English. I drive a bus."],
    "anxious": ["Hello, hi, thanks for seeing me, I know you must be busy, sorry.",
                "Oh. Okay. Okay. That's... yes. Thank you. Sorry, I'm going on.", "Sorry, what's that word? Is that bad?"],
}
OUT = Path("out/voices")


async def render(pid, voice, band):
    case, spec, init = memory.load("chest_pain", pid)
    instr = prompts.persona_realtime_instructions(spec, init, band)
    url = f"wss://api.openai.com/v1/realtime?model={llm.REALTIME_MODEL}"
    async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                                  max_size=None) as ws:
        await ws.send(json.dumps({"type": "session.update", "session": {
            "type": "realtime", "instructions": instr, "output_modalities": ["audio"],
            "audio": {"output": {"voice": voice, "speed": spec["voice"]["speed"]}}}}))
        for n, line in enumerate(LINES[pid], 1):
            await ws.send(json.dumps({"type": "conversation.item.create", "item": {
                "type": "message", "role": "user",
                "content": [{"type": "input_text", "text": f'Say exactly this, in your own voice, and nothing else: "{line}"'}]}}))
            await ws.send(json.dumps({"type": "response.create"}))
            pcm = b""
            async for raw in ws:
                ev = json.loads(raw)
                if ev["type"] == "response.output_audio.delta":
                    pcm += base64.b64decode(ev["delta"])
                elif ev["type"] == "error":
                    print("error:", ev["error"]); break
                elif ev["type"] == "response.done":
                    break
            path = OUT / f"{pid}_{voice}_{n}.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
            print(path, f"{len(pcm) / 48000:.1f}s", flush=True)


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for pid in LINES:
        for voice in VOICES:
            await render(pid, voice, "baseline")

asyncio.run(main())
