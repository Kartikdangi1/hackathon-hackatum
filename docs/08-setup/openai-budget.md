# Keeping OpenAI costs down ($20 credit)

Written 2026-11-28. Budget: Kartik's own $20 OpenAI API credit (platform.openai.com, "Personal" org,
"Default project") until the Avelios key arrives. See [no-openai-key.md](no-openai-key.md).

## Models on the project (from its Limits page, 2026-11-28; verified)

Everything the app uses is available: `gpt-realtime`, `gpt-realtime-mini`, `gpt-4.1-mini`,
`gpt-4o-mini-tts`, `gpt-4o-mini-transcribe`. Also listed: gpt-5.x and gpt-6.x chat models (including
`-healthcare` variants of gpt-6-astra, gpt-6.1-sol, gpt-6.2-astra/sol), `gpt-audio(-mini)`,
`gpt-live-transcribe`, `gpt-transcribe`, and a "Live Audio" family `gpt-live-1` / `gpt-live-1.1`
(50 concurrent sessions). The app does not support `gpt-live-*` yet.

## Where the money goes

1. **Live voice (realtime model)**: by far the largest. Audio tokens are priced much higher than
   text, and every reply re-reads the whole conversation so far, so long sessions get dearer per
   turn (the repeated part is billed at the cheaper cached rate).
2. **Auto demo**: up to 24 doctor + patient text turns, each spoken with TTS.
3. Text turns and fact tagging: small. The long system prompt (case + persona) is identical every
   turn, so OpenAI's automatic prompt caching bills it at the cached rate after the first call.

## Settings on platform.openai.com (owner does these)

- **Budget**: set a monthly budget with email alerts (e.g. alerts at $5 and $10, budget $15).
  It is under the project's or organisation's *Limits* / *Billing* settings. The *Rate limits* table
  (TPM/RPM) only limits speed, not spend; leave it.
- **Allow or block models** (Project settings -> Limits -> Model usage): allow only
  `gpt-realtime-mini`, `gpt-realtime`, `gpt-4.1-mini`, `gpt-4o-mini-tts`, `gpt-4o-mini-transcribe`.
  Then neither a bug nor a leaked key can spend credit on expensive models (gpt-5.5-pro, gpt-6.2-astra).
  State 2026-11-28: "Allow only selected models" with `gpt-realtime-mini`, `gpt-realtime`,
  `gpt-4.1-mini` allowed; `gpt-4o-mini-tts` and `gpt-4o-mini-transcribe` still blocked and must be
  allowed too (TTS for auto demo/spoken text replies; transcription for the doctor's lines in live
  voice). If an error names a dated snapshot (e.g. `gpt-realtime-2025-08-28`), allow that as well.
  The list also shows newer realtime models (`gpt-realtime-1.5`, `gpt-realtime-2`, `gpt-realtime-2.1`,
  `gpt-realtime-2.1-mini`), untested with the app.
- Use a separate key for the app, so it can be revoked without touching anything else.

## Guards in the code (2026-11-28)

| Guard | Default | Change with |
| --- | --- | --- |
| Live voice model suggested by setup | `gpt-realtime-mini` (Enter); `gpt-realtime` for the demo | `-r`, `VIP_REALTIME_MODEL` |
| Max tokens per text reply (patient/doctor turn) | 300; fact tagging 100 | `VIP_MAX_REPLY_TOKENS` |
| Max tokens per live voice reply | 1000 (runaway guard, not a style limit) | `VIP_MAX_VOICE_TOKENS` |
| Live voice auto-stop | 10 min after connecting | `LIVE_MAX_MS` in `web/app.js` |
| Token counter | right panel: input (cached) / output tokens of the live session | - |

Habits: press **Stop** when done talking (an open mic in a noisy room keeps triggering replies);
use the text box or `VIP_FAKE=1`/offline mode for UI work; run the auto demo only when needed;
switch to `gpt-realtime` only for the final demo and recording; `--bench` runs 3 x 10 realtime turns,
so run it sparingly.

Not done (possible next step): conversation truncation for the realtime session, which would cap
the per-turn cost of long interviews.
