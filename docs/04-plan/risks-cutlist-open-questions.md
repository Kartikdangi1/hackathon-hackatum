# Guardrails, risks, cut list and open questions

**Guardrails.** Clinical state lives outside the LLM. Every patient turn is validated against unlocked fact IDs. Minimising ("now and then") is allowed; stating anything the case file contradicts is not, and a revealed fact never reverts. No real patient data; mark everything as training, never diagnosis.

| Risk | Mitigation |
| --- | --- |
| Voice latency or interruption bugs on venue Wi-Fi | Measure from the first prototype; fillers; text fallback; recorded backup |
| Hidden facts leak early | Gating outside the LLM; leak-rate tests |
| Contradictions late in a session | Closed fact ledger + write-once memory; contradiction-rate tests |
| API key cap runs out | Cheap model for rollouts; cache; realtime voice only for the demo |
| Post-visit world drifts from interviewing | Keep it to 2–3 executor tasks tied to what was elicited |
| Crowded field of voice patients | Differentiate on proof: benchmark, replay, post-visit consequences |

**Cut list (decided).** Login and polished UI; multiple specialties; business plan; webcam emotion classification; heavy RL; EPISTEME/CHRONOS learner models; arbitrary trust or empathy scores; 3D or photorealistic avatars.

**Open questions for Avelios.**

- [ ] Demo slot length and judging time
- [x] Submission deadline and required deliverables (Devpost: register Sat 10:00, final Sun 10:00; `../01-challenge/hackatum-rules-and-deadlines.md`)
- [ ] Which OpenAI models (including realtime speech) the capped key allows, and the cap (Avelios key pending; own key's models listed in `../08-setup/openai-budget.md`)
- [ ] Medical safety or disclaimer expectations
- [ ] Would a mentor review our case file?

**Open decisions for the team.**

- [ ] Chest-pain bus driver or Emma (asthma)
- [ ] Realtime speech-to-speech or STT → engine → TTS pipeline (recommendation in `tasks.md`: keep realtime)
- [ ] How much of VITA precompilation to build


---
Source: team knowledge base (Claude Docs), exported 2026-11-27.
