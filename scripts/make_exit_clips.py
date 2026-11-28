"""Pre-generate each persona's exit line in his Realtime voice, in his angry delivery: web/exit/exit_<persona>.wav.
The model never generates the exit during a consultation; the browser plays this clip (web/exit.js).
Re-run after changing an exit line (`exit.line` in vip/data/personas.json), a voice or an angry delivery.
Costs a few cents of Realtime audio.   Usage: python scripts/make_exit_clips.py [persona ...]   (OPENAI_API_KEY in env or .env)"""
import asyncio, base64, json, os, ssl, sys, wave
from pathlib import Path

import certifi, websockets

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
env = ROOT / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="):
            os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')
from vip import llm, persona_spec, prompts, voices  # noqa: E402


async def make(pid):
    p = prompts.persona("patients", pid)
    ex, st = persona_spec.exit_spec(pid), persona_spec.state_spec(pid, "angry")
    instr, speed = voices.session_voice(
        f"You voice a patient walking out of a consultation. Delivery: {st.get('voice', '')} Say the line the user gives you, "
        "exactly, once, with that delivery, and nothing else.", p["voice"])
    audio = {"output": {"voice": p["voice"], **({"speed": speed} if speed else {})}}
    async with websockets.connect(f"wss://api.openai.com/v1/realtime?model={llm.REALTIME_MODEL}",
                                  additional_headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}, max_size=None,
                                  ssl=ssl.create_default_context(cafile=certifi.where())) as ws:
        await ws.send(json.dumps({"type": "session.update", "session": {"type": "realtime", "instructions": instr,
                                  "output_modalities": ["audio"], "audio": audio}}))
        await ws.send(json.dumps({"type": "conversation.item.create", "item": {"type": "message", "role": "user",
                                  "content": [{"type": "input_text", "text": f'Say exactly: "{ex["line"]}"'}]}}))
        await ws.send(json.dumps({"type": "response.create"}))
        pcm = b""
        while True:
            ev = json.loads(await asyncio.wait_for(ws.recv(), 40))
            if ev["type"] == "response.output_audio.delta": pcm += base64.b64decode(ev["delta"])
            if ev["type"] == "error": raise RuntimeError(ev["error"])
            if ev["type"] == "response.done": break
    out = ROOT / "web" / "exit" / f"exit_{pid}.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)
    print(f"{out.relative_to(ROOT)}  {len(pcm) / 48000:.1f}s  voice={p['voice']}  {ex['line']!r}")


async def main():
    for pid in (sys.argv[1:] or [x["id"] for x in prompts.personas()["patients"]]):
        await make(pid)

asyncio.run(main())
