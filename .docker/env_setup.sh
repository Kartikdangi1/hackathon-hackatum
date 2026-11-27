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

echo "VIP setup. Every answer is optional; Enter skips."
read -rsp "OPENAI_API_KEY (input hidden; empty = no OpenAI): " KEY; echo
PROVIDER=""; TEXT_KEY=""; BASE_URL=""
if [[ -z "$KEY" ]]; then
    echo "No OpenAI key: patient replies can come from another provider, and voice then runs in"
    echo "the browser (Chrome speech recognition + speech synthesis)."
    echo "  ollama     = open-source models on this machine, no key (install https://ollama.com first)"
    echo "  groq | gemini | openrouter = free API key from that provider"
    echo "  custom     = any other OpenAI-compatible API (base URL + key + model from its docs)"
    read -rp "Text provider [ollama/groq/gemini/openrouter/custom, empty = offline stubs]: " PROVIDER
    PROVIDER=$(echo "$PROVIDER" | tr '[:upper:]' '[:lower:]')
    case "$PROVIDER" in
        ""|ollama) ;;
        groq|gemini|openrouter) read -rsp "API key for $PROVIDER (input hidden): " TEXT_KEY; echo ;;
        custom) read -rp "Base URL (ends in /v1, e.g. https://api.example.com/v1): " BASE_URL
                read -rsp "API key (input hidden): " TEXT_KEY; echo ;;
        *) echo "Unknown provider '$PROVIDER', using offline stubs"; PROVIDER="" ;;
    esac
fi
echo "Optional model overrides, Enter keeps the default:"
if [[ "$PROVIDER" == "custom" ]]; then
    while [[ -z "${TXT:-}" ]]; do read -rp "  VIP_TEXT_MODEL (required for custom, model id from the provider): " TXT; done
else
    read -rp "  VIP_TEXT_MODEL [provider default]: " TXT
fi
if [[ -n "$KEY" ]]; then
    # Live voice is the main cost: default to the cheaper realtime model while developing.
    read -rp "  VIP_REALTIME_MODEL [gpt-realtime-mini; type gpt-realtime for best quality]: " RT
    RT="${RT:-gpt-realtime-mini}"
    read -rp "  VIP_TTS_MODEL [gpt-4o-mini-tts]: " TTS
else
    RT=""; TTS=""
fi

# Linux needs the host UID/GID so files written to logs/ stay yours. Docker Desktop on macOS
# maps ownership itself, so the defaults are fine there.
if [[ "$(uname -s)" == "Linux" ]]; then UID_VAL=$(id -u); GID_VAL=$(id -g); else UID_VAL=1000; GID_VAL=1000; fi

umask 077
{
    echo "OPENAI_API_KEY=${KEY}"
    [[ -n "$PROVIDER" ]] && echo "VIP_TEXT_PROVIDER=${PROVIDER}"
    [[ -n "$TEXT_KEY" ]] && echo "VIP_TEXT_API_KEY=${TEXT_KEY}"
    [[ -n "$BASE_URL" ]] && echo "VIP_TEXT_BASE_URL=${BASE_URL}"
    # Only write overrides that were given: an empty VIP_TEXT_MODEL= would override the default with "".
    [[ -n "$RT"  ]] && echo "VIP_REALTIME_MODEL=${RT}"
    [[ -n "$TXT" ]] && echo "VIP_TEXT_MODEL=${TXT}"
    [[ -n "$TTS" ]] && echo "VIP_TTS_MODEL=${TTS}"
    echo "UID=${UID_VAL}"
    echo "GID=${GID_VAL}"
} > "$ENV_FILE"

if   [[ -n "$KEY" ]];      then STATE="OpenAI key set"
elif [[ -n "$PROVIDER" ]]; then STATE="text via $PROVIDER, voice in the browser"
else                            STATE="no key: offline stubs"; fi
echo "Wrote $ENV_FILE ($STATE)"
