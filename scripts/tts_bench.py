"""Speak 5 fixed patient lines in 3 emotional states; print time-to-first-audio table.

Usage: DASHSCOPE_API_KEY=... python scripts/tts_bench.py [--play] [--save DIR]
Time to first audio is measured from the first text chunk with the socket already open
(handshake is reported separately), i.e. what the live pipeline sees once it hides the handshake.
"""

import argparse
import asyncio
import sys
import time
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tts.qwen_tts import open_tts, speak_stream  # noqa: E402
from tts.voice_style import voice_instruction  # noqa: E402

LINES = [
    "It started about three days ago, mostly at night.",
    "I do get a bit short of breath when I climb the stairs.",
    "No, I haven't taken anything for it yet.",
    "My mother had something similar, I think it was asthma.",
    "Honestly, I'm just worried it might be something serious.",
]
STATES = {"anxious": ("anxious", -1), "guarded": ("reserved", -2), "relieved": ("anxious", 2)}


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--play", action="store_true")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    rows, handshakes = [], []
    for state, (style, rapport) in STATES.items():
        for n, line in enumerate(LINES, 1):
            start = time.perf_counter()
            task = asyncio.ensure_future(open_tts())
            try:
                await asyncio.shield(task)
            except Exception as exc:
                print(f"{state} #{n}: FAILED {type(exc).__name__}: {exc}")
                continue
            handshakes.append((time.perf_counter() - start) * 1000)
            wav = args.save / f"{state}_{n}.wav" if args.save else None
            t = await speak_stream([line], None, voice_instruction(style, rapport), ws_task=task,
                                   wav_path=wav, play=args.play)
            if t["first_audio_ms"] is None:
                print(f"{state} #{n}: no audio ({t['error']})")
                continue
            rows.append((state, n, t["first_audio_ms"], t["total_ms"]))
            print(f"{state:9} #{n}  first_audio={t['first_audio_ms']:6.0f}ms  total={t['total_ms']:6.0f}ms", flush=True)
    if not rows:
        sys.exit("No successful runs (check DASHSCOPE_API_KEY and network).")
    print("\nstate      n   median_first_audio  worst_first_audio")
    for state in STATES:
        v = [r[2] for r in rows if r[0] == state]
        if v:
            print(f"{state:9} {len(v):3}  {median(v):12.0f} ms  {max(v):13.0f} ms")
    allv = [r[2] for r in rows]
    print(f"{'ALL':9} {len(allv):3}  {median(allv):12.0f} ms  {max(allv):13.0f} ms")
    print(f"handshake median {median(handshakes):.0f} ms, worst {max(handshakes):.0f} ms")


asyncio.run(main())
