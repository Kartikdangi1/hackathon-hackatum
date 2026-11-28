"""Pre-generate each persona's exit line in his Realtime voice, in his angry delivery: web/static/exit_<persona>.wav.
The model never generates the exit during a consultation; the browser plays this clip. Re-run after changing an
exit line (`exit_line` in vip/data/persona_specs/*.json) or a voice. Costs a few cents of Realtime audio.
Usage: OPENAI_API_KEY=... python scripts/make_exit_clips.py"""
import asyncio, base64, json, os, ssl, sys, wave
from pathlib import Path

import certifi, websockets

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from vip import llm, memory  # noqa: E402


async def make(pid):
    _, spec, _ = memory.load("chest_pain", pid)
    st = spec["states"]["angry"]
    instr = (f"You voice a patient walking out of a consultation. Delivery: {st['voice']} Say the line the user gives you, exactly, once, "
             "with that delivery, and nothing else.")
    async with websockets.connect(f"wss://api.openai.com/v1/realtime?model={llm.REALTIME_MODEL}",
                                  additional_headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}, max_size=None,
                                  ssl=ssl.create_default_context(cafile=certifi.where())) as ws:
        await ws.send(json.dumps({"type": "session.update", "session": {"type": "realtime", "instructions": instr, "output_modalities": ["audio"],
                                  "audio": {"output": {"voice": spec["voice"]["name"], "speed": spec["voice"]["speed"]}}}}))
        await ws.send(json.dumps({"type": "conversation.item.create", "item": {"type": "message", "role": "user",
                                  "content": [{"type": "input_text", "text": f'Say exactly: "{spec["exit_line"]}"'}]}}))
        await ws.send(json.dumps({"type": "response.create"}))
        pcm = b""
        while True:
            ev = json.loads(await asyncio.wait_for(ws.recv(), 40))
            if ev["type"] == "response.output_audio.delta": pcm += base64.b64decode(ev["delta"])
            if ev["type"] == "error": raise RuntimeError(ev["error"])
            if ev["type"] == "response.done": break
    out = ROOT / "web" / "static" / f"exit_{pid}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
    print(f"{out.relative_to(ROOT)}  {len(pcm) / 48000:.1f}s  voice={spec['voice']['name']}  {spec['exit_line']!r}")


async def main():
    for pid in ("downplayer", "anxious"): await make(pid)

asyncio.run(main())
