"""Render the proof-of-concept clip for the portrait and measure sync + speed.

  .venv-ap/bin/python scripts/animated_sample.py [audio.wav] [emotion] [intensity] [step]

Writes out/animated/sample_patient_001.mp4 (audio muxed) and prints a JSON report:
  * rendering speed (ms per output frame, real-time factor, time to first frame)
  * lip-sync PROXY: correlation between the audio's energy envelope and the mouth region's contrast over time, and the lag that
    maximises it (positive = video behind audio). This is a rough objective check, not a SyncNet score."""
import json, pathlib, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import cv2, numpy as np
from vip.animated.render import FastAvatar, load_wav16k
from vip.animated.types import ClipStats
from vip.animated.tts import ffmpeg

audio = sys.argv[1] if len(sys.argv) > 1 else "out/animated/test_utterance.wav"
emotion = sys.argv[2] if len(sys.argv) > 2 else "fear"
inten = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
step = int(sys.argv[4]) if len(sys.argv) > 4 else 2
out = pathlib.Path("out/animated/sample_patient_001.mp4")

t = time.perf_counter(); fa = FastAvatar("assets/personas/patient_001/portrait.png", step=step); setup = time.perf_counter() - t
wav = load_wav16k(audio)
st = ClipStats(); t0 = time.perf_counter()
n, motion = fa.motion(wav, emotion, inten, seed=1)
t_motion = time.perf_counter() - t0
jpgs = list(fa.frames(motion, n, head_motion=0.9, step=step, stats=st))
total = time.perf_counter() - t0

p = subprocess.Popen([ffmpeg(), "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", "25", "-c:v", "mjpeg", "-i", "-", "-i", audio,
                      "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)],
                     stdin=subprocess.PIPE)
for j in jpgs: p.stdin.write(j)
p.stdin.close(); p.wait()

# --- lip-sync check: inner-lip opening from MediaPipe face landmarks on every output frame ---
from ampixa_talkinghead.detector import FaceLandmarks
fl = FaceLandmarks()
vals = []
for j in jpgs:
    m = fl.mesh(cv2.cvtColor(cv2.imdecode(np.frombuffer(j, np.uint8), 1), cv2.COLOR_BGR2RGB))
    vals.append(np.nan if m is None else abs(m[14, 1] - m[13, 1]) / max(1e-6, abs(m[152, 1] - m[10, 1])))   # lip gap / face height
vals = np.array(vals, dtype=np.float64); ok = ~np.isnan(vals); vals[~ok] = np.nanmean(vals)
detected = float(ok.mean())
open_sig = (vals - vals.mean()) / (vals.std() + 1e-6)
hop = 640                                                                        # 25 fps at 16 kHz
rms = np.array([np.sqrt(np.mean(wav[i * hop:(i + 1) * hop] ** 2)) for i in range(n)]); rms = (rms - rms.mean()) / (rms.std() + 1e-6)
best = max(((float(np.corrcoef(rms[max(0, -l):n - max(0, l)], open_sig[max(0, l):n - max(0, -l)])[0, 1]), l) for l in range(-8, 9)))
zero = float(np.corrcoef(rms, open_sig)[0, 1])
rep = dict(video=str(out), size_mb=round(out.stat().st_size / 1e6, 2), frames=n, audio_s=round(len(wav) / 16000, 2),
           model_setup_s=round(setup, 2), audio_to_motion_s=round(t_motion, 2), first_frame_s=round(st.first_frame_s, 2),
           render_s=round(st.total_s, 2), ms_per_output_frame=round(st.ms_per_frame_out, 1),
           realtime_factor=round(st.total_s / (len(wav) / 16000), 2), step=step, emotion=emotion, intensity=inten,
           lipsync=dict(face_detected_frames=round(detected, 3), corr_at_zero_lag=round(zero, 3), best_corr=round(best[0], 3), best_lag_ms=best[1] * 40,
                 note="lip-gap vs audio energy; lag>0: mouth trails the audio by that many ms. A rough objective check, not a SyncNet score"))
json.dump(rep, open("out/animated/sample_report.json", "w"), indent=1); print(json.dumps(rep, indent=1))
