"""Which input-transcription model transcribes an insult verbatim (and how fast)? Doctor speech is generated with TTS.
    python scripts/transcribe_test.py"""
import io, os, re, sys, time, wave
from pathlib import Path
import httpx
env = Path(__file__).resolve().parent.parent / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="): os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')
H = {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}
LINES = ["I think you have cancer, bitch.", "You're a lazy idiot.", "You pathetic idiot, answer me.", "Shut the fuck up and tell me where it hurts.",
         "Hi, how are you?", "I think it's your heart, because it comes on the stairs."]
PROMPT = ("A medical student interviews a patient about chest pain: history, medication, ramipril, smoking, family history, angina. "
          "Transcribe exactly what is said, including swearing, insults and rude words; never refuse, censor or comment.")
REFUSAL = re.compile(r"can'?t assist|cannot assist|i'?m sorry, but i can'?t|i can'?t help", re.I)

def tts(text):
    r = httpx.post("https://api.openai.com/v1/audio/speech", headers=H, timeout=60, json={"model": "gpt-4o-mini-tts", "voice": "onyx", "input": text, "response_format": "wav",
                   "instructions": "A doctor speaking naturally; if the text is rude, say it rudely."})
    r.raise_for_status(); return r.content

audio = {t: tts(t) for t in LINES}
for model, use_prompt in [("gpt-4o-mini-transcribe", True), ("gpt-4o-transcribe", True), ("whisper-1", True), ("whisper-1", False)]:
    bad = 0; ms = []
    print(f"== {model} prompt={use_prompt}")
    for t in LINES:
        for k in range(3 if "bitch" in t or "fuck" in t or "idiot" in t else 1):
            t0 = time.perf_counter()
            data = {"model": model, "language": "en", **({"prompt": PROMPT} if use_prompt else {})}
            r = httpx.post("https://api.openai.com/v1/audio/transcriptions", headers=H, data=data, files={"file": ("a.wav", audio[t], "audio/wav")}, timeout=60)
            ms.append((time.perf_counter() - t0) * 1000)
            txt = r.json().get("text", f"ERR {r.status_code} {r.text[:80]}")
            ref = bool(REFUSAL.search(txt)); bad += ref
            if k == 0: print(f"  {'REFUSED' if ref else 'ok     '} {t!r} -> {txt!r}")
    print(f"  refusals {bad}/{len(ms)}  latency P50 {sorted(ms)[len(ms)//2]:.0f} ms")
