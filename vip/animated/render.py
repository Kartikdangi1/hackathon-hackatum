"""Tuned Ampixa TalkingHead renderer for an 8 GB Apple-silicon MacBook (measured, see docs/06-prototype/animated-patient.md).

What is different from `Avatar.speak()` upstream:

* Core ML compute units: the upstream default (`ALL`) runs the warp network at ~480 ms/frame on an M2;
  `CPU_AND_GPU` runs it at ~90 ms/frame. The decoder already lands on `CPU_AND_GPU` (its Neural-Engine output fails
  upstream's own accuracy check on this machine).
* Frames are returned one at a time (JPEG bytes) while the clip is still rendering, instead of one finished mp4.
* `step` > 1 renders only every step-th frame and blends the frames in between, so the frame rate the student sees
  stays 25 fps while the expensive networks run on 1/step of the frames.
* `emotion` is blended with neutral by an intensity in [0, 1] (upstream only has a discrete label).
* The blink schedule is a running counter, so short phrases do not all blink at the same offset.

Nothing here generates medical content: it only turns audio (already produced from the persona engine's reply) into
pixels.
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Callable, Iterator

import numpy as np

from vip.animated.types import ClipStats

FPS = 25
LIP_KP = (5, 6, 12, 14, 17, 19, 20)     # implicit keypoints that carry jaw/lip motion (largest speech-driven variance, measured)
EMOTIONS = ("angry", "disgust", "fear", "happy", "neutral", "sad", "surprise", "contempt")
NEUTRAL = EMOTIONS.index("neutral")
OUT_SIZE = int(__import__("os").environ.get("VIP_ANIM_SIZE", "640"))     # streamed frame edge in px
JPEG_Q = int(__import__("os").environ.get("VIP_ANIM_JPEG", "82"))


class FastCoreMLRenderer:
    """warp + decoder on CPU_AND_GPU (same API as upstream CoreMLRenderer)."""

    batch = 4

    def __init__(self, warp_units: str = "CPU_AND_GPU", decoder_units: str = "CPU_AND_GPU"):
        from ampixa_talkinghead import weights
        from ampixa_talkinghead.renderers import _CoreMLModel
        self.warp = _CoreMLModel(weights.path("coreml/warp.mlpackage"), warp_units)
        self.decoder = _CoreMLModel(weights.path("coreml/decoder.mlpackage"), decoder_units)
        self.units = (warp_units, decoder_units)

    def __call__(self, f_s, kp_s, kp_d):
        feeds = [{"f_s": f_s[i], "kp_s": kp_s[i:i + 1], "kp_d": kp_d[i:i + 1]} for i in range(len(kp_s))]
        feats = self.warp.predict(feeds)
        outs = self.decoder.predict([{"feat": next(iter(f.values()))} for f in feats])
        return np.concatenate([next(iter(o.values())) for o in outs], 0)


class PipelinedRenderer(FastCoreMLRenderer):
    """Warp in a worker process on `warp_units` (CPU by default), decoder in this process on the GPU: while the GPU decodes
    batch k the CPU already warps batch k+1. Throughput = max(warp, decode) instead of warp + decode."""

    def __init__(self, f_s, warp_units: str = "CPU_ONLY"):
        import pickle
        import subprocess
        import sys
        from ampixa_talkinghead import weights
        from ampixa_talkinghead.renderers import _CoreMLModel
        self.decoder = _CoreMLModel(weights.path("coreml/decoder.mlpackage"), "CPU_AND_GPU")
        self.units = (warp_units, "CPU_AND_GPU")
        self._pickle = pickle
        self.proc = subprocess.Popen([sys.executable, "-m", "vip.animated.warp_worker", warp_units],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        pickle.load(self.proc.stdout)                                    # ("ready", units)
        self._send(("init", np.ascontiguousarray(f_s)))

    def _send(self, msg):
        self._pickle.dump(msg, self.proc.stdin, protocol=self._pickle.HIGHEST_PROTOCOL)
        self.proc.stdin.flush()

    def submit(self, kp_s, kp_d):
        self._send(("warp", np.ascontiguousarray(kp_s), np.ascontiguousarray(kp_d)))

    def collect(self):
        return self._pickle.load(self.proc.stdout)[1]

    def decode(self, feat):
        outs = self.decoder.predict([{"feat": feat[i:i + 1]} for i in range(len(feat))])
        return np.concatenate([next(iter(o.values())) for o in outs], 0)

    def close(self):
        try:
            self._send(None)
            self.proc.wait(timeout=3)
        except Exception:
            self.proc.kill()


def blend_motion(a: dict, b: dict, w: float) -> dict:
    """(1-w)*a + w*b for every numeric array in two motion dicts (expression deltas, pose, translation)."""
    out = {}
    for k, va in a.items():
        vb = b.get(k)
        if isinstance(va, np.ndarray) and isinstance(vb, np.ndarray) and va.shape == vb.shape and va.dtype.kind == "f":
            out[k] = (1.0 - w) * va + w * vb
        else:
            out[k] = va
    return out


class FastAvatar:
    """One portrait, models kept loaded, clip -> streamed frames."""

    def __init__(self, portrait: str | Path, step: int = 2):
        import cv2
        self.cv2 = cv2
        from ampixa_talkinghead import Avatar
        from ampixa_talkinghead._compositor import PutBack
        t0 = time.perf_counter()
        self.av = Avatar(str(portrait), renderer="realtime")
        self.setup_s = time.perf_counter() - t0
        self.pipelined = bool(int(__import__("os").environ.get("VIP_ANIM_PIPELINE", "1")))
        if self.pipelined:
            self.av._render = PipelinedRenderer(self.av.info["f_s_lst"][0])
        else:
            self.av._render = FastCoreMLRenderer()
        self.av.backend = "coreml-fast"
        if self.av.network_backend == "onnx":
            self.av._stitch = self.av._onnx_networks().stitch
        else:                                              # torch fallback keeps upstream's own path
            self.av._render = None
        self.pb = PutBack()
        self.step = step
        self.blink_counter = 0                             # running frame counter: continues across phrases
        self._rest = {}
        base, M = self.av.info["img_rgb_lst"][0], np.array(self.av.info["M_c2o_lst"][0], dtype=np.float64)
        s = OUT_SIZE / max(base.shape[:2]) if OUT_SIZE and max(base.shape[:2]) > OUT_SIZE else 1.0
        if s != 1.0:                                       # paste-back straight at the streamed resolution (4x cheaper)
            base = self.cv2.resize(base, (round(base.shape[1] * s), round(base.shape[0] * s)), interpolation=self.cv2.INTER_AREA)
            M = np.diag([s, s, 1.0]) @ (M if M.shape[0] == 3 else np.vstack([M, [0, 0, 1]]))
        self.base, self.M = np.ascontiguousarray(base), M
        self.t_jpeg = 0.0

    # ---- audio -> motion -------------------------------------------------------------------------------------
    def _rest_exp(self, emotion, intensity):
        """Expression of the face resting in silence with this emotion (mouth at its resting shape). Cached."""
        key = (emotion, round(intensity, 1))
        if key not in self._rest:
            saved = self.blink_counter
            _, sil = self._motion_raw(np.zeros(16000 * 2, dtype=np.float32), emotion, intensity, seed=3)
            self.blink_counter = saved
            self._rest[key] = np.mean([m["exp"].reshape(21, 3) for m in sil[10:]], axis=0)
        return self._rest[key]

    @staticmethod
    def pause_weights(wav16k, n):
        """Per-frame weight 0..1 = how 'silent' the audio is (smoothed): 1 in a real pause, 0 while speaking."""
        hop = 640
        rms = np.array([np.sqrt(np.mean(wav16k[i * hop:(i + 1) * hop] ** 2)) if i * hop < len(wav16k) else 0.0 for i in range(n)])
        thr = 0.06 * max(float(np.percentile(rms, 90)), 1e-4)
        quiet = rms < thr
        run = np.zeros(n, bool)
        i = 0
        while i < n:                                            # keep only pauses of >= 4 frames (160 ms): not stop consonants
            if quiet[i]:
                j = i
                while j < n and quiet[j]:
                    j += 1
                if j - i >= 4:
                    run[i:j] = True
                i = j
            else:
                i += 1
        k = np.array([0.25, 0.5, 0.75, 1.0, 0.75, 0.5, 0.25]); k /= k.sum()
        return np.clip(np.convolve(run.astype(float), k, mode="same"), 0, 1)

    def motion(self, wav16k: np.ndarray, emotion: str | None, intensity: float, seed: int, close_pauses: bool = True):
        """Per-frame motion dicts. `intensity` blends the emotion's motion toward neutral (1 = full label). With `close_pauses`
        the jaw/lip keypoints go back to the resting mouth during silent stretches: the model otherwise leaves the mouth
        ajar between sentences (measured: lip gap 0.031 in pauses vs 0.034 while speaking, neutral face)."""
        n, motion = self._motion_raw(wav16k, emotion, intensity, seed)
        if close_pauses and emotion is not None:
            rest = self._rest_exp("neutral", 0.0)     # lips rest closed whatever the emotion (fear/surprise label parts them); brows/eyes keep it
            w = self.pause_weights(wav16k, n)
            for i, m in enumerate(motion):
                if w[i] > 0.01:
                    e = m["exp"].reshape(21, 3).copy()
                    e[list(LIP_KP)] = (1 - w[i]) * e[list(LIP_KP)] + w[i] * rest[list(LIP_KP)]
                    motion[i] = {**m, "exp": e.reshape(m["exp"].shape)}
        return n, motion

    def _motion_raw(self, wav16k: np.ndarray, emotion: str | None, intensity: float, seed: int):
        import ampixa_talkinghead.avatar as A
        av = self.av
        n = math.ceil(len(wav16k) / A.SR * A.FPS)
        feat = av._audio_features(wav16k, n)
        A._seed(seed)
        rng = np.random.default_rng(seed)
        av._noise = lambda: rng.standard_normal((1, 80, 265), dtype=np.float32)
        if av._motion is None:
            from ampixa_talkinghead.onnx_runtime import OneStepMotion
            av._motion = OneStepMotion(av._onnx_networks(), lambda: av._noise())
        if emotion is None or emotion == "neutral" or intensity <= 0.02:
            return n, av._motion_seq(feat, NEUTRAL)
        idx = EMOTIONS.index(emotion)
        full = av._motion_seq(feat, idx)
        if intensity >= 0.98:
            return n, full
        rng = np.random.default_rng(seed)                  # same noise for both -> only the emotion differs
        av._noise = lambda: rng.standard_normal((1, 80, 265), dtype=np.float32)
        neutral = av._motion_seq(feat, NEUTRAL)
        return n, [blend_motion(a, b, intensity) for a, b in zip(neutral, full)]

    # ---- motion -> frames --------------------------------------------------------------------------------------
    def frames(self, motion, n: int, head_motion: float = 1.0, gestures: list | None = None,
               step: int | None = None, stats: ClipStats | None = None) -> Iterator[bytes]:
        """Yield n JPEG frames (25 fps) in order, as soon as each is available."""
        import ampixa_talkinghead.avatar as A
        from ampixa_talkinghead.gestures import gesture_offsets
        from ampixa_talkinghead.ops.motion_stitch import MotionStitch
        av, kw, info = self.av, self.av.kw, self.av.info
        step = max(1, step or self.step)
        ctrl = dict(kw["overall_ctrl_info"])
        if head_motion != 1.0:
            ctrl["pose_gain"] = float(head_motion)
        ms = MotionStitch(av._stitch)
        ms.setup(N_d=kw["N_d"], use_d_keys=kw["use_d_keys"], relative_d=kw["relative_d"], drive_eye=kw["drive_eye"],
                 delta_eye_arr=kw["delta_eye_arr"], delta_eye_open_n=kw["delta_eye_open_n"],
                 fade_out_keys=tuple(kw["fade_out_keys"]), fade_type=kw["fade_type"], flag_stitching=kw["flag_stitching"],
                 is_image_flag=info["is_image_flag"], x_s_info=info["x_s_info_lst"][0], d0=None, ch_info=kw["ch_info"],
                 overall_ctrl_info=ctrl)
        ms.set_Nd(n)
        ms.idx = self.blink_counter
        self.blink_counter += n
        gest = gesture_offsets(gestures or [], len(motion))
        x_s, f_s = info["x_s_info_lst"][0], info["f_s_lst"][0]
        kp = [ms(x_s, motion[i], **gest[i]) for i in range(n)]            # cheap, and keeps ms.idx (blinks) in order
        picks = list(range(0, n, step))
        if picks[-1] != n - 1:
            picks.append(n - 1)
        t0 = time.perf_counter()
        self.t_jpeg = 0.0
        render = av._render
        prev_i, prev_img = None, None
        done = 0
        batches = [picks[b:b + render.batch] for b in range(0, len(picks), render.batch)]

        def batch_args(ids):
            return (np.concatenate([kp[i][0] for i in ids]).astype(np.float32),
                    np.concatenate([kp[i][1] for i in ids]).astype(np.float32))

        def rendered():
            """(ids, images) per batch. Pipelined: warp(k+1) runs in the worker while the GPU decodes batch k."""
            if not isinstance(render, PipelinedRenderer):
                for ids in batches:
                    yield ids, render([f_s] * len(ids), *batch_args(ids))
                return
            render.submit(*batch_args(batches[0]))
            for k, ids in enumerate(batches):
                feat = render.collect()
                if k + 1 < len(batches):
                    render.submit(*batch_args(batches[k + 1]))
                yield ids, render.decode(feat)

        for ids, imgs in rendered():
            for i, img in zip(ids, imgs):
                if prev_i is not None:
                    for j in range(prev_i + 1, i):               # frames we skipped: linear blend of the neighbours
                        w = (j - prev_i) / (i - prev_i)
                        yield self._jpeg(((1 - w) * prev_img + w * img))
                        done += 1
                yield self._jpeg(img)
                done += 1
                if stats is not None and stats.first_frame_s == 0:
                    stats.first_frame_s = time.perf_counter() - t0
                prev_i, prev_img = i, img
        if stats is not None:
            stats.frames, stats.rendered, stats.step = n, len(picks), step
            stats.total_s = time.perf_counter() - t0
            stats.ms_per_rendered = 1000 * stats.total_s / max(1, len(picks))
            stats.ms_per_frame_out = 1000 * stats.total_s / max(1, n)
            stats.parts = {"paste_jpeg_s": round(self.t_jpeg, 2), "networks_s": round(stats.total_s - self.t_jpeg, 2)}

    def _jpeg(self, chw) -> bytes:
        t = time.perf_counter()
        hwc = self.pb.to_hwc(chw.astype(np.float16) if chw.dtype != np.float16 else chw)
        frame = self.pb(self.base, hwc, self.M)
        ok, buf = self.cv2.imencode(".jpg", frame[:, :, ::-1], [self.cv2.IMWRITE_JPEG_QUALITY, JPEG_Q])
        self.t_jpeg += time.perf_counter() - t
        return buf.tobytes()


def load_wav16k(path: str | Path) -> np.ndarray:
    import librosa
    wav, _ = librosa.load(str(path), sr=16000)
    return wav
