# Work split for two people

Current tasks and status: [tasks.md](tasks.md).


The contract between the two halves is the API above plus the JSON schemas in `vip/data/`.
Either person can work without blocking the other.

| | Person A: voice and demo | Person B: patient engine and evaluation |
| --- | --- | --- |
| Owns | `web/`, `/api/realtime/session`, `/api/tts` | `vip/data/`, `vip/prompts.py`, `/api/patient_turn`, `/api/doctor_turn`, `logs/` |
| Day 1 | Connect live voice with the real key; measure P50/P95; tune VAD (semantic vs silence, eagerness, ms) in a noisy room | Mentor-review the case; expand facts with negatives; tune the two personas until they clearly differ |
| Day 1–2 | Persona-matched filler while the patient thinks; patient emotion per state via TTS instructions; interruption handling | Fact validator outside the LLM; write-once ledger of what was said; false-premise and jargon handling |
| Day 2 | Debug panel for judges (facts unlocked live in voice mode via transcript tagging); record a backup demo video | Evaluation harness: doctor personas × patient personas × N runs → contradiction, leak, unlock, false-premise, persona-ID metrics with confidence intervals |
| Demo | Runs the live voice part | Shows the metrics dashboard and persona contrast |

Shared: one 15-minute sync every 3 hours; never change a JSON field name without telling the other.
