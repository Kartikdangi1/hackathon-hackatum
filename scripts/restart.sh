#!/usr/bin/env bash
# Restart the live server ONLY if the smoke gate passes. Restarting loses in-memory sessions: close open consultation pages first
# (a page opened before the restart gets 404 from the memory tool until you press Restart consultation).
cd "$(dirname "$0")/.." || exit 1
[ -f .env ] && set -a && . ./.env && set +a
[ -n "$OPENAI_API_KEY" ] || { echo "OPENAI_API_KEY not set (export it or put it in .env)"; exit 1; }
.venv/bin/python scripts/smoke_gate.py 2>&1 | grep -v -i "warn\|starlette" | tee /tmp/vip_gate.out
grep -q "GATE PASSED" /tmp/vip_gate.out || { echo "GATE FAILED: server NOT restarted"; exit 1; }
pid=$(lsof -ti tcp:8000 -sTCP:LISTEN); [ -n "$pid" ] && kill $pid && sleep 1
nohup .venv/bin/uvicorn vip.server:app --port 8000 > "${TMPDIR:-/tmp}/vip_server.log" 2>&1 &
sleep 3
curl -s -o /dev/null -w "server up: %{http_code}\n" localhost:8000/
