# Voice model choice: OpenAI realtime vs Sesame CSM / CosyVoice 2 (2026-11-28)

Question (Kartik): switch to Sesame CSM-1B or CosyVoice 2, which can do raw vocal distress
(gasping, crying, pain, frailty) that OpenAI's voices smooth out? Input: a ChatGPT comparison pasted
by Kartik (its claims are unverified).

## Decision: keep OpenAI realtime for the demo; add an open TTS only behind the existing TTS path, later

| Factor | For our case (chest-pain history-taking) |
| --- | --- |
| Clinical picture | Stable exertional angina: **no pain at rest**, he is talking calmly in a GP office. No gasping, slurring or crying needed. The pasted comparison itself says realtime wins for "diagnostic history-taking" |
| What judges score | Naturalness, staying in character, consistency, a working demo. Realtime already gives timing, barge-in and rule-following; our delivery engine adds variation |
| Hardware | CSM/CosyVoice need a 16 GB+ GPU server. Docker on Mac has no GPU; team laptops can't host it |
| Latency | Cascade (LLM → TTS) adds ~300–500 ms on top of our ~0.5 s target, and loses native barge-in |
| Time | ~30 h left: a new streaming audio pipeline is the riskiest possible change |

When it **would** be worth it: a case whose clinical cue is in the voice (asthma attack/COPD
breathlessness: the Emma case; stroke slurring; frail elderly). Then: keep the realtime model for the
dialogue logic or a text LLM, and swap only the voice. Our architecture already has the seam:
`/api/tts` (auto demo, text mode) can call a different TTS (ElevenLabs hosted, or CosyVoice 2 on a GPU
server), and the delivery plan (`vip/delivery.py`) already produces per-reply prosody instructions
that such a TTS can take.

## Related checks (verified 2026-11-28 against the live API)

- `session.temperature` is **rejected** by the GA realtime API ("Unknown parameter"), so the "temperature
  0.8–1.0" tip does not apply. Variation comes from the per-reply delivery plans instead.
- Voice `ballad` is accepted. Patient voices stay male: `ash` (downplayer), `verse` (anxious);
  `ballad` is the alternative to A/B by ear. Coral/Shimmer/Sage are female-sounding: wrong for Thomas.
- "Force short turns": already done (per-reply length in the delivery plan; base prompt 1–3 sentences).
