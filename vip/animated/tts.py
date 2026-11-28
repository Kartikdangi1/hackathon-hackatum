"""Speech for the animated patient: the audio the student hears is exactly the audio that drives the lips.

Primary: the repo's own OpenAI TTS (same voice + style as the rest of the app, `vip.llm` / `vip.voices`), requested as
24 kHz WAV so nothing is re-encoded before it reaches both the browser and the renderer.
Offline fallback (no key, VIP_FAKE=1, or a failed request): macOS `say`, converted to 24 kHz mono WAV. Kokoro-82M was
considered and not installed: it needs PyTorch (~1 GB) and this machine had 1 GB of free disk.
"""

from __future__ import annotations

import asyncio
import io
import os
import subprocess
import tempfile
import wave
from pathlib import Path

import httpx

from vip import llm, voices

SAY_VOICE = os.environ.get("VIP_ANIM_SAY_VOICE", "Daniel")
_FFMPEG: str | None = None


def ffmpeg() -> str:
    global _FFMPEG
    if _FFMPEG is None:
        try:
            import imageio_ffmpeg
            _FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            _FFMPEG = "ffmpeg"
    return _FFMPEG


def wav_to_float(wav_bytes: bytes) -> tuple["np.ndarray", int]:
    import numpy as np
    with wave.open(io.BytesIO(wav_bytes)) as w:
        sr, ch, sw = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if sw != 2:
        raise ValueError("expected 16-bit PCM wav")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    return (x.reshape(-1, ch).mean(1) if ch > 1 else x), sr


def resample16k(x: "np.ndarray", sr: int) -> "np.ndarray":
    import numpy as np
    if sr == 16000:
        return x
    n = int(round(len(x) * 16000 / sr))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def _say_sync(text: str) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        aiff, out = Path(d, "s.aiff"), Path(d, "s.wav")
        subprocess.run(["say", "-v", SAY_VOICE, "-o", str(aiff), text], check=True, capture_output=True, timeout=30)
        subprocess.run([ffmpeg(), "-loglevel", "error", "-y", "-i", str(aiff), "-ar", "24000", "-ac", "1",
                        "-c:a", "pcm_s16le", str(out)], check=True, capture_output=True, timeout=30)
        return out.read_bytes()


async def synth(text: str, voice: str, instructions: str, hint: str = "") -> tuple[bytes, str]:
    """-> (wav bytes, source) where source is 'openai' or 'say'."""
    if not llm.fake():
        body = {"model": llm.TTS_MODEL, "voice": voice, "input": text, "response_format": "wav",
                "instructions": (voices.tts_style(instructions, voice) + (" " + hint if hint else "")).strip()}
        try:
            r = await llm._client().post(f"{llm.BASE}/audio/speech", headers=llm._headers(), json=body)
            r.raise_for_status()
            if r.content[:4] == b"RIFF":
                return r.content, "openai"
        except (httpx.HTTPError, OSError):
            pass
    return await asyncio.to_thread(_say_sync, text), "say"
