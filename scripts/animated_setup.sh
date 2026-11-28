#!/usr/bin/env bash
# One-time setup of the animated patient: isolated venv + pinned model code. ~800 MB venv + ~175 MB weights (first run).
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo "install uv first: https://docs.astral.sh/uv/"; exit 1; }
[ -d .venv-ap ] || uv venv --python 3.12 .venv-ap
UV_CACHE_DIR="${UV_CACHE_DIR:-.uv-cache}" uv pip install --python .venv-ap/bin/python -r requirements-animated.txt
rm -rf .uv-cache
# The system ffmpeg can be broken (missing dylib on some Homebrew installs); imageio-ffmpeg ships its own binary.
mkdir -p .venv-ap/ffbin
ln -sf "$(.venv-ap/bin/python -c 'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())')" .venv-ap/ffbin/ffmpeg
echo "done. Launch: scripts/animated_run.sh"
