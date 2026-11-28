"""Preflight for the live test: mint a real Realtime client secret through the app's own route (/api/realtime/session), so it
uses the exact session config live voice uses (engine prompt, inner life, VAD, noise reduction, voice, speed, transcription
language) and the API accepts or rejects it. No audio, costs nothing.
Usage: python scripts/live_check.py [downplayer|anxious|proud_widow] [--profile semantic]   (OPENAI_API_KEY in env or .env)"""
import os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
env = ROOT / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="):
            os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')
from fastapi.testclient import TestClient  # noqa: E402
from vip import llm, prompts  # noqa: E402
from vip.server import app  # noqa: E402

args = [a for a in sys.argv[1:] if not a.startswith("--")]
pid = args[0] if args else "downplayer"
profile = sys.argv[sys.argv.index("--profile") + 1] if "--profile" in sys.argv else ""
if llm.fake():
    sys.exit("OPENAI_API_KEY not set in this shell (or VIP_FAKE=1).")
case = prompts.persona("patients", pid).get("case", "chest_pain")
r = TestClient(app).post("/api/realtime/session", json={"patient": pid, "case": case, "engine": True, "profile": profile})
if r.status_code != 200:
    sys.exit(f"REJECTED by the app/API ({r.status_code}): {r.text[:600]}")
j = r.json()
print(f"OK {pid}: secret minted, model {j['model']}, profile {j.get('profile')}, expires {j['secret'].get('expires_at')}")
