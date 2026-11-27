"""Reproducible voice latency benchmark against the realtime model (needs OPENAI_API_KEY).

    python -m vip.bench_latency --runs 3 --patient downplayer

For each run it opens one realtime WebSocket session with the real patient prompt, then plays a
fixed list of doctor questions (synthesised once with TTS and cached in logs/bench_audio/). Per turn
it measures **time to first audio**: from committing the question audio to the first audio delta.
That is the model's share of the delay; the turn detector's wait (the silence threshold, e.g.
600 ms, or semantic VAD's variable wait) comes on top in live use, so we report both.

Output: P50/P95/mean to stdout and every turn to logs/latency-<time>.json.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import statistics
import time
from pathlib import Path

import httpx

from vip import llm, prompts

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "logs" / "bench_audio"
WS_URL = os.environ.get("VIP_REALTIME_WS", "wss://api.openai.com/v1/realtime")
QUESTIONS = [
    "Hello, I'm one of the medical students. What brings you in today?",
    "Can you tell me more about that tightness?",
    "When did it start?",
    "Does it spread anywhere, like your arm or jaw?",
    "Do you take any regular medication?",
    "Do you smoke at all?",
    "Has anyone in your family had heart problems?",
    "You said it started on Monday, right?",
    "Any exertional dyspnoea or orthopnoea?",
    "What are you most worried about?",
]
AUDIO_DELTAS = {"response.output_audio.delta", "response.audio.delta"}
TRANSCRIPTS = {"response.output_audio_transcript.done", "response.audio_transcript.done"}


def percentile(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


async def question_pcm(i: int, text: str) -> bytes:
    """24 kHz mono 16-bit PCM of a doctor question, cached so reruns cost nothing."""
    path = CACHE / f"q{i:02d}.pcm"
    if path.exists():
        return path.read_bytes()
    body = {"model": llm.TTS_MODEL, "voice": "coral", "input": text, "response_format": "pcm"}
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{llm.BASE}/audio/speech", headers=llm._headers(), json=body)
        r.raise_for_status()
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    return r.content


async def connect(url: str, headers: dict):
    import websockets
    try:
        return await websockets.connect(url, additional_headers=headers, max_size=None)
    except TypeError:  # websockets < 14
        return await websockets.connect(url, extra_headers=headers, max_size=None)


async def one_run(run: int, patient: str, audio: list[bytes]) -> list[dict]:
    case, p = prompts.load_case(), prompts.persona("patients", patient)
    ws = await connect(f"{WS_URL}?model={llm.REALTIME_MODEL}", llm._headers())
    await ws.send(json.dumps({"type": "session.update", "session": {
        "type": "realtime", "instructions": prompts.patient_instructions(case, p),
        "audio": {"input": {"format": {"type": "audio/pcm", "rate": 24000}, "turn_detection": None},
                  "output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": p["voice"]}}}}))
    turns = []
    for i, pcm in enumerate(audio):
        for k in range(0, len(pcm), 48000):  # ~1 s chunks
            await ws.send(json.dumps({"type": "input_audio_buffer.append",
                                      "audio": base64.b64encode(pcm[k:k + 48000]).decode()}))
        await ws.send(json.dumps({"type": "input_audio_buffer.commit"}))
        t0 = time.perf_counter()
        await ws.send(json.dumps({"type": "response.create"}))
        first, text = None, ""
        while True:
            ev = json.loads(await ws.recv())
            kind = ev.get("type", "")
            if kind in AUDIO_DELTAS and first is None:
                first = (time.perf_counter() - t0) * 1000
            elif kind in TRANSCRIPTS:
                text = ev.get("transcript", "")
            elif kind == "error":
                raise RuntimeError(ev.get("error"))
            elif kind == "response.done":
                break
        total = (time.perf_counter() - t0) * 1000
        turns.append({"run": run, "q": QUESTIONS[i], "ttfa_ms": round(first or total),
                      "response_ms": round(total), "reply": text})
        print(f"run {run} q{i:02d} first audio {turns[-1]['ttfa_ms']:5d} ms  {text[:70]!r}", flush=True)
    await ws.close()
    return turns


async def main_async(args) -> None:
    audio = [await question_pcm(i, q) for i, q in enumerate(QUESTIONS)]
    turns = []
    for run in range(args.runs):
        turns += await one_run(run, args.patient, audio)
    xs = [t["ttfa_ms"] for t in turns]
    summary = {"model": llm.REALTIME_MODEL, "patient": args.patient, "n": len(xs),
               "p50_ms": round(percentile(xs, 0.5)), "p95_ms": round(percentile(xs, 0.95)),
               "mean_ms": round(statistics.mean(xs)), "vad_note": "add the turn detector's wait "
               "(e.g. silence_duration_ms) for user-perceived latency"}
    print(json.dumps(summary, indent=1))
    out = ROOT / "logs" / f"latency-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "turns": turns}, indent=1))
    print(f"saved {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--patient", default="downplayer")
    args = ap.parse_args()
    if llm.fake():
        raise SystemExit("Set OPENAI_API_KEY (the benchmark talks to the real realtime model).")
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
