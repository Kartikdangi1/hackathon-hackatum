#!/usr/bin/env bash
# Restart the live server ONLY if the smoke gate passes (scripts/smoke_gate.py). Restarting loses nothing server-side (the engine
# state lives in the browser), but an open consultation page keeps its old state: press Restart consultation after a restart.
# Usage: scripts/restart.sh            (SKIP_GATE=1 scripts/restart.sh restarts without the gate)
cd "$(dirname "$0")/.." || exit 1
[ -f .env ] && set -a && . ./.env && set +a
[ -n "$OPENAI_API_KEY" ] || { echo "OPENAI_API_KEY not set (export it or put it in .env)"; exit 1; }
GATE_OUT="${TMPDIR:-/tmp}/vip_gate.out"
if [ -z "$SKIP_GATE" ]; then
  .venv/bin/python scripts/smoke_gate.py 2>&1 | grep -v -i "warn\|starlette\|TestClient" | tee "$GATE_OUT"
  grep -q "GATE PASSED" "$GATE_OUT" || { echo "GATE FAILED: server NOT restarted"; exit 1; }
fi
pid=$(lsof -ti tcp:8000 -sTCP:LISTEN); [ -n "$pid" ] && kill $pid && sleep 1
nohup .venv/bin/uvicorn vip.server:app --port 8000 > "${TMPDIR:-/tmp}/vip_server.log" 2>&1 &
sleep 3
curl -s -o /dev/null -w "server up: %{http_code}\n" localhost:8000/
