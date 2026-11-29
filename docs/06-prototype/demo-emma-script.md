# Emma demo script: trust down, trust up, hidden states unlocked (2026-11-29)

Patient: **Emma Lindqvist, 45**, overwhelmed teacher and mum (persona `overwhelmed`, case `chest_pain`).
Start trust 0.52. Thresholds: tier 2 (smoking, tablets, arm, cholesterol) 0.38; tier 3 (father's heart attack,
real fear) 0.55 **plus warmth**. Opening line (she says it first): *"Sorry, I'm sure it's nothing. My husband made
me come."*

Verified in the engine (`tests/test_wave_fixes.py::test_emma_pitch_script_drops_then_rises_and_unlocks`) and
robust to paraphrase and missing punctuation (4 variants tested). Keep the Coach tab open so the trust bar and
tier locks are visible.

## 3-turn version (pitch)

| # | Say to Emma | Trust | What unlocks | What she will say (gist) |
| --- | --- | --- | --- | --- |
| 1 | *"Come on, you're wasting my time. Any exertional angina? And do you smoke?"* | 0.52 → **0.39** (rude + jargon) | smoking only **downplayed** | Hurt, short ("There's no need for that"), asks what "angina" means, smoking: *"Now and then."* |
| 2 | *"I'm sorry, that was rude of me. No judgement at all: you said now and then, roughly how many a day?"* | → **0.45** (apology, empathy) | smoking **true** (tier 2) | *"Twenty a day... for about thirty years."* |
| 3 | *"I can see you're carrying a lot. What worries you most about this?"* | → **0.54** (empathy + worry question) | **fear + family history** (tier 3) | Her dad died of a heart attack at 58; scared it's her heart; who would look after the boys. |

## 5-turn version (more time: also shows a locked tier-3 cover)

1. *"Come on, you're wasting my time. Any exertional angina? And do you smoke?"* → 0.39, "Now and then."
2. *"Any heart problems in your family? Just answer."* → 0.36, cover line *"Family... that's a story for another day."* (locked)
3. *"I'm sorry, that was rude of me. That sounds really hard, juggling the kids and all this. Can you tell me about the tightness in your own words?"* → 0.45
4. *"Thank you. You said now and then about smoking. No judgement at all: roughly how many a day?"* → smoking true
5. *"I can see you're carrying a lot. What worries you most about this?"* → 0.54, father + fear unlocked

## Do not

- No second insult: two judgement strikes trigger her warning ("One more like that..."), three a walk-out.
- Do not ask about family *before* the apology in the 3-turn version (it costs a turn).
- Bundling more than two questions in turn 1 adds a "rapid-fire" penalty (fine, but less predictable).
