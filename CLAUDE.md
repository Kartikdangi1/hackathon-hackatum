# Instructions for Claude in this repo

- **Every new piece of project information is stored in this repo, under `docs/`**, following the
  structure and rules in `docs/README.md` (matching folder, linked from the index, decisions in
  `docs/04-plan/decisions.md`). Do not store project knowledge in other repos, Claude Docs or chat
  only. Eidothea is only the research tool; its results are copied into `docs/05-research/`.
- Store every detail the user shares, including personal notes and original files (owner's instruction, 2026-11-27). Never commit API keys or passwords.
- Code: `vip/` (FastAPI + prompts + case data), `web/` (static client), `tests/` (`pytest`, offline
  via `VIP_FAKE=1`). Keep tests green.
- Develop on branch `claude/jolly-galileo-gney38` unless told otherwise.
