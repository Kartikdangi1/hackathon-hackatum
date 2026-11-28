#!/usr/bin/env bash
# container.bash - one command to run VIP in Docker (macOS Intel/Apple Silicon, Linux).
# Windows: use .\container.ps1 (same flags).
#
# Lifecycle:
#   (no args)         Build if needed, start the app, open http://localhost:8000
#   -t, --terminal    Start + open a bash shell in the container
#   -b, --build       Force rebuild of the image
#   -b -c, --build --clean  Full clean rebuild (--no-cache)
#   -d, --delete      Stop and remove the container
#   -s, --stop        Stop the container without removing it
#   -r, --reconfigure Re-enter OPENAI_API_KEY / model overrides (.docker/.env)
#
# App:
#   --test            Run pytest inside the container (offline, VIP_FAKE=1)
#   --bench           Latency benchmark: python -m vip.bench_latency --runs 3 (needs the key)
#
# The microphone and WebRTC run in your browser on the host, not in the container. Use Chrome:
# localhost is a secure context, so mic permission works over plain http.
# Set VIP_NO_BROWSER=1 to skip opening the browser on start.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DOCKER_DIR="$REPO_ROOT/.docker"
COMPOSE_FILE="$DOCKER_DIR/docker-compose.yaml"
ENV_FILE="$DOCKER_DIR/.env"
CHECKSUM_FILE="$REPO_ROOT/.docker_checksum"
SERVICE="vip"
URL="http://localhost:8000"

GREEN='\033[0;32m'; RED='\033[0;31m'; CYAN='\033[0;36m'; YELLOW='\033[0;33m'; NC='\033[0m'
_info()  { echo -e "${CYAN}-> $*${NC}"; }
_ok()    { echo -e "${GREEN}OK $*${NC}"; }
_warn()  { echo -e "${YELLOW}!! $*${NC}"; }
_err()   { echo -e "${RED}XX $*${NC}" >&2; exit 1; }

[[ -f /.dockerenv || -f /run/.containerenv ]] && _err "Run container.bash on the host, not inside the container"

_check_docker() {
    command -v docker &>/dev/null || _err "docker not found - install Docker Desktop"
    docker compose version &>/dev/null || _err "docker compose v2 not found - update Docker Desktop"
    docker info &>/dev/null || _err "Docker is not running - start Docker Desktop and retry"
}

_compose() {
    docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"
}

_ensure_env() {
    [[ -f "$ENV_FILE" ]] || bash "$DOCKER_DIR/env_setup.sh"
}

_checksum() {
    # cksum is POSIX (macOS has no md5sum).
    cat "$DOCKER_DIR/Dockerfile" "$REPO_ROOT/requirements.txt" 2>/dev/null | cksum | cut -d' ' -f1
}

_is_running_current() {
    [[ "${FORCE_BUILD:-0}" != "1" ]] || return 1
    [[ -f "$CHECKSUM_FILE" ]] || return 1
    [[ "$(_checksum)" == "$(cat "$CHECKSUM_FILE" 2>/dev/null)" ]] || return 1
    [[ "$(docker inspect -f '{{.State.Running}}' "$SERVICE" 2>/dev/null || true)" == "true" ]]
}

_build_if_needed() {
    local current cached=""
    current=$(_checksum)
    [[ -f "$CHECKSUM_FILE" ]] && cached=$(cat "$CHECKSUM_FILE")
    if [[ "$current" != "$cached" ]] || [[ "${FORCE_BUILD:-0}" == "1" ]]; then
        _info "Building image (Dockerfile or requirements.txt changed)..."
        if [[ "${CLEAN_BUILD:-0}" == "1" ]]; then
            _compose build --no-cache
        else
            _compose build
        fi
        echo "$current" > "$CHECKSUM_FILE"
        _ok "Image built"
    fi
}

_ensure_running() {
    _is_running_current && return 0
    _compose up -d "$SERVICE"
}

_wait_healthy() {
    local i
    for i in $(seq 1 120); do
        if curl -fsS "$URL/api/config" -o /dev/null 2>/dev/null; then return 0; fi
        sleep 0.25
    done
    _compose logs --tail 40 "$SERVICE"
    _err "App did not answer on $URL within 30 s (logs above)"
}

_open_browser() {
    [[ "${VIP_NO_BROWSER:-0}" == "1" ]] && return 0
    case "$(uname -s)" in
        Darwin) open -a "Google Chrome" "$URL" 2>/dev/null || open "$URL" ;;
        Linux)  command -v xdg-open &>/dev/null && xdg-open "$URL" >/dev/null 2>&1 || true ;;
        MINGW*|MSYS*|CYGWIN*) start "" "$URL" 2>/dev/null || true ;;
    esac
}

# -- Parse args ----------------------------------------------------------------
MODE="start"
FORCE_BUILD=0
CLEAN_BUILD=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        -t|--terminal)    MODE="terminal"; shift ;;
        -b|--build)       [[ "$MODE" == "start" ]] && MODE="build"; FORCE_BUILD=1; shift ;;
        -c|--clean)       CLEAN_BUILD=1; shift ;;
        -d|--delete)      MODE="delete"; shift ;;
        -s|--stop)        MODE="stop"; shift ;;
        -r|--reconfigure) MODE="reconfigure"; shift ;;
        --test)           MODE="test"; shift ;;
        --bench)          MODE="bench"; shift ;;
        -h|--help)
            sed -n '/^# Lifecycle/,/^set -eu/p' "${BASH_SOURCE[0]}" | grep '^#' | sed -E 's/^# ?//'
            exit 0 ;;
        -*) _err "Unknown option: $1 (see --help)" ;;
        *)  _err "Unexpected argument: $1 (see --help)" ;;
    esac
done

_ensure_env
export FORCE_BUILD CLEAN_BUILD
# Fast path: if the container is already running and up-to-date, skip slow `docker info` / `compose version`.
case "$MODE" in
    start|terminal|test|bench) _is_running_current || _check_docker ;;
    *) _check_docker ;;
esac

# -- Execute -------------------------------------------------------------------
case "$MODE" in
    stop)
        _info "Stopping VIP container..."
        _compose stop "$SERVICE"
        ;;
    delete)
        _info "Removing VIP container..."
        _compose down
        rm -f "$CHECKSUM_FILE"
        ;;
    reconfigure)
        bash "$DOCKER_DIR/env_setup.sh" --reconfigure
        # Recreate so the new key/models take effect if it was running.
        if [[ -n "$(_compose ps -q "$SERVICE" 2>/dev/null)" ]]; then _compose up -d --force-recreate "$SERVICE"; fi
        ;;
    build)
        _build_if_needed
        ;;
    terminal)
        _is_running_current || { _build_if_needed; _ensure_running; }
        _info "Opening a shell in the VIP container..."
        docker exec -it "$SERVICE" bash
        ;;
    test)
        _is_running_current || { _build_if_needed; _ensure_running; }
        _info "Running tests in the container..."
        docker exec -e VIP_FAKE=1 "$SERVICE" python -m pytest -q
        ;;
    bench)
        _is_running_current || { _build_if_needed; _ensure_running; }
        grep -qE '^OPENAI_API_KEY=.+' "$ENV_FILE" || _err "No OPENAI_API_KEY in $ENV_FILE - run ./container.bash -r"
        _info "Running latency benchmark (3 runs)..."
        docker exec "$SERVICE" python -m vip.bench_latency --runs 3
        ;;
    start)
        _is_running_current || { _build_if_needed; _ensure_running; }
        _wait_healthy
        if grep -qE '^OPENAI_API_KEY=.+' "$ENV_FILE"; then :
        elif PROVIDER=$(grep -E '^VIP_TEXT_PROVIDER=.+' "$ENV_FILE" | cut -d= -f2-); [[ -n "$PROVIDER" ]]; then
            _info "No OpenAI key: replies via $PROVIDER, voice via the browser's built-in speech"
        else
            _warn "No model key: offline mode (stub replies). Add one with ./container.bash -r"
        fi
        _ok "VIP is running at $URL (open it in Chrome; code edits in vip/ reload automatically)"
        echo "   Logs: docker logs -f vip    Stop: ./container.bash -s    Shell: ./container.bash -t"
        _open_browser
        ;;
esac
