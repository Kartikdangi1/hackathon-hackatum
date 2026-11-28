"""Build the Anamnesis public site and role handoffs for GitHub Pages.

The client uses absolute /static/ URLs (the FastAPI layout). Pages serves under /<repo>/, so those
are rewritten to /<repo>/static/. Role workspaces open on the configured FastAPI
origin so browser ownership and educator cookies work there.

    python scripts/build_pages.py <repo-name> [backend-url]
"""
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "_site"


def role_handoff(role: str, base: str) -> str:
    title = "Student" if role == "student" else "Educator"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{title} workspace · Anamnesis</title><link rel="stylesheet" href="{base}product.css"></head>
<body><main class="student-main" id="handoff"><div class="page-heading">
<h1>Open the {title.lower()} workspace</h1><p>Use the URL of your running Anamnesis server.</p></div>
<form><label for="backend">Server URL</label>
<input id="backend" type="url" required placeholder="http://localhost:8000">
<button class="button primary" type="submit">Open workspace</button><p role="status"></p></form>
</main><script src="{base}config.js"></script>
<script>
  const form = document.querySelector("form");
  const input = document.getElementById("backend");
  const status = form.querySelector("[role=status]");
  function openWorkspace(value) {{
    try {{
      const url = new URL(value);
      if (!["http:", "https:"].includes(url.protocol) || url.origin === location.origin || url.username || url.password) throw new Error();
      try {{ localStorage.setItem("vip_api", url.origin); }} catch {{}}
      location.replace(new URL("/{role}", url.origin));
    }} catch {{ status.textContent = "Enter a valid Anamnesis server URL."; }}
  }}
  input.value = window.VIP_API;
  if (input.value) openWorkspace(input.value);
  form.addEventListener("submit", event => {{ event.preventDefault(); openWorkspace(input.value); }});
</script></body></html>"""


def main(repo: str, api: str = "") -> None:
    if api:
        url = urlsplit(api)
        if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
            raise ValueError("VIP_API_URL must be an HTTP(S) Anamnesis server origin.")
        api = f"{url.scheme}://{url.netloc}"
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(ROOT / "web", OUT / "static")
    avatar_assets = OUT / "static" / "avatars3d"
    for model in ("avatarsdk", "avaturn", "brunette"):
        (avatar_assets / f"{model}.glb").unlink(missing_ok=True)
    shutil.rmtree(avatar_assets / "photos", ignore_errors=True)
    base = f"/{repo}/static/"
    for f in OUT.rglob("*"):
        if f.suffix in {".js", ".html", ".css", ".json"}:
            t = f.read_text(encoding="utf-8")
            f.write_text(t.replace('"/static/', f'"{base}').replace("'/static/", f"'{base}")
                          .replace("`/static/", f"`{base}").replace("url(/static/", f"url({base}"), encoding="utf-8")
    landing = OUT / "static" / "landing.html"
    html = landing.read_text(encoding="utf-8")
    for role in ("student", "teacher"):
        html = html.replace(f'href="/{role}"', f'href="/{repo}/{role}/"')
        role_dir = OUT / role
        role_dir.mkdir()
        (role_dir / "index.html").write_text(role_handoff(role, base), encoding="utf-8")
    (OUT / "index.html").write_text(html.replace('href="/"', f'href="/{repo}/"'), encoding="utf-8")
    cfg = OUT / "static" / "config.js"
    cfg.write_text(re.sub(r'window\.VIP_API = "";', lambda _: f'window.VIP_API = {json.dumps(api)};', cfg.read_text()), encoding="utf-8")
    (OUT / ".nojekyll").write_text("")
    print(f"built {OUT} for /{repo}/ api={api or '(same origin)'}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
