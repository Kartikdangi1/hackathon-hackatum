# VIP app image. python:3.12-slim is multi-arch (linux/amd64 + linux/arm64), so the same file
# builds natively on Intel Macs, Apple Silicon and Windows 11 (Docker Desktop, WSL2).
#
# Audio never touches this container: the browser on the host does the microphone and WebRTC
# straight to OpenAI. The server only serves the page, mints ephemeral keys and runs text/TTS turns.
FROM python:3.12-slim

LABEL description="VIP - Virtual Interview Patient (hackaTUM 2026, Avelios challenge)"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app

WORKDIR /app
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt

# Non-root user. Docker Desktop (Mac and Windows) maps bind-mount ownership for us, so the
# defaults work there; on Linux the scripts pass your host UID/GID so files in logs/ stay yours.
ARG USERNAME=vip
ARG UID=1000
ARG GID=1000
RUN groupadd --gid ${GID} ${USERNAME} \
    && useradd --uid ${UID} --gid ${GID} --create-home --shell /bin/bash ${USERNAME}

# Bake the code in so the image also runs without the dev bind mount (.dockerignore keeps the
# key file, git history and docs out of the build context).
COPY --chown=${UID}:${GID} . .
RUN mkdir -p /app/logs && chown ${UID}:${GID} /app/logs

USER ${USERNAME}
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/api/config', timeout=2)"

CMD ["sh", "-c", "exec uvicorn vip.server:app --host 0.0.0.0 --port ${PORT:-8000}"]
