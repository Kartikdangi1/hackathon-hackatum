# Literature scan summary (Eidothea)

Personality plus selective disclosure is already published (Patients With Personality, May 2026), so our edge must be voice, canon locking, false-premise robustness, post-visit consequences and statistically sound evaluation. Source: 29 arXiv probes, 1,624 papers, abstracts only; full write-up in `LANDSCAPE.md` (this folder).

| Finding | Evidence (abstract level) | Change to the plan |
| --- | --- | --- |
| Closest competitors exist | [Patients With Personality](https://arxiv.org/abs/2606.17441), [MedConceal](https://arxiv.org/abs/2604.08788), [PatientSim](https://arxiv.org/abs/2505.17818), [DischargeSim](https://arxiv.org/abs/2509.07188) | Cite and differentiate in the pitch |
| Sycophancy is the fastest-growing area (5.9×) | [SYCON Bench](https://arxiv.org/abs/2505.23840) "Turn of Flip" | Adopt as the false-premise metric |
| Persona drift is measurable | [Multi-turn RL personas](https://arxiv.org/abs/2511.00222): prompt-to-line, line-to-line, Q&A consistency | Adopt as consistency metrics |
| Simulated users are unreliable proxies | [Lost in Simulation](https://arxiv.org/abs/2601.17087): up to 9-point swings across simulator LLMs | Run the harness on at least two backbones |
| VP evaluations lack validated judges | [Multi-rater VSP evaluation](https://arxiv.org/abs/2610.29312) | Validate the LLM judge on about 50 human-labelled turns |
| Turn-taking has benchmarks | [Full-Duplex-Bench](https://arxiv.org/abs/2503.04721) | Reuse its metrics for the latency report |
| Prompt evolution beats RL | [GEPA](https://arxiv.org/abs/2507.19457) | Tune personas with prompt evolution, not RL |
| Clinical nonverbal affect is nearly empty (34 papers) | probe count | Keep webcam emotion cut |

Not found on arXiv: EasyMED (may be ACL-only). The v0 prototype is on branch `claude/jolly-galileo-gney38` of `Kartikdangi1/hackathon-hackatum`.


---
Source: team knowledge base (Claude Docs), exported 2026-11-27.
