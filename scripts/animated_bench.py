"""Benchmark the tuned renderer on the patient portrait: python scripts/animated_bench.py [audio.wav]

Writes frame strips to out/animated/ and prints per-stage timings. Needs the .venv-ap environment (see docs)."""
import sys, time, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from vip.animated.render import FastAvatar, ClipStats, load_wav16k
import cv2, numpy as np

audio = sys.argv[1] if len(sys.argv) > 1 else "out/animated/test_utterance.wav"
t = time.time(); fa = FastAvatar("assets/personas/patient_001/portrait.png"); print("setup s", round(time.time() - t, 2), flush=True)
wav = load_wav16k(audio)
res = {}
for emo, inten, step in [("neutral", 1, 2), ("fear", 0.6, 2), ("fear", 1.0, 2), ("sad", 0.7, 2), ("neutral", 1, 3)]:
    st = ClipStats(); t0 = time.perf_counter()
    n, motion = fa.motion(wav, emo, inten, seed=1)
    st.audio_motion_s = time.perf_counter() - t0
    frames = list(fa.frames(motion, n, head_motion=1.0, step=step, stats=st))
    key = f"{emo}_{inten}_step{step}"
    res[key] = dict(frames=len(frames), audio_motion_s=round(st.audio_motion_s, 2), first_frame_s=round(st.first_frame_s, 2),
                    render_s=round(st.total_s, 2), parts=st.parts, ms_per_out_frame=round(st.ms_per_frame_out, 1), audio_s=round(len(wav) / 16000, 2))
    print(key, res[key], flush=True)
    d = pathlib.Path("out/animated/frames") / key; d.mkdir(parents=True, exist_ok=True)
    for i in (0, n // 4, n // 2, 3 * n // 4):
        (d / f"{i:03d}.jpg").write_bytes(frames[i])
json.dump(res, open("out/animated/bench.json", "w"), indent=1)
