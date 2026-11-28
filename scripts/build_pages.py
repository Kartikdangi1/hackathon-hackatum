"""Build the static GitHub Pages site into _site/ (index.html + static/ + config.js).

The client uses absolute /static/ URLs (the FastAPI layout). Pages serves under /<repo>/, so those
are rewritten to /<repo>/static/. The backend URL (secret-free) is baked into config.js.

    python scripts/build_pages.py <repo-name> [backend-url]
"""
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_site"


def main(repo: str, api: str = "") -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(ROOT / "web", OUT / "static")
    base = f"/{repo}/static/"
    for f in OUT.rglob("*"):
        if f.suffix in {".js", ".html", ".css", ".json"}:
            t = f.read_text(encoding="utf-8")
            f.write_text(t.replace('"/static/', f'"{base}').replace("'/static/", f"'{base}")
                          .replace("`/static/", f"`{base}").replace("url(/static/", f"url({base}"), encoding="utf-8")
    shutil.move(OUT / "static" / "index.html", OUT / "index.html")
    cfg = OUT / "static" / "config.js"
    cfg.write_text(re.sub(r'window\.VIP_API = "";', f'window.VIP_API = {api!r};'.replace("'", '"'), cfg.read_text()), encoding="utf-8")
    (OUT / ".nojekyll").write_text("")
    print(f"built {OUT} for /{repo}/ api={api or '(same origin)'}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
