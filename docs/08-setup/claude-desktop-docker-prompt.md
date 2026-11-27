# Prompt for Claude Desktop: run VIP in Docker on Mac or Windows

Paste this into Claude Desktop (Claude Code) on your laptop. It reuses the container pattern from
the wiki repo (`container.bash` / `container.ps1` + `.docker/{Dockerfile, docker-compose.yaml,
env_setup.sh, env_setup.ps1}`).

```text
Clone two repos next to each other:
- https://github.com/Kartikdangi1/hackathon-hackatum (branch claude/jolly-galileo-gney38)
- https://github.com/Kartikdangi1/wiki (main), as a reference only

Goal: one command starts the VIP app in Docker on macOS (Apple Silicon and Intel) and Windows 11
(Docker Desktop). Copy the wiki's container pattern into hackathon-hackatum: read wiki/container.bash,
wiki/container.ps1 and wiki/.docker/*, then create the same files in hackathon-hackatum, adapted:

1. .docker/Dockerfile: python:3.12-slim, multi-arch, install requirements.txt, non-root user,
   EXPOSE 8000, CMD uvicorn vip.server:app --host 0.0.0.0 --port 8000.
2. .docker/docker-compose.yaml: service "vip", port 8000:8000, env_file .docker/.env,
   bind-mount the repo for live code edits, uvicorn --reload in dev.
3. .docker/env_setup.sh and .docker/env_setup.ps1: prompt once for OPENAI_API_KEY (and optional
   VIP_REALTIME_MODEL, VIP_TEXT_MODEL, VIP_TTS_MODEL) and write .docker/.env. Add .docker/.env to
   .gitignore. Never commit the key.
4. container.bash and container.ps1 with the same flags as the wiki: no args = start, -t shell,
   -b rebuild, -d delete, -s stop, plus --test (pytest inside the container) and
   --bench (python -m vip.bench_latency --runs 3).
5. Update README.md with "Run with Docker" for Mac (./container.bash) and Windows
   (.\container.ps1), and record the setup in docs/08-setup/ per CLAUDE.md.

The microphone and WebRTC run in the browser on the host, so open http://localhost:8000 in Chrome
(localhost counts as a secure context, so mic permission works); nothing audio-related goes in the
container. Test it end to end on this machine: build, start, run the tests, load the page, then
start live voice with my key. Commit on branch claude/jolly-galileo-gney38 and push.
```

Why browser-side audio: the container never needs mic or speaker access, which is the part that
breaks on macOS/Windows Docker. Only the Python server runs in the container.
