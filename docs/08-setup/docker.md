# Run VIP in Docker (macOS and Windows)

Built 2026-11-28 from the prompt in [claude-desktop-docker-prompt.md](claude-desktop-docker-prompt.md),
copying the container pattern of the `Kartikdangi1/wiki` repo (`container.bash` / `container.ps1` +
`.docker/`). Status: **verified** on Windows 11 + Docker Desktop (engine 29.8.2, amd64): build, start,
`--test` (7 passed), page load and an offline text turn in the browser, live reload, stop/start, all
from both `container.ps1` and `container.bash` (Git Bash). arm64 (Apple Silicon) image built and ran (`aarch64`, FastAPI imports)
under emulation on the same machine; not yet run on a real Mac. Live voice with a real key: not yet tested.

## One command

| OS | Start | Then |
| --- | --- | --- |
| macOS (Intel / Apple Silicon), Linux | `./container.bash` | Chrome opens http://localhost:8000 |
| Windows 11 (Docker Desktop) | `.\container.ps1` | Chrome opens http://localhost:8000 |

First run asks once for `OPENAI_API_KEY` (hidden input; without one it offers another text provider,
see [no-openai-key.md](no-openai-key.md)) and optional `VIP_REALTIME_MODEL`,
`VIP_TEXT_MODEL`, `VIP_TTS_MODEL`, and writes them to `.docker/.env`. Empty key = offline mode
(stub replies). Change them later with `-r`.

| Flag | Does |
| --- | --- |
| *(none)* | build if `Dockerfile`/`requirements.txt` changed, start, wait until `/api/config` answers, open Chrome |
| `-t` | shell in the container |
| `-b` (`-b -c`) | force rebuild (`--no-cache`) |
| `-s` / `-d` | stop / remove the container |
| `-r` | re-enter key and models, recreate the container |
| `--test` | `pytest` in the container (`VIP_FAKE=1`, offline) |
| `--bench` | `python -m vip.bench_latency --runs 3` (needs the key) |
| `-h` | help |

`VIP_NO_BROWSER=1` skips opening the browser. If Windows blocks scripts:
`powershell -ExecutionPolicy Bypass -File .\container.ps1`.

## Files

- `.docker/Dockerfile`: `python:3.12-slim` (multi-arch), installs `requirements.txt`, non-root user
  `vip` (UID/GID 1000; on Linux the host's), code baked in, `EXPOSE 8000`, healthcheck, `CMD uvicorn
  vip.server:app --host 0.0.0.0 --port 8000`.
- `.docker/docker-compose.yaml`: service `vip`, `env_file: .env`, repo bind-mounted over `/app`,
  `uvicorn --reload --reload-dir vip`.
- `.docker/env_setup.sh`, `.docker/env_setup.ps1`: write `.docker/.env`.
- `container.bash`, `container.ps1`: the launchers.
- `.dockerignore` (keeps `.docker/.env`, `.git`, `docs/`, `logs/` out of the image),
  `.gitattributes` (LF for `.sh`/`.bash`/Dockerfile/YAML so Windows clones still run in bash).

## Design choices and gotchas

- **Audio stays in the browser.** Mic and WebRTC run in Chrome on the host, straight to OpenAI;
  the container only serves the page, mints ephemeral keys and runs text/TTS turns. `localhost` is a
  secure context, so mic permission works over plain http. That avoids mic/speaker passthrough,
  the part that breaks in Docker on macOS and Windows.
- **Port bound to `127.0.0.1:8000`**, not all interfaces: the server hands out OpenAI session keys
  billed to our key, so nobody else on the hackathon Wi-Fi should reach it.
- **Key never committed or baked in**: `.docker/.env` is in `.gitignore` and `.dockerignore`; the
  image has no `.docker/.env` (checked).
- Empty model overrides are not written, because `VIP_TEXT_MODEL=` would replace the default with "".
- `--reload` uses polling (`WATCHFILES_FORCE_POLLING=true`): file-change events do not cross the
  Docker Desktop VM on Windows bind mounts. Watching only `vip/` keeps it cheap. Edits to `web/`
  need no reload (static files); refresh the page.
- The bash launcher uses `cksum` instead of the wiki's `md5sum`, which macOS does not have.
- Windows PowerShell 5.1 fixes: docker's stderr progress must not trip `$ErrorActionPreference =
  'Stop'` (native calls run with `Continue` and are judged by exit code); the health check disables
  the WinHTTP proxy, whose auto-detection stalled the first request in a fresh process for more than 2 s;
  script files are ASCII-only because 5.1 reads BOM-less UTF-8 as ANSI.

## GitHub Pages (static client)

`.github/workflows/pages.yml` deploys `web/` to GitHub Pages on every push to `main`
(`scripts/build_pages.py` rewrites `/static/` to `/<repo>/static/`). Pages only serves the client;
the API (and the OpenAI key) stay on a backend you host. Point the page at it with the repo variable
`VIP_API_URL` (Settings, Variables), or once in the browser with `?api=https://host`. The backend
allows the Pages origin through CORS (`VIP_CORS_ORIGINS`, default `https://kartikdangi1.github.io`).
One-time: Settings, Pages, Source = GitHub Actions.
