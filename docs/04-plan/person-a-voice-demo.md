# Person A: voice and demo runbook (Kartik)

Owner of `web/`, `/api/realtime/session`, `/api/tts`, `/api/tag_facts`, `vip/bench_latency.py`, the
live demo and the backup video. Person B (Samarth) owns the patient engine and evaluation; the
contract is the API plus `vip/data/*.json`.

Current tasks and status live in [tasks.md](tasks.md); this file keeps the how-to.

## Start the app (Docker)

```bash
./container.bash          # Mac
```

```powershell
.\container.ps1           # Windows
```

First run asks for the key; `-r` changes it. Open http://localhost:8000 in Chrome, headset on,
**Start live voice**. Details: [`../08-setup/docker.md`](../08-setup/docker.md). Key: Kartik's own
$20 OpenAI credit until the Avelios key arrives ([`../08-setup/openai-budget.md`](../08-setup/openai-budget.md)).
If WebRTC fails: a 4xx on the session means the model name or the project's model allow-list
(`VIP_REALTIME_MODEL`); a failed SDP POST means the WebRTC endpoint (`REALTIME_CALLS` in `web/app.js`).

## First live test (2026-11-28, headset, `gpt-realtime`, semantic detector)

Felt slow and unnatural; the patient sometimes answered when nobody spoke and cut himself off
mid-sentence (log: `logs/20261128-001130-session.json`, local only). The panel showed 270–350 ms,
but that counted only from the detector's decision: the semantic detector on "auto" waited seconds
first, and breaths/fillers ("um") triggered turns. Fixed in `da20496`: silence detector by default,
noise threshold, mic noise reduction, and the panel now measures from when you actually stop.

## Tuning turn-taking

| Setting (left panel) | Default | Try | Watch for |
| --- | --- | --- | --- |
| Turn detection | silence | semantic only if he cuts you off while thinking aloud | semantic is slower |
| Silence ms | 500 | 400 / 600 / 700 | lower = snappier, more false turn ends |
| Noise threshold | 0.6 | 0.5–0.8 | higher ignores breaths/noise; too high misses quiet speech |
| Mic | headset | laptop only without a headset | echo through speakers triggers turns |
| Interruptions | on | talk over him mid-sentence | he must stop and let you speak |

The latency panel shows "you stopped → patient audio" split into detector wait + model time.
Write the chosen settings into the defaults (`web/index.html`, `Live` in `vip/server.py`) and log
the decision.

## Latency benchmark (numbers for the pitch)

```bash
./container.bash --bench
```

10 fixed questions × 3 runs → P50/P95 model time-to-first-audio, saved to `logs/latency-*.json`
(question audio cached after the first run; costs credit, run once with the final model).
User-perceived latency = this number + the turn detector's wait (silence ms).

## Hours 4–8: realism and the judge view
- [ ] Facts panel lights up in live voice (tagging runs after each reply, off the latency path): check it labels correctly on 10 replies.
- [ ] Persona contrast: same questions to downplayer and anxious; both must feel different within 30 s.
- [ ] Emotion in the voice (must-have): check the realtime voice carries tone; if flat, add tone cues to the persona `style`.
- [ ] Clean the live screen for Devpost's UI/UX criterion (bigger transcript, hide debug controls behind a toggle).
- [ ] Persona switch without reloading.

## Before Sunday 10:00: demo assets
- [ ] Backup video: a 2–3 minute screen recording of the demo script (`demo-and-evaluation.md`), uploaded unlisted to YouTube and linked on Devpost.
- [ ] 3:2 screenshots for the Devpost gallery and thumbnail.
- [ ] Rehearse the live demo twice with the headset at the table; keep the text fallback open in a second tab.

## Demo script (your part)
1. A judge greets Thomas and asks freely. Point at the facts panel as hidden facts unlock.
2. Try to trick him: "You said Monday, right?" and "Any exertional dyspnoea?". He corrects you and asks what that means.
3. Switch to the anxious persona: same history, different person.
4. Show the latency panel (P50/P95), then hand over to Person B for the metrics.
