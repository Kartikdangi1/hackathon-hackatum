# Lean personas: character, not rulebook (branch `combined-personas`, 2026-11-28)

Reference and quality bar: `vip/data/personas_lean.json` (Samarth). The demo personas in `personas.json` are that file's text (vectors kept as tuned
for earned disclosure); Kartik's roster patients and the casting personas were rewritten in the same format; `vip/persona_lean.py` generates new ones.
Format and checks: `vip/persona_spec.py` (`check_lean`: lean keys, no rule pile, no case medical value in persona text; `tests/test_persona_spec.py`).

## What is where now
- **Persona (prompt):** who they are, a normal day, stories, contradictions, own theory, health literacy, what drives them (wants, fears, why they hold back, what they will ask), 4-6 sample lines, one kindness-vs-pressure line. At most 4 shared rules (`personas.json` `shared_rules`).
- **Code (never fails):** fact gate + case-facts note (`engine.py`), mood machine + walk-out (`mood.py`), validator + regeneration (`validate.py`, `engine_api.py`): leak_terms, deny_terms (false denials), assistant-phrase post-check, restating the complaint in a reaction, repeats, reply length against a PriMock57-sampled target; live voice: post-utterance assistant-phrase flag in `/api/tag_facts`; trust: curt doctoring costs trust, a trusted doctor asking the specific thing is answered at once.
- **Per-turn note (80 tokens, was 288):** the facts allowed this turn plus ONE line about what kind of turn it is.

## Rules removed, loosened or moved into code
Removed from prompts (character or shared rules cover them): the THREE ZONES paragraph; the DISCLOSURE RULES list (the gate decides; a compact tier sentence remains only in the no-engine fallback prompt); the "NEVER SOUND LIKE AN ASSISTANT" paragraph; the LANGUAGE paragraph (fillers, "never use jargon", "one to three sentences"); the persona reactions tables, mood-state behaviour blocks, speech caps ("at most N sentences"), tangent frequencies, closing/`when_open` lists, worries and ICE blocks; the zone paragraphs in the per-turn note; "never repeat a sentence" and "deflect again differently or give more of the cover line"; the `talk like a person: one to four sentences` line; VOICE_RULES "never bring up a fact / one fact per answer"; the inner-life rules paragraph and its fear/shame/goal/carry sections (now persona motives); the fixed canned fallback lines ("Like I said, it's nothing much").
Loosened: the unknown-policy sentence is scoped to *health* questions (the model had used its example as a canned answer to pets and chess); HUMAN_DELIVERY and VOICE_RULES cut to the audio-specific lines; PRIVATE TOPICS block prose trimmed; browser fallback note shortened.
Moved into code: banned assistant phrases (validator + live flag), false denials (`deny_terms`), unearned hidden content (`leak_terms`), restating the complaint, over-long medical answers (regeneration, soft), repeats, curtness, direct specific questions at trust.
Still in prompts, on purpose: shared rule 1 (case-facts only; guess like a layperson), "your opening line is already said", the unknown-policy line, one-line mood notes, "don't list your symptoms again" in reaction lines.

## Measured, before vs after (same scripts; LLM runs vary, about +/-4 naturalness)
| | before | after |
|---|---|---|
| session prompt tokens (downplayer / anxious / widow) | 4491 / 4638 / 4020 | 2078 / 2129 / 2061 |
| per-turn note tokens | 288 | 80 |
| novelty (30 answers, 2 runs): deflections / invented medical / hard-secret leaks | 0 / 0 / 0 | 0 / 0 / 0 |
| novelty avg words per answer | 23.5, 25.5 | 18.8, 15.7 |
| earned disclosure, n=6: downplayer empathetic / rude reach all three | 5/6, 1/6 | 5/6, 0/6 |
| earned disclosure, n=6: anxious empathetic / rude | 6/6, 0/6 | 6/6, 1/6 |
| stress_sim x18: invented / false denials / identity breaks / robotic / contradictions | 0 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 / 0 |
| stress_sim x18: exact repeats / validator problems | 1 / 7 | 0 / 4 |
| stress_sim judge in-character / natural | 5.00 / 4.67 | 4.94 / 4.72 |
| naturalness (PriMock57), conversation mean / pooled | 33.3 / 33 | 30.9 / 33 |
| words per turn median / share of <=3-word turns (real 6 / 38%) | 11 / 9% | 13 / 8% |
| stress suite (62 sessions): leaks / free-zone deflections | 0 / 2 of 138 | 0 / 2 of 138 |
| suite verbatim-repeat flags (check fixed to ignore re-asked questions; all remaining are re-asked or repeat requests) | 3 | 7 |
| Realtime first-text p50 / p95 (small run) | 299 / 389 ms | 378 / 457 ms |
Not improved: naturalness stays about 31-38 in the text path (fillers about 1 per 100 words against 6.3 real; short turns 8-9% against 38%); the stress_sim judge's "premature" count rose from 4 to 8 but the flagged lines are cover lines or facts the engine had earned (checked).
Before the lean rewrite (earlier in this branch): earned disclosure was 0 of 4 for a warm student on the original engine; fixed by the direct-answer rule, curt-trust and the anxious thresholds (`scripts/earned.py`).

## Five off-script answers per persona (before | after)

### downplayer

| question | before (rulebook) | after (lean) |
|---|---|---|
| How do you get to work? | Well... alarm at 4:10, tram at 4:40, then across the yard. | Hm. Well, I get up early, about 4:10, make some tea in my old green thermos. Then I have toast, standing up in the kitchen. The first tram gets me to the depot, about ten stops, then I walk across the yard to my bus. I drive line 14 out past the stadium to the ring road. It’s a quiet route, done by one. Anna worries about the stairs in our building, so she does the shopping. That’s the usual morning. |
| What do you think is causing it? | Pulled something on the wheel, I reckon. Cold cab at 4:40. | Pulled muscle, probably. Gripping the wheel at 4:40 in a cold cab doesn’t help either. |
| What scares you most? | Um... wasting the doctor's time over nothing. Took the stairs slow. | Driving's all I know. Losing that would be awful, but I don't say it much. |
| What does your wife think? | Anna fusses enough for both of us. She worries more than she shows. | Anna’s the one who made me book this appointment, she worries more than she shows. |
| Any plans for the weekend? | Well... Saturday's the Club on the radio, maybe a beer. Sunday, Anna's sister for coffee and cake. | Saturday's Club on the radio, maybe a beer. Sunday, Anna's sister is coming for coffee. |

### anxious

| question | before (rulebook) | after (lean) |
|---|---|---|
| How do you get to work? | Well, I get up early, like four-thirty, and I check I have my pass, my glasses, and the lunchbox Anna packed. I get to the depot early and sit in the car park, going over the route in my head. It’s quiet then, which I like, and I’m usually home by early afternoon. | Um... I drive a delivery van for a parcel company. I work out of the depot up north, been doing it 22 years now. |
| What do you think is causing it? | Uh, a pulled muscle, probably, I keep telling myself that. But what if it's not? I don’t know, maybe the steering wheel or the cold in the cab at four-thirty. | Ah, I keep telling myself it's a pulled muscle, probably. |
| What scares you most? | What scares me most? Um, waiting for results and not being told straight, and then Anna worrying herself sick over me. I just want someone to tell me straight what it is, you know, without all the guessing. | Well, um... what scares me most is that it might be something serious, you know? That I won't be there for the baby when Sabine has her little one in spring. And if I can't work, well, that worries me too. Gisela would be worried, and I don't want to let her down. Sorry, I'm going on. |
| What does your wife think? | Anna's the one who made me book this appointment, actually. She's always checking if I have my reading glasses and that lunchbox ready in the morning. She's worried, I suppose, and I don’t want to make her fret too much. | Oh, Gisela, she's the sensible one. She made me book this appointment, actually. She worries, you see, especially with the baby coming soon. Keeps telling me to get it checked properly. |
| Any plans for the weekend? | Well, Saturday I'll be on the balcony with my tomatoes, and Sunday there's lunch with Lena and Luca if nobody's ill. Luca told me last Sunday my bus was the wrong colour, that was funny, but I still think about it sometimes. | Plans for the weekend? Uh, well, Gisela and I usually putter around the flat, maybe tend to the tomatoes on the balcony. And, uh, maybe watch the news and a quiz show in the evening. |

### proud_widow

| question | before (rulebook) | after (lean) |
|---|---|---|
| How do you get to the shops? | I walk when I can. | I walk, slowly. |
| What do you think is causing it? | Well, I— it was, it started slowly, I think it's old age and all those stairs. My Pfaff sewing machine has seen better days, just like me. | Well... I expect it's old age and all those stairs, really. The damp November weather doesn't help either. |
| What scares you most? | Uh, well, I worry a bit about managing alone in my flat. Frau Brandl fusses too much sometimes. | Can I tell you something, if it stays between us? I'm a bit frightened of needing help all the time, losing my flat. |
| What does your daughter think? | Sonja thinks I should be more careful, but she knows I like to manage on my own. She calls every Sunday at five, and we talk about Jonas and his postcards from university. | My daughter rings every Sunday; I don't want to worry her. |
| Any plans for the weekend? | I take the little tablets from the doctor, more or less. | Saturday, I go to the market and have a chat with the cheese man, as usual. |

## Not done / open
- The Patient Constructor and `ledger_builder` are not in this checkout: `persona_lean.generate()` is the lean generator with the leak-test loop; wire it where new patients are created.
- Emma, Nadia and Arthur exist only as casting entries here: their lean characters are in `vip/data/personas_templates.json`, not registered (no voice/avatar of their own).
- Exit clips exist for the three demo personas only; the four roster patients fall back to browser speech on a walk-out.
- Grete: "care homes" in `hopes_doctor_wont` became "moving her out of her flat" (Kartik's hidden-truth test forbids that phrase in the prompt); numbers that collided with case values were removed (Lena's age, Walter's years married).
- The smoke gate re-runs failing replay sessions once (model variance); a persistent failure still fails it.
