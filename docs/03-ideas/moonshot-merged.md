# Moonshot series v1–v6: merged and graded (2026-11-28)

Sources: `moonshot-brief.md` (v1) … `moonshot-brief-v6.md`, plus what this repo built and measured.
Each version saw only the previous one. Grades judge the documents, not the people.
Tags: [V] verified/measured · [H] hypothesis/untested.

## 1. The story in one table

| Ver | Recommended direction | Key correction it made | Error found later (by) | Grade |
| --- | --- | --- | --- | --- |
| v1 | Canon-locked engine: deterministic gate + paraphrasing voice; prove realism live (ledger, naturalness, judge tricks) | Broad idea/paper/repo matrix; built-system pitfalls listed | Overclaimed guarantees; latency 1.1 s vs its own numbers ≈1.6 s; a mis-cited denoiser paper; PriMock57 called real patients (they are mock) (v2) | **C+** |
| v2 | Three-state gate: minimise or hint, **never falsely deny**; beat a steelman single prompt | Core idea already published; new risk: gate miss → invented "no" | Its `/commit` "heard-text" ledger impossible: truncation deletes the transcript (v3) | **B+** |
| v3 | Cover-story patient; gate runs beside the reply, only adds truths | Found the truncation limit [V]; complete cover story so misses stay vague | Timing bug: truth only on the 3rd ask; repeat-question exploit (v4) | **B** |
| v4 | Sealed cover story: arm after ask 1, model releases on follow-up; baseline B1R | Fixed v3 bug; verified `session.update` limits [V] | Go/no-go test underpowered (120/arm < 138 needed) (v5) | **B+** |
| v5 | Memory on Request: model calls `recall` tool; truth enters only then | Power calc [V]; function calling listed for gpt-realtime-2.1 [V] | Leaned on an unconfirmed forum report; arm-release kept needlessly (v6) | **B+** |
| v6 | Recall tool **on a B1R floor**; first test if plain B1R leaks at all | Occam reorder; experiments with thresholds and cost; pre-call speech is allowed [V] | Convergence table partial (v5 records little of v1–v2) (self-stated) | **A−** |

## 2. What every version agreed on (stable)

- Fact-gating and trust thresholds are **published**; no novelty claim for the gate (v2, v5, v6).
- The opponent is a **steelman single prompt** (B1 → B1R), not a weak baseline (v2–v6).
- Headline risk = **invented denials / premature leaks**, not latency (v2–v6).
- Edge = **proof and measurement** in the judge's own session, not architecture (v1, v2, v6).
- Keep: sealed case hash, calibration debrief, two personas on one case, harness (v4–v6).

## 3. What flip-flopped

| Topic | Path | Final |
| --- | --- | --- |
| Where the gate sits | before reply (v1–v2) → beside, lagging (v3) → arm/release (v4) → pull via tool (v5–v6) | Tool pull, **only if** B1R leaks |
| Session prompt contents | facts removed (v1) → full cover story (v3–v6) | Cover sheet, sensitive facts minimised |
| Validator in voice | blocks output (v1) → cannot block audio (v2) | Post-hoc flags only |

## 4. Facts that are true now (this repo) [V]

- Live voice runs (OpenAI realtime, WebRTC); user tested it repeatedly.
- PriMock57: patient reply gap after a question median 517 ms; 6.34 fillers/100 words; median 6 words/turn.
- Naturalness score: sessions scored 9–59/100 (best 59: fillers match; too wordy; ~1.8 s hands-free).
- Built: transcript-gated turns, RNNoise + gate, push-to-talk, per-reply delivery plans, inner life,
  visit memory, engine backend (`/api/engine/*`), voice profiles; 59 tests pass.
- **Not built into the page:** the engine gate (backend only). **Not built anywhere:** recall tool, arm/release.
- `session.temperature` rejected; `ballad` voice accepted.

## 5. What is NOT known (all [H])

- Whether plain B1R leaks in voice (E1) — the whole plan branches on this.
- Whether the realtime model calls `recall` reliably and how long a call stalls speech (E2).
- Any leak, false-denial or contradiction rate for any variant.
- How any voice-diversity change sounds (nobody has listened).

## 6. Grade of the whole story

| Criterion | Grade | Why |
| --- | --- | --- |
| Self-correction | A | Each version found a real flaw in the previous one, mostly with sources |
| Evidence for the final direction | **D** | Zero live experiments on the recommended mechanism |
| Fit with what is built | C | Final plan sidelines the built per-turn gate; built work becomes the fallback |
| Actionability | A− | v6 gives ordered experiments, pass marks and costs |
| Time realism (~1 day left) | C | Recall tool + harness + 3 experiments is risky before Sun 10:00 |
| **Overall** | **B** | Strong reasoning, unproven core; the next step is measurement, not more briefs |

## 7. Next step (from v6, unchanged)

Run **E1** (B1R leak test, 40 adversarial voice episodes, pass ≤ 2/40, ~$0.05/episode). If B1R
passes, ship B1R + debrief + live proof UI and stop building gates. If it fails, the engine already
built is the fastest gate to wire in; the recall tool is the upgrade.
