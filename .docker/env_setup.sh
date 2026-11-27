#!/usr/bin/env bash
# Writes .docker/.env (OPENAI_API_KEY + optional model overrides). Asks only once.
# Run automatically by container.bash. Use --reconfigure to ask again.
# .docker/.env is git-ignored and docker-ignored: the key is never committed or baked into the image.
set -euo pipefail

DOCKER_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$DOCKER_DIR/.env"

RECONFIGURE=0
[[ "${1:-}" == "--reconfigure" ]] && RECONFIGURE=1

if [[ -f "$ENV_FILE" && "$RECONFIGURE" == "0" ]]; then
    echo "Using existing $ENV_FILE (run with --reconfigure / -r to change it)"
    exit 0
fi

echo "VIP setup. Leave the key empty to run in offline mode (stub replies, no OpenAI calls)."
read -rsp "OPENAI_API_KEY (input hidden): " KEY; echo
echo "Optional model overrides, Enter keeps the app default:"
read -rp "  VIP_REALTIME_MODEL [gpt-realtime]: " RT
read -rp "  VIP_TEXT_MODEL [gpt-4.1-mini]: " TXT
read -rp "  VIP_TTS_MODEL [gpt-4o-mini-tts]: " TTS

# Linux needs the host UID/GID so files written to logs/ stay yours. Docker Desktop on macOS
# maps ownership itself, so the defaults are fine there.
if [[ "$(uname -s)" == "Linux" ]]; then UID_VAL=$(id -u); GID_VAL=$(id -g); else UID_VAL=1000; GID_VAL=1000; fi

umask 077
{
    echo "OPENAI_API_KEY=${KEY}"
    # Only write overrides that were given: an empty VIP_TEXT_MODEL= would override the default with "".
    [[ -n "$RT"  ]] && echo "VIP_REALTIME_MODEL=${RT}"
    [[ -n "$TXT" ]] && echo "VIP_TEXT_MODEL=${TXT}"
    [[ -n "$TTS" ]] && echo "VIP_TTS_MODEL=${TTS}"
    echo "UID=${UID_VAL}"
    echo "GID=${GID_VAL}"
} > "$ENV_FILE"

echo "Wrote $ENV_FILE ($( [[ -n "$KEY" ]] && echo "key set" || echo "no key: offline mode" ))"
