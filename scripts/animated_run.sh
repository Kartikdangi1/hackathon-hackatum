#!/usr/bin/env bash
# Run the whole app (existing consultation page + animated patient) from the isolated environment.
#   scripts/animated_run.sh [port]      then open http://localhost:<port> in Chrome and press "Animated video consultation"
# Needs OPENAI_API_KEY in the environment or in .env (replies + voice); without it the offline stubs and macOS `say` are used.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${1:-8765}"
[ -f .env ] && { set -a; . ./.env; set +a; }
export PATH="$PWD/.venv-ap/ffbin:$PATH"
exec .venv-ap/bin/python -m uvicorn vip.server:app --host 127.0.0.1 --port "$PORT"
