"""The animated-patient render service: models loaded once, one render thread (Core ML is not re-entrant-friendly and the GPU
is shared), cancellable clips, cached idle loops. Heavy imports (ampixa, cv2, coremltools) happen only in `load()`."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from vip.animated import expression
from vip.animated.tts import ffmpeg

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets" / "personas"
CACHE = Path(os.environ.get("VIP_ANIM_CACHE", ROOT / "out" / "animated"))
STEP = int(os.environ.get("VIP_ANIM_STEP", "3"))          # 3 = ~25 fps rendering throughput on an M2 (measured), 2 = nicer, slower
IDLE_SECONDS = 5


def available() -> bool:
    return importlib.util.find_spec("ampixa_talkinghead") is not None and importlib.util.find_spec("cv2") is not None


def portraits() -> dict[str, dict]:
    """persona id -> {dir, portrait path, label}. One folder per animated patient: assets/personas/<id>/persona.json."""
    out = {}
    for meta in sorted(ASSETS.glob("*/persona.json")):
        try:
            m = json.loads(meta.read_text())
            img = meta.parent / m.get("portrait", "portrait.png")
            if img.exists():
                out[m["persona"]] = {"dir": meta.parent.name, "portrait": img, "label": m.get("label", m["persona"])}
        except (OSError, KeyError, ValueError):
            continue
    return out


class AnimatedService:
    def __init__(self, avatar_factory: Callable | None = None, step: int = STEP):
        self.avatar_factory = avatar_factory
        self.step = step
        self.pool = ThreadPoolExecutor(1, thread_name_prefix="anim-render")
        self.avatars: dict[str, object] = {}
        self.state = "cold"                    # cold | loading | ready | error
        self.error = ""
        self.setup_s = 0.0
        self.idle: dict[str, dict[str, Path]] = {}
        self._loading: asyncio.Future | None = None
        self.last_clip: dict = {}

    # ---- loading -------------------------------------------------------------------------------------------------
    def _make(self, patient: str):
        info = portraits()[patient]
        if self.avatar_factory:
            return self.avatar_factory(info["portrait"])
        from vip.animated.render import FastAvatar
        return FastAvatar(info["portrait"], step=self.step)

    async def load(self, patient: str):
        """Load (once) the renderer for this patient's portrait; returns the avatar."""
        if patient in self.avatars:
            return self.avatars[patient]
        if self._loading is None or self._loading.done():
            loop = asyncio.get_running_loop()
            self.state = "loading"
            t0 = time.perf_counter()

            def work():
                self.avatars[patient] = self._make(patient)
                self.setup_s = time.perf_counter() - t0
                self.idle.setdefault(patient, {})
                self._scan_idle(patient)

            self._loading = loop.run_in_executor(self.pool, work)
        try:
            await self._loading
            self.state = "ready"
        except Exception as e:                                              # noqa: BLE001 - surfaced to the client
            self.state, self.error = "error", f"{type(e).__name__}: {e}"
            raise
        return self.avatars[patient]

    # ---- idle loops ------------------------------------------------------------------------------------------------
    def _idle_path(self, patient: str, name: str) -> Path:
        return CACHE / "idle" / portraits()[patient]["dir"] / f"{name}.mp4"

    def _scan_idle(self, patient: str) -> None:
        for name in expression.IDLE_CLIPS:
            p = self._idle_path(patient, name)
            if p.exists():
                self.idle[patient][name] = p

    def idle_urls(self, patient: str) -> dict[str, str]:
        d = portraits().get(patient, {}).get("dir", "")
        return {n: f"/api/animated/idle/{d}/{n}.mp4" for n in self.idle.get(patient, {})}

    def _render_idle(self, patient: str, name: str) -> Path:
        """Silent clip with the idle emotion, played forward then backward so a <video loop> has no seam."""
        import numpy as np
        fa = self.avatars[patient]
        label, inten = expression.IDLE_CLIPS[name]
        saved = fa.blink_counter
        n, motion = fa.motion(np.zeros(16000 * IDLE_SECONDS, dtype=np.float32), label, inten, seed=7)
        frames = list(fa.frames(motion, n, head_motion=0.6, step=3))
        fa.blink_counter = saved
        frames = frames + frames[-2:0:-1]
        out = self._idle_path(patient, name)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".tmp.mp4")
        p = subprocess.Popen([ffmpeg(), "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", "25", "-c:v", "mjpeg",
                              "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
                              "-movflags", "+faststart", str(tmp)], stdin=subprocess.PIPE)
        for f in frames:
            p.stdin.write(f)
        p.stdin.close()
        p.wait()
        tmp.replace(out)
        self.idle[patient][name] = out
        return out

    async def ensure_idle(self, patient: str, names: list[str] | None = None) -> None:
        loop = asyncio.get_running_loop()
        for name in names or list(expression.IDLE_CLIPS):
            if name not in self.idle.get(patient, {}):
                await loop.run_in_executor(self.pool, self._render_idle, patient, name)

    # ---- one phrase ------------------------------------------------------------------------------------------------
    def render_phrase(self, patient: str, wav16k: np.ndarray, plan: expression.Plan, gestures: list,
                      cancel: threading.Event, emit: Callable[[int, bytes], None], step: int | None = None) -> dict:
        """Runs on the render thread. emit(frame_index, jpeg) per frame, in order, as soon as it exists."""
        from vip.animated.types import ClipStats
        fa = self.avatars[patient]
        st = ClipStats()
        t0 = time.perf_counter()
        n, motion = fa.motion(wav16k, plan.emotion, plan.intensity, seed=1)
        st.audio_motion_s = time.perf_counter() - t0
        gen = fa.frames(motion, n, head_motion=plan.head_motion, gestures=gestures, step=step or self.step, stats=st)
        i = 0
        for jpg in gen:
            if cancel.is_set():
                gen.close()
                break
            emit(i, jpg)
            i += 1
        self.last_clip = {"frames": n, "sent": i, "audio_motion_s": round(st.audio_motion_s, 2),
                          "first_frame_s": round(st.first_frame_s, 2), "render_s": round(st.total_s, 2),
                          "ms_per_frame": round(st.ms_per_frame_out, 1), "step": st.step, "parts": st.parts,
                          "audio_s": round(len(wav16k) / 16000, 2), "cancelled": cancel.is_set()}
        return self.last_clip

    def prosody_gestures(self, wav16k: np.ndarray, strength: float = 0.7) -> list:
        """Small nods/tilts that follow the speech rhythm (upstream auto_gestures, which reads a file)."""
        try:
            import soundfile as sf
            from ampixa_talkinghead.gestures import auto_gestures
            with tempfile.NamedTemporaryFile(suffix=".wav") as f:
                sf.write(f.name, wav16k, 16000)
                return auto_gestures(f.name, strength, seed=1)
        except Exception:                                                    # noqa: BLE001 - gestures are optional
            return []

    def close(self) -> None:
        for fa in self.avatars.values():
            try:
                fa.av._render.close()
            except Exception:                                                # noqa: BLE001
                pass
        self.pool.shutdown(wait=False, cancel_futures=True)


SERVICE = AnimatedService()
