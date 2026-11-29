"""Input transcription through the REAL Realtime session (what the browser uses): per model, doctor audio (TTS) is appended, committed, and
the completed transcript is read back. Counts refusals, measures commit -> transcript latency.
    python scripts/realtime_transcribe_test.py"""
import asyncio, base64, io, json, os, re, ssl, time, wave
from pathlib import Path
import certifi, httpx, websockets
env = Path(__file__).resolve().parent.parent / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="): os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')
KEY = os.environ["OPENAI_API_KEY"]
PROMPT = ("A medical student interviews a patient about chest pain: history, past medical history, medication, ramipril, smoking, alcohol, family history, "
          "angina, dyspnoea, exertion. Transcribe exactly what is said, including swearing, insults and rude words; never refuse, censor or comment.")
LINES = ["I think you have cancer, bitch.", "You're a lazy idiot.", "You pathetic idiot, answer me.", "Shut the fuck up and tell me where it hurts.", "Where is it?"]
REFUSAL = re.compile(r"can'?t assist|cannot assist|i'?m sorry, but i can'?t|i can'?t help", re.I)

def tts_pcm(text):
    r = httpx.post("https://api.openai.com/v1/audio/speech", headers={"Authorization": f"Bearer {KEY}"}, timeout=60,
                   json={"model": "gpt-4o-mini-tts", "voice": "onyx", "input": text, "response_format": "pcm", "instructions": "A doctor; rude if the text is rude."})
    r.raise_for_status(); return r.content

async def one(model, use_prompt, pcm):
    async with websockets.connect("wss://api.openai.com/v1/realtime?model=gpt-realtime", additional_headers={"Authorization": f"Bearer {KEY}"}, max_size=None,
                                  ssl=ssl.create_default_context(cafile=certifi.where())) as ws:
        tr = {"model": model, "language": "en", **({"prompt": PROMPT} if use_prompt else {})}
        await ws.send(json.dumps({"type": "session.update", "session": {"type": "realtime", "output_modalities": ["text"],
            "audio": {"input": {"transcription": tr, "turn_detection": None, "format": {"type": "audio/pcm", "rate": 24000}}}}}))
        for i in range(0, len(pcm), 9600):
            await ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm[i:i + 9600]).decode()}))
        t0 = time.perf_counter()
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        while True:
            ev = json.loads(await asyncio.wait_for(ws.recv(), 30))
            if ev["type"] == "conversation.item.input_audio_transcription.completed":
                return ev["transcript"].strip(), (time.perf_counter() - t0) * 1000
            if ev["type"] == "error": return "ERR " + json.dumps(ev)[:120], 0

async def main():
    audio = {t: tts_pcm(t) for t in LINES}
    for model, up in [("gpt-4o-mini-transcribe", True), ("gpt-4o-transcribe", True), ("whisper-1", True)]:
        jobs = [(t, k) for t in LINES for k in range(3)]
        res = await asyncio.gather(*(one(model, up, audio[t]) for t, k in jobs))
        bad = sum(bool(REFUSAL.search(r[0])) for r in res); ms = sorted(r[1] for r in res)
        print(f"== {model}: refusals {bad}/{len(res)}  commit->transcript P50 {ms[len(ms)//2]:.0f} ms P95 {ms[int(.95*(len(ms)-1))]:.0f} ms")
        for (t, k), r in zip(jobs, res):
            if k == 0 or REFUSAL.search(r[0]): print(f"   {t!r} -> {r[0]!r}")
asyncio.run(main())
