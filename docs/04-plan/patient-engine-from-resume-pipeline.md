# Patient engine, borrowed from the resume pipeline

Idea (Kartik, 2026-11-28): the resume pipeline in `Kartikdangi1/Resume` already solves our hardest
problem in another domain. It writes text that adapts to each job posting, yet it can never claim
anything that is not in `profile.py`: it can stretch (pick, reorder, rephrase, bridge to a related
skill) but it cannot invent (a business skill that does not exist is a "gap" and is never written).
That is exactly "the patient may downplay, but may never lie about the case".

Verdict: **port the pattern, not the code.** The resume code is LaTeX-, job- and MCP-specific
(the profile alone is about 1,500 lines). The four ideas below are about 400 lines of new code in
`vip/` and map one to one.

## The mapping

| Resume pipeline (file) | What it does there | Patient engine equivalent |
| --- | --- | --- |
| `profile.py` | Single source of truth: every bullet, metric, skill (EN + DE) | `vip/data/case_*.json`: the fact ledger |
| `BULLET_VARIANTS` | Same facts, alternate wording, **same numbers** | Per fact: `true`, `minimised`, `lay` phrasings. Only `true` may carry the exact numbers; `minimised` may drop them but never contradict |
| `SUMMARY_VARIANTS` (picked by JD keywords) | Pre-approved summary chosen per posting | Persona opening/attitude variants chosen by the doctor's style (warm vs. rushed) |
| `match_engine.py` (concept vectors, submodular pick) | Which bullets cover the JD best, diminishing returns | Which facts the doctor's question touches; reveal 1-2 per turn, never repeat |
| `jd_fit.tools`: have / bridge / gap | Tool on profile / sibling tool / not on profile (never written) | **have** = fact in the case, disclose if unlocked · **bridge** = adjacent fact answers it ("pain at night?" → the rest-pain negative) · **gap** = not in the case → `unknown_policy` ("not sure", plausible negative), never a new symptom |
| `jd_fit.proximity`: close / stretch / far | Is this job worth generating for? | Is the question on-case / tangential / off-case (small talk answered from the life story, no medical content) |
| `verify_generation.py` | Verbatim check + "no invented numbers" + language check | **Turn validator**: every medical claim and number in the reply must belong to an unlocked fact; no symptom/medicine/diagnosis term outside the case; no jargon the persona does not know |
| Cover letter P1/P3 free, P2 verified metric | Free prose around a verified core | Free, natural speech around verified fact content: naturalness from the LLM, truth from the ledger |
| `SOFT_SKILLS` (closed list + evidence bullet) | Soft skill only with evidence | Emotional cues from a closed list, each tied to an evidence fact (fear → `family_hx`) |
| `lint_profile()` | Catches broken profile entries before a batch | `lint_case()`: minimised vs. true consistent, numbers present, unlock rules complete |
| ATS round trip (`ats_verify.py`) | Extract text like a parser, compare with source | Transcript round trip: tag facts in what was actually spoken (`/api/tag_facts`), compare with what the engine claimed → leak detection |
| `eval_ranking.py`, 600-draft verification run | Measured, never tuned by eye | Evaluation harness: N simulated doctors × personas, contradiction/leak/unlock rates with confidence intervals |
| `_autotrim` tiers | Fit one page | Persona length budget: the introvert trims to one sentence, the anxious one rambles |

## What the resume pipeline does not have (the new part)

The resume is stateless: one job in, one PDF out. A consultation has state across turns:

- **Unlocked set**: facts the doctor has earned so far.
- **Said ledger (write-once)**: every claim already spoken, so later turns cannot contradict it.
- **Trust score** (0-1): rises with open questions, empathy and plain language; falls with interruptions, judgement and jargon. Tier-2/3 facts unlock only above a persona threshold (`theta_f`).
- **Bluff score** (persona parameter): the chance a tier-2 fact comes out minimised first ("now and then") instead of true. Bluffing is always the `minimised` phrasing, never a contradiction, which is the "stretch but never fully lie" rule.
- **Openness** (introvert ↔ extrovert): reply length budget and how readily tier-1 facts are volunteered.

A persona is then just a parameter vector: `{trust_start, theta_by_tier, bluff, openness, vocabulary, voice}`.
Same case + different vector = same facts, different person, which is exactly the judging line
"two patients with the same disease feel different".

## Turn loop (fits the latency budget)

1. Doctor utterance → concept tags (cheap: keyword/synonym match, as in `match_engine`) + trust delta.
2. Gate: have / bridge / gap per touched fact; check unlock condition and trust ≥ θ.
3. One LLM call: speak naturally using ONLY the allowed facts, in their allowed phrasing (true or minimised).
4. Validator (deterministic, milliseconds): claims ⊆ allowed facts, numbers ⊆ allowed numbers, no foreign medical terms, no unknown jargon. Fail → regenerate once or fall back to the fact's pre-written phrasing.
5. Append to the said ledger; update trust.

In live voice (realtime model) steps 1-2 run on the transcript between turns and update the session
instructions; the validator runs on the reply transcript (as `/api/tag_facts` does now) and flags leaks
for the judge panel and the metrics.

## Where to start (owner: Person B)
1. Extend the case schema: `phrasings: {true, minimised, lay}`, `concepts`, `theta`.
2. `vip/engine.py`: state (unlocked, said ledger, trust) + gate (have/bridge/gap).
3. `vip/validate.py`: the verifier (port the "no invented numbers" check from `verify_generation.py`).
4. Persona vectors in `personas.json`; `lint_case()`.
5. Measure: 2 personas × 3 doctor bots × 30 runs, contradiction and leak rate before/after the validator.

Evidence label: design based on reading the resume repo's CLAUDE.md, `verify_generation.py`'s contract and
`jd_fit.py`'s gate; no resume code has been run for this.
