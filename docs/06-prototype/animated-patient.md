# Animated photoreal patient (branch `feature/animated-patient`)

One patient, Thomas (persona `anxious`, chest pain), as a lip-synced, emotion-aware video face on the existing consultation page.
Base: `combined-personas`. Nothing was merged into `main` or `personas`.

## Run it (Apple silicon, Python 3.12, Chrome)
```
scripts/animated_setup.sh        # once: isolated .venv-ap (~800 MB) + pinned model code; weights (~173 MB) download on first run
scripts/animated_run.sh          # http://localhost:8765  -> press "Animated video consultation"
.venv-ap/bin/python scripts/animated_sample.py   # proof-of-concept video + sync report -> out/animated/
.venv-ap/bin/python scripts/animated_bench.py    # renderer benchmark
.venv-ap/bin/python scripts/animated_e2e.py      # drives the real page in Chrome (typed input)
.venv-ap/bin/python -m pytest tests -q           # 193 pass (animated API tests skip where numpy is missing)
```
Needs `OPENAI_API_KEY` (env or `.env`) for replies and voice; without it: offline stubs + macOS `say`.

## Architecture
mic (Web Speech) -> `/ws/animated` -> **existing** `engine_api.engine_patient_turn` (only author of text, facts, trust, mood) -> expression plan
(`vip/animated/expression.py`) -> TTS wav per phrase -> Ampixa renders frames from that same wav -> browser plays the wav and picks the frame
from the audio clock (`web/animated.js`). Idle (listening/thinking) = cached looping clips per emotion. If rendering fails, audio continues.

## Model decision (verified in code, not assumed)
Ampixa TalkingHead (Apache-2.0, Ditto-based, Core ML, no PyTorch, 173 MB): audio-driven lips, 8 emotion labels (no intensity), `head_motion`,
scripted head gestures, automatic blinks. **No native streaming**: it renders whole clips, so we render phrase by phrase.
Others (LivePortrait, MuseTalk, MuseTalk-MLX, LiveTalking) were not installed: Ampixa fit the disk (1 GB free at start) and worked.

## Measured on this M2 / 8 GB (idle machine; see noise note)
| | upstream default | here |
|---|---|---|
| render, ms per output frame | 745 | **40-46** (step 3), 57 (step 2) |
| why | warp net on `ALL` = 480 ms | warp `CPU_AND_GPU` 91 ms; warp (CPU process) overlaps decode (GPU); every 3rd frame rendered, rest blended |
| lip-audio correlation | 0.05 (mouth stayed ajar in pauses) | **0.48**, best lag +40 ms (one frame); lip gap 0.040 speaking vs 0.006 in pauses |

Conversation latency (typed input, real page): engine 1.7-3.4 s, first TTS 1.2-1.9 s, first audio ~3.4-5 s after the student stops, face moving ~1 s later.
**Targets of 2 s audible / 3 s animated are NOT met**: the engine's LLM call alone exceeds them. Render throughput is ~real time, so long
replies show 1-2 s gaps between phrases and some held frames.
Noise note: other macOS services (ANE compiler, Spotlight) pushed load to 35 later in the session; the same config then ranged 46-127 ms/frame.
A paste-back worker process was tried and removed (no reliable gain).

## Emotions (only what the model supports)
Engine `emotion_weights` + mood -> smoothed over turns (EMA, gradual relaxation) -> one label at restrained intensity (cap 0.45-0.8),
blended toward neutral; confusion adds a head tilt, relief a nod; lips return to rest in pauses. Anxiety/pain = low `fear`, sadness = `sad`,
frustration = low `angry`. No FACS, gaze target or breathing exist in the model, so "discomfort" is only a subtle worried face.

## Limitations
- One portrait (Thomas). Other patients need a folder under `assets/personas/<id>/persona.json`.
- Voice input uses Chrome's Web Speech; it adds ~1 s and needs headphones for voice barge-in (else the speakers are transcribed).
- Interrupting stops audio/video but the engine already counted the full reply as said.
- Frames are 640 px JPEG over WebSocket; 12.5 fps of true renders, blended up to 25.
- Not tested with a real microphone (headless Chrome has none).
