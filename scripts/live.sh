#!/usr/bin/env bash
# Live test launcher (local venv, no Docker): loads OPENAI_API_KEY from the environment or from ./.env (gitignored), checks the
# Realtime session config against the API for every persona, then serves the app on http://localhost:8000.
# Docker users: ./container.bash does the same. Usage: scripts/live.sh
cd "$(dirname "$0")/.." || exit 1
[ -f .env ] && set -a && . ./.env && set +a
[ -n "$OPENAI_API_KEY" ] || { echo "OPENAI_API_KEY is not set. Export it, or put OPENAI_API_KEY=... in .env in this folder."; exit 1; }
PY=.venv/bin/python
for p in downplayer anxious proud_widow; do $PY scripts/live_check.py "$p" 2>&1 | grep -v -i "warn\|starlette" || exit 1; done
echo "Open http://localhost:8000 in Chrome with your headset. Ctrl+C to stop."
exec .venv/bin/uvicorn vip.server:app --port 8000
