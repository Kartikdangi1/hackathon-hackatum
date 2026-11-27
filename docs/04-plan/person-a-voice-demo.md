# Person A: voice and demo runbook (Kartik)

Owner of `web/`, `/api/realtime/session`, `/api/tts`, `/api/tag_facts`, `vip/bench_latency.py`, the
live demo and the backup video. Person B (Samarth) owns the patient engine and evaluation; the
contract is the API plus `vip/data/*.json`.

## Hour 0: get the key and prove voice works
1. Ask Avelios on Discord for the capped OpenAI key (team name, both members, one contact person).
2. Run it:

```bash
pip install -r requirements.txt
```

```bash
export OPENAI_API_KEY=sk-...
```

```bash
uvicorn vip.server:app --port 8000
```

3. Chrome → http://localhost:8000 → headset on → **Start live voice** → "Hello, what brings you in?"
4. If WebRTC fails: check the status line. A 4xx on the session means the model name; set
   `VIP_REALTIME_MODEL` to what the key allows (ask Avelios which realtime model is enabled). A
   failed SDP POST means the WebRTC endpoint; the URL is `REALTIME_CALLS` at the top of `web/app.js`.

## Hour 1: measure latency (numbers for the pitch)

```bash
python -m vip.bench_latency --runs 3 --patient downplayer
```

10 fixed questions × 3 runs → P50/P95 time-to-first-audio, saved to `logs/latency-*.json`. Question
audio is cached after the first run (keys are capped). Record results in `docs/06-prototype/v0.md`.
User-perceived latency = this number + the turn detector's wait.

## Hours 2–4: tune turn-taking in a noisy room

| Setting | Try | Watch for |
| --- | --- | --- |
| Turn detection | semantic (default) vs silence threshold | Does he cut you off while you think aloud? |
| Silence ms (silence mode) | 500 / 600 / 800 | Lower = snappier, but more false turn ends |
| Interruptions | Talk over him mid-sentence | He must stop and let you speak |
| Mic | Headset, noise suppression on | Background chatter triggering turns |

Write the chosen settings into the defaults in `web/index.html` and log the decision.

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
