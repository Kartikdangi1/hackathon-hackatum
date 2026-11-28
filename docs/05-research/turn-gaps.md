# How fast real patients answer (PriMock57, measured 2026-11-28)

**Verified** (computed by us): `scripts/primock_gaps.py` on the PriMock57 transcripts (57 mock
primary-care consultations, separate timestamped doctor/patient tracks, CC BY 4.0,
github.com/babylonhealth/primock57; Papadopoulos Korfiatis et al., ACL 2022). Gap = patient's first
word − end of the doctor's turn; overlaps negative; gaps outside −1…5 s dropped (examinations).
Raw numbers: [`data/primock57_gaps.json`](data/primock57_gaps.json).

| Doctor turn | n | P10 | P25 | **P50** | P75 | P90 |
| --- | --- | --- | --- | --- | --- | --- |
| All | 2,435 | −242 | 133 | **446** | 841 | 1,309 |
| Question ("?") | 1,819 | −32 | 235 | **517** | 904 | 1,353 |
| Statement | 616 | −611 | −257 | 198 | 558 | 1,021 |
| Sensitive topic (smoking, family, worry, …) | 247 | −96 | 190 | 443 | 831 | 1,347 |
| Routine | 2,188 | −257 | 127 | 446 | 843 | 1,306 |

Caveats: the consultations were held remotely, so call latency may add a little to every gap; the
sensitive/routine split is a keyword match on the doctor's words.

## What it means for the patient

- Target for answering a question: **~0.5 s median, spread 0.25–1.35 s**. Faster than ~0.25 s
  sounds machine-like; we cannot do overlaps (the model starts after the question ends).
- Sensitive questions do **not** start later in this data; the hesitation is *inside* the answer
  (fillers, restarts), which is what the `HUMAN_DELIVERY` prompt asks for.
- General-conversation literature reports similar or shorter gaps (~200 ms modal across languages,
  Stivers et al., PNAS 2009; longer for dispreferred answers, Kendrick & Torreira 2015). From
  memory, not reopened: unverified.

## Used in the app

Push-to-talk mode draws a target gap per answer from this distribution (`GAP_Q`, `sampleGap` in
`web/app.js`, sampled median 525 ms) and delays `response.create` by
`target − 200 ms release tail − running model time`. The latency panel shows target vs actual.
