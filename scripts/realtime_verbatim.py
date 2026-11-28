"""Does the Realtime voice speak a given line verbatim, and how fast is the first audio? (agenda step 5)
Out-of-band responses: response.create {conversation: "none", output_modalities: ["audio"], instructions: <speak this>}.
    python scripts/realtime_verbatim.py [--n 12]"""
import asyncio, json, os, sys, time, re, difflib
from pathlib import Path
import ssl, certifi, websockets
env = Path(__file__).resolve().parent.parent / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="): os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')
MODEL = os.environ.get("VIP_REALTIME_MODEL", "gpt-realtime")
LINES = ["Cancer? Say that in English. I drive a bus.", "Um... twenty a day. Thirty years, I suppose.", "Let's keep this professional, please. I'm here because I need help, not insults.",
         "Right. If you say so. So, uh, can I still drive Monday?", "I don't know... why?", "Pulled muscle, probably.", "Well... that's not what I wanted to hear.",
         "Sorry, what's that word? Is that bad?", "A tablet every day? Hm. And does it make you drowsy?", "Oh. Okay. Thank you, doctor. I'll do as you say.",
         "Honestly, it's probably nothing. My wife made me come.", "I... I can't do this. I'm going home."]
SPEAK = ('You are the voice of {name}. Say EXACTLY the text after Say this:, word for word, adding, changing or dropping nothing, '
         'and then stop. Delivery: {delivery}.\nSay this: {text}')
norm = lambda s: re.sub(r"[^a-z0-9' ]+", " ", s.lower()).split()
async def main(n):
    url = f"wss://api.openai.com/v1/realtime?model={MODEL}"
    async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}, max_size=None, ssl=ssl.create_default_context(cafile=certifi.where())) as ws:
        await ws.send(json.dumps({"type": "session.update", "session": {"type": "realtime", "instructions": "You are a voice. You only speak the text you are given.",
              "audio": {"input": {"turn_detection": {"type": "server_vad", "create_response": False, "interrupt_response": False}}, "output": {"voice": "cedar"}}}}))
        res = []
        for i, text in enumerate(LINES[:n]):
            t0 = time.perf_counter(); first = None; tr = ""
            await ws.send(json.dumps({"type": "response.create", "response": {"conversation": "none", "output_modalities": ["audio"],
                  "instructions": SPEAK.format(name="Thomas, a dry 58-year-old bus driver", delivery="tense, quieter, clipped" if i % 2 else "dry and low", text=text)}}))
            while True:
                ev = json.loads(await ws.recv())
                if ev["type"] in ("response.output_audio.delta", "response.audio.delta") and first is None:
                    first = (time.perf_counter() - t0) * 1000
                if ev["type"] in ("response.output_audio_transcript.done", "response.audio_transcript.done"):
                    tr = ev.get("transcript", "")
                if ev["type"] == "response.done": break
                if ev["type"] == "error": print("ERR", ev); break
            ratio = difflib.SequenceMatcher(None, norm(text), norm(tr)).ratio()
            res.append((first, ratio, text, tr)); print(f"{first or 0:6.0f} ms  match {ratio:.2f}  {text!r} -> {tr!r}")
        fs = sorted(r[0] for r in res if r[0]); print("first audio P50 %.0f ms  max %.0f ms; verbatim (>=0.98): %d/%d" % (fs[len(fs)//2], fs[-1], sum(r[1] >= 0.98 for r in res), len(res)))
asyncio.run(main(int(sys.argv[sys.argv.index("--n") + 1]) if "--n" in sys.argv else 12))
