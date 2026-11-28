# Persona engine V0

Install `requirements.txt` and run the following from the repository root. Configurations and source references are under `vip/personas/data/`. The three cases are synthetic educational drafts pending clinical review.

```sh
python -m vip.personas list
python -m vip.personas auto --offline --case asthma --patient open --doctor expert --save logs/persona-demo.json
python -m vip.personas human --offline --case headache --patient forgetful
python -m vip.personas replay logs/persona-demo.json
```

Compare patients using the same presentation and interviewer.

```sh
python -m vip.personas auto --offline --case asthma --patient talkative --doctor expert --turns 7
python -m vip.personas auto --offline --case asthma --patient reserved --doctor expert --turns 7
```

Compare interviewing strategies using the same patient setup.

```sh
python -m vip.personas auto --offline --case asthma --patient open --doctor novice --graph
python -m vip.personas auto --offline --case asthma --patient open --doctor expert --graph
```

Use `--rag`, `--graph`, or both for the experimental modes. In prompt-only hosted mode the model asks one question or ends the interview. Retrieval filters a small, shared set of general concepts by presentation, access tier, collection and transcript evidence. Essential safety questions remain accessible across tiers. Lexical lookup gives transparent routing for this corpus. An embeddings comparison remains open. Graph mode chooses an approved question by policy and executes its exact authored wording. The tests and demos establish deterministic software behaviour. Educational effectiveness and hosted model reliability remain open.

Hosted retrieval adds general notes to the doctor prompt. Offline retrieval alone records eligible notes while the mock runs its usual plan. Combined graph and retrieval mode ranks the eligible graph questions and records extra notes for replay. In the psychosocial graph, privacy and consent answers gate the sensitive branch. A directly entered human question must meet the patient's case conditions, which include current privacy and minimum turn for sensitive facts.

To use hosted inference, set `OPENAI_API_KEY` or configure the existing `VIP_TEXT_PROVIDER` variables, omit `--offline`, and optionally pass `--model` and `--seed`. Model-specific seed and JSON schema support vary. Do not store provider credentials in the repository.

```sh
python -m vip.personas bench --offline --case asthma --patient open --doctor expert --rag --graph --runs 40
```

The command measured 40 offline sessions and 520 turns on the development machine.

| Metric | Median (ms) | P95 (ms) |
| --- | ---: | ---: |
| Initialization (one cold load and 39 warm loads) | 0.0810 | 0.0976 |
| First turn | 0.2054 | 0.2218 |
| Subsequent turns | 0.3593 | 0.4117 |
| Patient question routing | 0.0278 | 0.0302 |
| Knowledge lookup | 0.2938 | 0.3641 |
| Patient clause rendering | 0.0018 | 0.0028 |
| Approved first text and total turn | 0.3400 | 0.4115 |

Autonomous elapsed time includes the doctor decision. Human timing starts at text receipt. In hosted mode first token reports the first classifier or doctor content delta as applicable. First speakable measures when approved text is ready to emit. Offline runs have zero model-token samples. Hosted inference and audio playback latency require separate measurements. No API credentials were configured for these runs.

## Architecture decisions

- **Authored patient clauses.** Unrestricted generation could contradict a case or invent undisclosed facts. A local policy matches known questions, authorizes fact disclosure, and renders only first-person approved text. An optional hosted classifier handles unmatched non-sensitive paraphrases via IDs and neither controls disclosure nor supplies spoken facts. Authored clauses trade phrasing variety for reproducible ground truth, transparent privacy rules and a small critical path. Sensitive phrasing coverage is deliberately conservative. Case-specific recollection variants and beliefs are explicit.
- **Personality and clinical facts.** All patients can use all three cases. The style, verbosity, authored memory variants, belief selection, and delivery controls produce observable behaviour. HEXACO scores are descriptive profile data for eventual calibration. V0 does not assert that a numeric trait predicts a particular individual's behaviour. Reassuring and pressuring phrases in the conversation can alter patient delivery without changing medical truth.
- **Doctor capability.** The prompt baseline receives the public presentation and spoken dialogue. The case diagnosis, reference evaluation and undisclosed answers stay outside its input. Retrieval controls external knowledge access. Approved graph actions provide a structural interview constraint. Neither technique removes pretrained medical knowledge. The graph stays general to the three supported presentations.
- **Session ownership.** One bounded consultation object keeps authoring data separate from mutable patient state and records the public dialogue, enabled policies, config digest, model, seed, questions and timings. Saved trajectories replay text and timings without inference. Use this boundary to batch sessions later.

## Implementation checkpoint

- `vip/personas/schemas.py`, `catalog.py` and `data/` own versioned, validated authoring and protocol data.
- `patient.py` owns approved disclosure and portrayal. `doctor.py` owns the interview policy. `knowledge.py` owns the optional public guideline graph and filters. `provider.py` adapts the existing VIP text configuration.
- `engine.py` owns per-encounter state, turn commits, and the shared bridge. `__main__.py` exposes autonomous and human runs, playback, and benchmarks.
- The full suite and a 1,200-session offline matrix exercised every case, doctor, patient and knowledge mode. The matrix completed within the configured turn limits and released all session objects when callers dropped their references.
- Open work includes clinician review, live credentialed inference, and connecting the text bridge to the teammate's voice path.

See the [text bridge](personas-integration.md) and [upstream audit](personas-upstream.md). V1 should begin with clinician review of the cases and permission gates, a blinded transcript comparison, and first-audio benchmarking through the teammate bridge.
