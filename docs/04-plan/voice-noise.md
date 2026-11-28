# Live voice: cleaning the mic before the model (2026-11-28)

Owner: Person A. Code: `cleanMic` in `web/app.js`; vendored `web/vendor/noise-suppressor/`
(`@sapphi-red/web-noise-suppressor` 0.4.1, MIT, RNNoise + noise-gate AudioWorklets + WASM, ~380 KB,
served locally so venue Wi-Fi does not matter). Pairs with
[voice-turn-taking.md](voice-turn-taking.md).

## Chain

mic (browser echo cancellation + auto gain) → **RNNoise** (neural denoiser, 48 kHz) → **noise gate**
(opens at −45 dBFS, closes 7 dB lower after 350 ms) → WebRTC → OpenAI noise reduction (`near_field`)
→ server silence detector → transcript gate in the browser (noise/fillers dropped).

Between words the model receives true silence, so its turn detector and transcriber never see room
noise. "Voice tuning" lets you switch: RNNoise + gate (default) · gate only · browser filter only ·
off, and set the gate level. If the filter fails to load it falls back to the raw mic (status line says so).

Browser noise suppression is **off** when RNNoise runs: stacking denoisers adds artefacts that
hurt recognition (see Iwamoto et al. below).

## Measured in the page (synthetic noise, 2026-11-28)

| Input | Gate only | RNNoise alone | RNNoise + gate |
| --- | --- | --- | --- |
| Noise at −60 dB | silent | – | silent |
| Room-like (brown) noise −44 dB | – | −75 dB (−31 dB) | – |
| Room-like (brown) noise −59 dB | – | −97 dB (−38 dB) | – |
| White hiss −35 dB | – | −37 dB (−2 dB) | gate decides |

RNNoise removes room/hum-like noise strongly and barely touches white hiss (a known weakness); the
gate covers the quiet residue. **Not yet tested with a real voice in a noisy room.**

## Research (from memory, abstracts not reopened this session: unverified citations)

| Work | Point for us |
| --- | --- |
| Valin, "A Hybrid DSP/Deep Learning Approach to Real-Time Full-Band Speech Enhancement" (RNNoise), MMSP 2018, arXiv:1709.08243 | Tiny GRU predicting band gains; real-time on CPU; what we run |
| Schröter et al., DeepFilterNet / DeepFilterNet2/3 (ICASSP 2022, IWAENC 2022, Interspeech 2023) | Stronger real-time denoiser; upgrade if RNNoise is not enough (no browser build vendored) |
| Rong et al., GTCRN (ICASSP 2024) | Ultra-light (~50k params) denoiser; the vendored package also ships it (`loadGtcrn`), untested |
| Westhausen & Meyer, DTLN, Interspeech 2020 (arXiv:2005.07551) | Real-time LSTM denoiser from the DNS challenge |
| Reddy et al., Interspeech DNS Challenge (2020) | Benchmark these denoisers were compared on |
| Iwamoto et al., "How bad are artifacts?: Analyzing the impact of speech enhancement errors on ASR", Interspeech 2022 | Denoising can *hurt* recognition through artefacts → one denoiser, not three; A/B it |
| Silero VAD (snakers4/silero-vad, MIT, no paper) | Speech-specific gate (vs our energy gate) if keyboard clicks/voices still pass |

## Next if needed

- Real-room A/B: same 2-minute script with each filter mode; compare phantom turns and transcript errors.
- Swap the energy gate for Silero VAD (speech-only) if non-speech sounds still open it.
- Try GTCRN / DeepFilterNet if RNNoise leaves too much.
