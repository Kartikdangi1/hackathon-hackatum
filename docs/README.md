# Project knowledge: VIP (hackaTUM 2026, Avelios challenge)

The single source of truth for the team. Start with **Challenge** if you are new, **Plan** if you are building.

## 01 Challenge: what Avelios asked for
- [official-brief.md](01-challenge/official-brief.md): problem, what to build, five directions, hard parts
- [requirements-judging-prizes.md](01-challenge/requirements-judging-prizes.md): must-haves, judging criteria, API key, prizes
- [slides-transcript.md](01-challenge/slides-transcript.md): all 16 slides as text
- [Avelios_Presentation.pdf](01-challenge/Avelios_Presentation.pdf): the original slides
- [hackatum-rules-and-deadlines.md](01-challenge/hackatum-rules-and-deadlines.md): Devpost rules and deadlines (register by Sat 10:00, final Sun 10:00)
- [spoken-brief-data-sheet.md](01-challenge/spoken-brief-data-sheet.md): first notes from the spoken brief (slides win on conflict)

## 02 Context
- [avelios.md](02-context/avelios.md): the company
- [domain-background.md](02-context/domain-background.md): OSCE, SOCRATES, Calgary-Cambridge, VR-CoDES, real patient behaviour

## 03 Ideas: everything we considered
- [avelios-winning-strategy.md](03-ideas/avelios-winning-strategy.md): challenge slides decoded, pipeline limits, results visit (SPIKES), FHIR export, extraction benchmark, ranked ideas, demo script
- [why-standard-patients-fail.md](03-ideas/why-standard-patients-fail.md): hidden assumptions, sycophancy, prior art
- [first-principles-concepts.md](03-ideas/first-principles-concepts.md): canon-locked patient, case closure, write-once ledger, adversarial benchmark
- [research-log-architectures.md](03-ideas/research-log-architectures.md): PALIMPSEST, EPISTEME & CHRONOS, VITA, PROOF, RL self-play, vision and the EU AI Act
- [moonshot-ideation-full.md](03-ideas/moonshot-ideation-full.md): the five-phase exercise in full
- [research-log-summary-original.md](03-ideas/research-log-summary-original.md): the ChatGPT research log as pasted
- [team-brief-v1.md](03-ideas/team-brief-v1.md): first team brief and its review

- [moonshot-merged.md](03-ideas/moonshot-merged.md): **v1–v6 merged and graded**: agreed points, flip-flops, verified facts, unknowns, next step
- [moonshot-brief.md](03-ideas/moonshot-brief.md): self-contained moonshot brief for a zero-context agent: challenge spec, idea/paper/repo matrix, phases 1-5, demo + build spec
- [moonshot-brief-v2.md](03-ideas/moonshot-brief-v2.md): independent second pass on the moonshot brief: source checks, challenge to phases 1-5, Measured-Gate blueprint, build spec and falsifiable tests
- [moonshot-brief-v3.md](03-ideas/moonshot-brief-v3.md): third pass: eight source checks, sixteen cross-disciplinary ideas, red team of the Measured-Gate, Cover-Story patient with a lagging one-way gate, build spec and tests
- [moonshot-brief-v4.md](03-ideas/moonshot-brief-v4.md): fourth pass: finds v3's unlock-timing bug, eight source checks, sixteen ideas from new fields, Sealed Cover Story (arm then release), build spec with the mid-session obedience test first
- [moonshot-brief-v5.md](03-ideas/moonshot-brief-v5.md): fifth pass: nine checks on v4 (go/no-go underpowered, sideband key pitfall, prior art), fifteen ideas from new fields, Memory on Request (pull via a recall tool, untested), build spec and tests
- [moonshot-brief-v6.md](03-ideas/moonshot-brief-v6.md): final pass: eight checks on v5 (speech can precede a tool call, silence timer needs server_vad), fourteen new-field ideas, Memory on Request on a B1R floor, fallback ladder, first three experiments with thresholds and cost
- [moonshot-brief-v7.md](03-ideas/moonshot-brief-v7.md): measured pass: text-only leak test of the single prompt vs the built gate (leaks vs invented denials), cover-sheet fix, release repair still open, fit map, one-day plan with cut line, honest self-grade
- [moonshot-brief-v8.md](03-ideas/moonshot-brief-v8.md): attacks v7, merges the gate fix, measures it on scripts written after the code freeze (safe, but truths rarely come out: pass marks fail), page diff, plan, grade B+
- [moonshot-brief-v9.md](03-ideas/moonshot-brief-v9.md): why earned truths were held back, engine fix, two fresh held-out text runs (round 1 narrowly misses the targets, round 2 meets them on a small sample), plan, grade B+
- [game-dialogue-mechanics.md](03-ideas/game-dialogue-mechanics.md): game NPC dialogue systems (trust, bluff, timers, memory) mapped to the patient

## 04 Plan: what we are building
- [avatar-and-sdk.md](04-plan/avatar-and-sdk.md): WebGL2 human patient avatar + Avatar Generator SDK (age/gender morphing, FACS emotions, Ekman micro-expressions, 3D adaptive trust vector, WebAudio formant lip-sync)
- [patient-realism-roadmap.md](04-plan/patient-realism-roadmap.md): embodied first-person patient, memory of the doctor (teacher difficulty switch), naturalness vs real patients; House M.D. training rejected
- [voice-persona-delivery.md](04-plan/voice-persona-delivery.md): per-reply delivery plans from persona traits (varied openers, gaps, prosody); metrics contract
- [voice-model-choice.md](04-plan/voice-model-choice.md): OpenAI realtime vs Sesame CSM / CosyVoice 2 (keep realtime); temperature not supported, voice choice
- [voice-diversity.md](04-plan/voice-diversity.md): voice profiles: a distinct stable voice and speed per patient (automatic for new ones) plus per-reply variation; verified API voices and limits
- [voice-noise.md](04-plan/voice-noise.md): mic cleaning before the model (RNNoise + gate), measurements, papers
- [voice-turn-taking.md](04-plan/voice-turn-taking.md): live voice turn-taking design (noise gate, unfinished-sentence hold, barge-in)
- [tasks.md](04-plan/tasks.md): **task board: what to do next, by priority and owner, with deadlines**
- [architecture.md](04-plan/architecture.md): final synthesis and diagram
- [demo-and-evaluation.md](04-plan/demo-and-evaluation.md): demo case, metrics, 3-minute script
- [risks-cutlist-open-questions.md](04-plan/risks-cutlist-open-questions.md): guardrails, risks, what we cut, open questions
- [patient-engine-from-resume-pipeline.md](04-plan/patient-engine-from-resume-pipeline.md): patient engine design borrowed from the resume pipeline (have/bridge/gap, verifier, trust/bluff/openness)
- [work-split.md](04-plan/work-split.md): who does what
- [person-a-voice-demo.md](04-plan/person-a-voice-demo.md): Kartik's runbook for voice and the demo
- [decisions.md](04-plan/decisions.md): decision log

## 05 Research
- [turn-gaps.md](05-research/turn-gaps.md): how fast real patients answer (PriMock57, 2,435 replies; median 517 ms after a question)
- [literature-scan-summary.md](05-research/literature-scan-summary.md): findings that change the plan
- [LANDSCAPE.md](05-research/LANDSCAPE.md): full write-up by area
- [probes-ranked-listing.md](05-research/probes-ranked-listing.md): most-cited papers per probe
- [github-repos.md](05-research/github-repos.md): GitHub projects we can adapt fast, ranked, with licences
- [how-to-reproduce.md](05-research/how-to-reproduce.md): rerun the scan with Eidothea
- [data/](05-research/data/): raw scan data: all 1,624 papers with abstracts (`records.jsonl.gz`), tagged catalog, probe counts, citation counts

## 06 Prototype
- [current-version.md](06-prototype/current-version.md): **start here: what the app does now, key numbers, session timeline, open items**
- [stress-test.md](06-prototype/stress-test.md): 7 doctor bots (rude, confused, trickster … empathetic) + Haiku doctor agents against the patient engine: results, bugs fixed, limits
- [demo-emma-script.md](06-prototype/demo-emma-script.md): pitch questions for Emma: trust down, trust up, tier 2 and tier 3 unlocked (verified)
- [post-visit-cards/](06-prototype/post-visit-cards/README.md): 2x2 illustrated post-visit outcomes for the results screen (13 themed scenes + integration snippet)
- [architecture-visual/](06-prototype/architecture-visual/README.md): illustrated architecture slide (real Emma clay/normals/live renders, voice waves, fact gate), PNG for the pitch
- [persona-contrast.md](06-prototype/persona-contrast.md): same 8 doctor lines to four chest-pain personas, style markers measured
- [v0.md](06-prototype/v0.md): what works, what is untested, v1 backlog

## 07 Submission
- [devpost.md](07-submission/devpost.md): every Devpost field, ready to paste
- [pitch-script-final.md](07-submission/pitch-script-final.md): final spoken script, all sections except the Emma questions
- [pitch-3min.md](07-submission/pitch-3min.md): initial 3-minute pitch order, script, hooks
- [pitch-masterplan.md](07-submission/pitch-masterplan.md): **full-stack 3-minute pitch choreography, 2-slide design, and complete feature mapping**

## 08 Setup
- [openai-budget.md](08-setup/openai-budget.md): keep OpenAI costs down on the $20 credit: platform settings and code guards
- [no-openai-key.md](08-setup/no-openai-key.md): run without the OpenAI key: other text providers (Ollama, Groq, Gemini, OpenRouter, custom) + browser voice
- [docker.md](08-setup/docker.md): run VIP in Docker on Mac/Windows with one command (`./container.bash`, `.\container.ps1`)
- [claude-desktop-docker-prompt.md](08-setup/claude-desktop-docker-prompt.md): prompt to build a Docker setup for Mac/Windows on your laptop

[sources.md](sources.md) lists where every piece came from and how far to trust it.

## Rules for adding knowledge
1. New information goes in the matching folder; a new topic gets a new file, linked here.
2. Decisions go in `04-plan/decisions.md`.
3. Label evidence: official (Avelios), verified (source opened), or unverified/hypothesis.
4. Store every detail, including personal notes and original files. Never commit API keys or passwords.
