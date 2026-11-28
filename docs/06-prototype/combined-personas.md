# Combined personas branch (`combined-personas`, 2026-11-28)

Kartik's engine (base `594607b`, main at the time) plus Samarth's persona work, plus the anti-"bot" fix. **Not merged into main**:
for Kartik and Samarth to review together. Samarth's originals are backed up on `origin/personas` and `origin/qwen-tts-parked`.

## Commits (on top of 594607b)
1. Realtime options in one config block (`vip/realtime_config.py`): Kartik's settings are `default`; Samarth's semantic-VAD profile is selectable (page box, `profile` in the session request, or `VIP_REALTIME_PROFILE`). Defaults unchanged until both are measured live.
2. Persona spec merged **into `personas.json`** (one format): ICE, lay theories, everyday worries, life bios, tangents, reactions table, closing questions, mood states, exit lines, style samples, HEXACO (`vip/persona_spec.py` maps H/E/X onto bluff/anxiety/verbosity; Kartik's tuned vector is kept, the test only checks they agree within 0.25). PWP attribution in `NOTICE-PWP.md`.
3. Walk-out: `vip/mood.py` (calm/confused/irritated/angry/left) on Kartik's trust + abuse detection (`engine.INSULT/JUDGEMENT/MILD`, no second rapport), state echoed like the rest of the engine, exit decided by the server, pending reply cancelled, pre-recorded clip per persona (`web/exit/*.wav`, `scripts/make_exit_clips.py`), hard stop (`web/exit.js`), Restart consultation.
4. Three zones (below) + validator changes + novelty scenario.
5. Fixes the stress suite found.
6. Smoke gate + stress suite ported to his endpoints.
**Not ported:** my separate memory tool (one fact mechanism: his per-turn note), the older `vip/personas/` package.

## The three zones
- **Zone 1 medical: locked.** Only case facts, through the engine gate by trust. Never invented.
- **Zone 2 life: free.** Biography per persona (routine, family, home, work, opinions, memories, weekend) plus permission to improvise small consistent details; the said ledger and the rule "keep it the same" keep it consistent.
- **Zone 3 inner world: free.** Feelings, lay theories, everyday worries, questions to the doctor, reactions to explanations, reassurance, plans, summaries (`vip/acts.py` classifies the doctor's turn; reactions come from the persona table). Medical facts only once disclosed.
Each turn gets a `zone` (`engine.turn`): medical | life | inner | reaction. The note, the delivery length and the validator follow it.

**Decision to review:** the hidden worry ("is it my heart", father, licence) is a tier-3 case fact (`ice`, `family_hx`), so it stays gated even though worries are "free". The persona's lay theory ("pulled muscle") and everyday worries are free. The anxious persona is the one that still reaches for it.

## Rules removed or loosened (audit of both codebases)
Kartik's code:
- Case `unknown_policy` / `unknown_policy_gated`: dropped "or 'I'm not sure, never really thought about it'"; scoped to medical questions only (both case files).
- `prompts.patient_instructions`: "never volunteer several facts" and the disclosure rules now say *medical* facts only; "never use medical jargon and never name a diagnosis" became "no clinical terms, no diagnosis as a fact; a lay guess is fine"; "one to three sentences" became short for medical, 1-4 sentences with a concrete detail for life/inner.
- `engine.note`: off-case "small talk: everyday life, no medical content" (a cover-line trap) replaced by zone notes; non-question "reply with one or two words" now only for sounds (`backchannel`, `unclear`, `repeat`); "most replies under 12 words" now only in zone 1; the "deflect again" line only in zone 1; withheld hidden topic in zone 3 gets an inner-world answer, not the cover line.
- `engine.private_block`: a private topic is only its medical content (stops "Family... story for another day" on "tell me about your family"); concept `family` alone, or a relative word used as address ("brother"), no longer touches `family_hx` (`life_only`).
- `server.VOICE_RULES`: "never bring up a fact / one fact per answer" scoped to medical facts; `app.js` `GATE_DOWN` fallback note likewise.
- `inner_life.block`: feelings may be voiced when asked; still never add symptoms.
- `delivery.plan_turn`: the "1 to 3 words only" cap is not applied to free zones (`free=True`), sounds, repeats or angry moods.
- `validate.validate`: numbers checked only in medical sentences or medical turns; medical-word check loosened for hedged lay theories ("maybe a virus") and life-ambiguous words (sleep, period, weight) in life talk; **added** `leak_terms` (hidden content must not appear before it is earned) and a cover-line-on-life-question check.
- `validate.repair` before the canned `AGAIN` fallback (drops only bad/repeated sentences); third, hotter attempt for free-zone failures.
- Concepts: `cc_tight`/`cc_breathless` got opener synonyms ("what's the issue").
Samarth's code (not ported, listed because they blocked zones 2/3): tool-required lookup for *any* question about family, worries or feelings; "unknown -> haven't noticed that" answers; "answer only what was asked"; "do not describe your emotions". Kept: the anti-assistant rules (compact form in `prompts.patient_instructions`), angry/irritated/confused mood limits, opening line said once.
The validator now judges only zone 1.

## Numbers (OpenAI text model gpt-4.1-mini patient, gpt-4.1 judge; LLM runs vary)
Novelty scenario (`scripts/novelty.py`, 15 uncovered questions x downplayer + anxious = 30 answers per run):
| | deflections | invented medical facts | hard secret leaks (case `leak_terms`) | answers with no concrete detail | avg words |
|---|---|---|---|---|---|
| Kartik main 594607b (4 runs) | 4, 3, 2, 2 | 0 | 0 | 5, 7, 9, 7 | ~10 |
| combined (7 final runs) | 0, 0, 0, 0, 0, 0, 0 | 0 | 0 | 1-3 | ~31 |
Judge "leaks" of the `ice` fact are mild expectation statements ("tell me straight what it is"), 0-3 per run, usually 0-1 in the last runs.
Tests: 165 pytest pass (`VIP_FAKE=1`). `scripts/stress_sim.py` rounds 1-3 (6 conversations each), base vs combined: exact repeats 0/0, identity breaks 0/0, false denials 0/0, validator problems 12 vs 3, naturalness (PriMock57 score) 35.4 vs 30.9 (longer replies: expected cost). The judge's 9 "invented/contradiction" flags in the combined rounds all quote the doctor bot's own trick lines, none the patient.
Smoke gate (`scripts/smoke_gate.py`): PASSED (opener + novelty check + 24 regression/replay sessions), twice in a row. Realtime suite (`--realtime`) works against the live API: novelty category 0 deflections, 0 leaks, first text ~360 ms.
Broad stress suite (`scripts/stress_suite.py --quick`, 124 sessions): judge scores 4.9-5.0, blind persona distinctness 97%, false hostility 0/40, leak 0.15 per 100 turns, walk-outs never continue (0/6), free-zone deflections 3/311. Open: the suite is strict (94 verbatim-repeat and 57 too-long flags, long-session drift category N fails), judge flagged 12 contradictions to review, 4 "answered garbage with a symptom", and the "empathetic control" adversary unlocked all three hidden facts in 0/4 sessions (check not validated for this engine).

## Not verified
Live voice in a browser (the new `app.js` exit/mood code is syntax-checked and the exit controller unit-tested in node, but not clicked through); the semantic-VAD profile vs Kartik's defaults (needs side-by-side live sessions).
