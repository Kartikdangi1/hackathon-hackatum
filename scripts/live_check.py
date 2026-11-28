"""Preflight for the live test: mint a real Realtime client secret with the exact session config the app uses
(persona instructions, memory tool, VAD, noise reduction, voice, speed). No audio, costs nothing.
Usage: OPENAI_API_KEY=... python scripts/live_check.py [downplayer|anxious]"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vip import llm, memory, prompts  # noqa: E402
from vip.realtime_config import TUNING, turn_detection  # noqa: E402
from vip.server import MEMORY_TOOL  # noqa: E402


async def main(pid):
    if llm.fake():
        sys.exit("OPENAI_API_KEY not set in this shell (or VIP_FAKE=1).")
    _, spec, init = memory.load("chest_pain", pid)
    try:
        s = await llm.realtime_secret(prompts.persona_realtime_instructions(spec, init), spec["voice"]["name"],
                                      turn_detection(), tools=[MEMORY_TOOL], speed=spec["voice"]["speed"],
                                      noise_reduction=TUNING["noise_reduction"])
    except Exception as e:  # show the API's own error text: it names the rejected field
        body = getattr(getattr(e, "response", None), "text", "")
        sys.exit(f"REJECTED: {e}\n{body}")
    print(f"OK {pid}: secret minted, model {llm.REALTIME_MODEL}, expires {s.get('expires_at')}")

asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "downplayer"))
