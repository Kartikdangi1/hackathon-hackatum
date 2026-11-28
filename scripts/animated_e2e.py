"""Browser end-to-end check of the animated patient (typed doctor input; Web Speech cannot run headless).

  .venv-ap/bin/python scripts/animated_e2e.py [http://localhost:8765]

Opens the real page in Chrome, starts the animated consultation, asks two questions, and reports what the student would
see/hear: first audio, first moving face, held frames, phrase gaps, and writes screenshots to out/animated/e2e/."""
import json, pathlib, sys, time
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8765"
OUT = pathlib.Path("out/animated/e2e"); OUT.mkdir(parents=True, exist_ok=True)
QUESTIONS = ["Hello, I'm Dr Shetty. What brings you in today?", "I'm sorry to hear that. Does the pain go anywhere, like your arm or jaw?"]

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream"])
    pg = b.new_page(viewport={"width": 1400, "height": 1000})
    logs = []
    pg.on("console", lambda m: logs.append(f"{m.type}: {m.text}"))
    pg.on("pageerror", lambda e: logs.append(f"PAGEERROR: {e}"))
    pg.add_init_script("""window.__ph=[];addEventListener('DOMContentLoaded',()=>{new MutationObserver(()=>window.__ph.push([Math.round(performance.now()),document.getElementById('anim-state').textContent])).observe(document.getElementById('anim-state'),{childList:true,characterData:true,subtree:true})})""")
    pg.goto(URL); pg.wait_for_selector("#patient option", state="attached")
    pg.wait_for_function("!!document.getElementById('anim').onclick", timeout=60000)   # init() binds it after the 3D avatar loads
    pg.click("#anim", timeout=10000)
    pg.wait_for_function("window.__ph.some(x=>x[1].includes('Speaking'))", timeout=90000)
    t = time.time(); pg.wait_for_timeout(1500)
    pg.screenshot(path=str(OUT / "speaking_opening.png"))
    pg.wait_for_function("document.getElementById('anim-state').textContent.match(/Listening|Ready/)", timeout=120000)
    for i, q in enumerate(QUESTIONS):
        pg.fill("#textin", q); pg.press("#textin", "Enter")
        pg.wait_for_function("document.getElementById('anim-state').textContent.includes('Thinking')", timeout=15000)
        pg.screenshot(path=str(OUT / f"thinking_{i}.png"))
        pg.wait_for_function("document.getElementById('anim-state').textContent.includes('Speaking')", timeout=90000)
        pg.wait_for_timeout(3000); pg.screenshot(path=str(OUT / f"speaking_{i}.png"))
        if i == 1:
            pg.click("#anim-interrupt"); pg.wait_for_timeout(500)
            print("after interrupt:", pg.inner_text("#anim-state"))
            pg.screenshot(path=str(OUT / "interrupted.png"))
        else:
            pg.wait_for_function("document.getElementById('anim-state').textContent.match(/Listening|Ready/)", timeout=180000)
        print(f"Q{i}: stats:", pg.inner_text("#anim-stats"))
    print("phase log:", pg.evaluate("window.__ph.map(x=>x.join(':')).join(' > ')"))
    print("latency panel:", pg.inner_text("#lat"))
    print("transcript:", pg.inner_text("#transcript")[:900].replace("\n", " | "))
    print("mood/trust:", pg.inner_text("#mood"), "|", pg.inner_text("#trust"))
    errs = [l for l in logs if l.startswith(("error", "PAGEERROR"))]
    print("console errors:", errs[:5])
    b.close()
