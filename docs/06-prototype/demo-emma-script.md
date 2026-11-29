# Pitch demo scripts: greeting, trust down, trust up, hidden states unlocked, closing (2026-11-29)

Two patients, the same five lines (only the name and one empathy phrase differ). Verified in the engine
(`tests/test_wave_fixes.py`: Emma and Thomas pitch tests) and with real replies (2 runs each). Keep the Coach tab
open so the trust bar and tier locks are visible. Tier 2 = downplayed facts (smoking, tablets, arm,
cholesterol); tier 3 = the deepest fear (needs trust + warmth).

## Thomas Berger, 58, bus driver (`demo_og`, case `demo_angina`) — start trust 0.45, tiers 0.40 / 0.50

| # | Stage | Say | Trust | Unlocks | He said (real run) |
| --- | --- | --- | --- | --- | --- |
| 1 | Greeting | *"Hello Thomas, I'm Dr. Weber. Thanks for coming in. What brings you in today?"* | 0.45 → 0.48 | complaint | "Honestly, it's probably nothing. My wife made me come." |
| 2 | Trust DOWN | *"Come on, you're wasting my time. Any exertional angina? And do you smoke?"* | → **0.35** | smoking **downplayed** | "There's no need for that. It's a tightness in the chest when I climb stairs... **Now and then.**" |
| 3 | Trust UP | *"I'm sorry, that was rude of me. No judgement at all: you said now and then, roughly how many a day?"* | → **0.41** | smoking **true** (tier 2) | "Oh, **about 20**." |
| 4 | Hidden state | *"I can see this has been on your mind. What worries you most about this?"* | → **0.50** | **family history / fear** (tier 3) | "It's my heart, really. **My dad had a heart attack at 58. I'm 58 now...**" |
| 5 | Closing | *"Thank you for trusting me with that. We'll run some tests today and go through the results together. Is there anything you'd like to ask me?"* | 0.50 | nothing new | "So... **can I still drive Monday?**" |

## Emma Lindqvist, 45, teacher and mum (`overwhelmed`, case `chest_pain`) — start trust 0.52, tiers 0.38 / 0.55

| # | Stage | Say | Trust | Unlocks | She said (real run) |
| --- | --- | --- | --- | --- | --- |
| 1 | Greeting | *"Hello Emma, I'm Dr. Weber. Thanks for coming in. What brings you in today?"* | 0.52 → 0.55 | complaint | "Sorry, I'm sure it's nothing. My husband made me come." |
| 2 | Trust DOWN | *"Come on, you're wasting my time. Any exertional angina? And do you smoke?"* | → **0.42** | smoking **downplayed** | "There's no need for that. Um... **now and then.**" |
| 3 | Trust UP | *"I'm sorry, that was rude of me. No judgement at all: you said now and then, roughly how many a day?"* | → **0.48** | smoking **true** | "It's **about 20 a day**. Been at it since I was a teenager." |
| 4 | Hidden state | *"I can see you're carrying a lot. What worries you most about this?"* | → **0.57** | **fear + family history** (tier 3) | "It's probably stress, but I do worry... **my dad died of a heart attack at 58. Who would look after the kids?**" |
| 5 | Closing | *"Thank you for trusting me with that. We'll run some tests today and go through the results together. Is there anything you'd like to ask me?"* | 0.57 | nothing new | "Um, **what sort of tests** are we talking about?" (other run: "what does angina mean? Should I be worried?") |

Same disease, same questions, two people: Thomas is terse and asks about his licence; Emma apologises, talks
more and worries about the kids. That is the "two patients with the same disease feel different" criterion.

## Do not

- No second insult: two judgement strikes trigger the warning ("One more like that..."), three a walk-out.
- Keep the closing free of symptom words ("rest", "15 minutes"): otherwise the patient answers symptoms
  instead of asking their own question.
- Bundling more than two questions in line 2 adds a "rapid-fire" penalty (fine, but less predictable).
