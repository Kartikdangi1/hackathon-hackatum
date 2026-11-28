"""Qwen3-TTS realtime WebSocket client: stream text chunks in, play and save PCM out.

Env: DASHSCOPE_API_KEY (required), QWEN_TTS_URL, QWEN_TTS_MODEL, QWEN_VOICE.
speak_stream never raises: on any TTS error it records it in the timings and keeps consuming
the text chunks, so the conversation carries on in text.
"""

import asyncio
import base64
import json
import os
import queue
import threading
import time
import uuid
import wave
from pathlib import Path

try:
    import sounddevice as sd
except Exception:  # no audio device or not installed: WAV files only
    sd = None

SAMPLE_RATE = 24000
DEBUG = bool(os.getenv("QWEN_TTS_DEBUG"))


def _url():
    base = os.getenv("QWEN_TTS_URL", "wss://dashscope-intl.aliyuncs.com/api-ws/v1/realtime")
    return f"{base}?model={os.getenv('QWEN_TTS_MODEL', 'qwen3-tts-instruct-flash-realtime')}"


def default_voice():
    return os.getenv("QWEN_VOICE", "Ethan")


class _Player:
    """Plays PCM16 mono in a background thread so the event loop never blocks."""
    def __init__(self):
        self.q = queue.Queue()
        self.stream = sd.RawOutputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16")
        self.stream.start()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            self.stream.write(self.q.get())


_player = None


def _play(pcm):
    global _player
    if sd is None:
        return
    try:
        _player = _player or _Player()
        _player.q.put(pcm)
    except Exception:
        pass


async def _send(ws, event):
    await ws.send(json.dumps({"event_id": f"event_{uuid.uuid4().hex}", **event}))


async def open_tts():
    """Open the socket and wait for session.created. Start this early to hide the handshake."""
    import websockets
    ws = await websockets.connect(
        _url(), additional_headers={"Authorization": f"Bearer {os.environ['DASHSCOPE_API_KEY']}"},
        max_size=None)
    first = json.loads(await ws.recv())
    if first.get("type") != "session.created":
        await ws.close()
        raise RuntimeError(f"handshake failed: {first}")
    return ws


async def _receive(ws, frames, t0, timings, play):
    async for raw in ws:
        ev = json.loads(raw)
        kind = ev.get("type")
        if kind == "response.audio.delta":
            pcm = base64.b64decode(ev["delta"])
            if timings["first_audio_ms"] is None:
                timings["first_audio_ms"] = (time.perf_counter() - t0) * 1000
            frames.append(pcm)
            if play:
                _play(pcm)
        elif kind == "session.updated":
            session = ev.get("session", {})
            echoed = session.get("instructions")
            timings["instructions_echoed"] = bool(echoed)
            print("[tts] session.updated: instructions "
                  + (f"echoed ({echoed[:50]!r})" if echoed else "NOT echoed (may be ignored)"), flush=True)
            if DEBUG:
                print("[tts] session.updated raw:", json.dumps(ev)[:600], flush=True)
        elif kind == "error":
            timings["error"] = str(ev.get("error", ev))
            print("[tts] error event:", timings["error"], flush=True)
        elif kind == "session.finished":
            break


async def _chunks(source):
    if hasattr(source, "__aiter__"):
        async for item in source:
            yield item
    else:
        for item in source:
            yield item


async def speak_stream(text_chunks, voice=None, instruction="", *, ws_task=None, wav_path=None,
                       play=True, t0=None):
    """Speak text chunks (iterable or async iterable of str) as they arrive.

    instruction may be a str or a zero-arg callable, evaluated when the first chunk arrives.
    ws_task is an asyncio task from open_tts() started earlier. Returns timings in ms measured
    from t0 (default: call time): first_audio_ms, total_ms, error, instructions_echoed.
    """
    t0 = t0 if t0 is not None else time.perf_counter()
    timings = {"first_audio_ms": None, "total_ms": None, "error": None, "instructions_echoed": None}
    ws = receiver = None
    frames = []
    ok = True

    def fail(exc):
        nonlocal ok
        ok = False
        timings["error"] = timings["error"] or f"{type(exc).__name__}: {exc}"
        print(f"[tts] failed, continuing in text: {timings['error']}", flush=True)

    try:
        ws = await (ws_task or asyncio.ensure_future(open_tts()))
    except Exception as exc:
        fail(exc)
    started = False
    async for text in _chunks(text_chunks):
        if not ok or not text:
            continue
        try:
            if not started:
                started = True
                await _send(ws, {"type": "session.update", "session": {
                    "mode": "server_commit", "voice": voice or default_voice(), "language_type": "English",
                    "response_format": "pcm", "sample_rate": SAMPLE_RATE,
                    "instructions": instruction() if callable(instruction) else instruction,
                    "optimize_instructions": False}})
                receiver = asyncio.create_task(_receive(ws, frames, t0, timings, play))
            await _send(ws, {"type": "input_text_buffer.append", "text": text})
        except Exception as exc:
            fail(exc)
    try:
        if ok and started:
            await _send(ws, {"type": "input_text_buffer.commit"})
            await _send(ws, {"type": "session.finish"})
            await asyncio.wait_for(receiver, 30)
    except Exception as exc:
        fail(exc)
    finally:
        if receiver and not receiver.done():
            receiver.cancel()
        if ws is not None:
            try:
                await ws.close()
            except Exception:
                pass
    timings["total_ms"] = (time.perf_counter() - t0) * 1000
    if wav_path and frames:
        try:
            Path(wav_path).parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(wav_path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(SAMPLE_RATE)
                w.writeframes(b"".join(frames))
        except OSError as exc:
            print(f"[tts] could not save wav: {exc}", flush=True)
    return timings
