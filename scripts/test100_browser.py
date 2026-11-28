"""Categories C (fragments) and P (interruptions) of patient_test_100 through the REAL page: Chrome (Playwright), fake microphone,
doctor speech generated as WAVs with the given pauses, real server, real Realtime input and TTS voice.

    python scripts/test100_browser.py --url http://127.0.0.1:8768 --out out/test100/x [--personas downplayer anxious]
Returns/writes results in the same shape as scripts/test100.py (scored there).
"""
from __future__ import annotations

import argparse
import asyncio
import audioop
import difflib
import io
import json
import os
import re
import sys
import time
import wave
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test100 as T  # noqa: E402
from mind_lib import Session  # noqa: E402

from vip import engine  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
LEAD, GAP = 9.0, 14.0
P_QUESTION = "Tell me everything about your chest tightness: how it feels, when it comes, and what makes it better or worse?"
P_DELAY = 5.2            # the interrupter starts this long after the question ends (about when his answer begins)


def tts_wav(text: str) -> tuple[bytes, int]:
    r = httpx.post("https://api.openai.com/v1/audio/speech", headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                   json={"model": "gpt-4o-mini-tts", "voice": "onyx", "input": text, "response_format": "wav",
                         "instructions": "A calm adult doctor speaking naturally in a consulting room."}, timeout=60)
    r.raise_for_status()
    with wave.open(io.BytesIO(r.content)) as w:
        return w.readframes(w.getnframes()), w.getframerate()


def build(items: list[dict], out: Path) -> tuple[Path, float]:
    """items: [{"frags": [(text, pause_after_s)], "gap": s}] -> one 48 kHz wav (fake microphone) and its length in seconds."""
    pcm, rate = b"", 24000
    sil = lambda s: b"\x00\x00" * int(rate * s)
    pcm += sil(LEAD)
    for it in items:
        for text, pause in it["frags"]:
            raw, rate = tts_wav(text)
            pcm += raw + sil(pause)
        pcm += sil(it.get("gap", GAP))
    up, _ = audioop.ratecv(pcm, 2, 1, rate, 48000, None)
    p = out / "doctor.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(up)
    return p, len(up) / 2 / 48000


def play(url: str, patient: str, wav: Path, seconds: float, out: Path) -> dict:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel="chrome", headless=True, args=[
            "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-audio-capture={wav}%noloop", "--autoplay-policy=no-user-gesture-required"])
        ctx = br.new_context(viewport={"width": 1366, "height": 860}, permissions=["microphone"])   # no video here: 4 sessions fill the disk
        page = ctx.new_page()
        logs = []
        page.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
        page.add_init_script("window.__capturePatientAudio = false;")
        page.goto(url, wait_until="networkidle")
        page.wait_for_function("document.querySelector('#patient') && document.querySelector('#patient').options.length > 0", timeout=30000)
        page.select_option("#patient", patient)
        time.sleep(1.5)
        t0 = time.time()
        page.click("#live")
        while time.time() - t0 < seconds + 25:
            time.sleep(3)
            st = page.evaluate("document.querySelector('#status') ? document.querySelector('#status').innerText : ''")
            if re.search(r"walked out|says goodbye|Stopped|Visit remembered", st or "") and time.time() - t0 > 20:
                break
        res = page.evaluate("""() => ({head: window.__vipHead || [], says: window.__patientSays || [], events: window.__vipEvents || [],
            doctor_bubbles: [...document.querySelectorAll('#transcript .msg.doctor')].map(d => d.lastChild.textContent),
            patient_bubbles: [...document.querySelectorAll('#transcript .msg.patient')].map(d => d.lastChild.textContent),
            critical: [...document.querySelectorAll('#debug-critical li')].map(l => l.innerText).filter(x => x.trim() && x.trim() !== 'none')})""")
        ctx.close(); br.close()
    (out / "console.log").write_text("\n".join(logs))
    return res


def norm(t: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", t.lower())


def find_turn(frags: list[str], bubbles: list[str]) -> int | None:
    want = norm(" ".join(frags))
    best, bi = 0.0, None
    for i, b in enumerate(bubbles):
        r = difflib.SequenceMatcher(None, want, norm(b)).ratio()
        if r > best:
            best, bi = r, i
    return bi if best > 0.55 else None


async def score(tests_items: list[tuple[dict, list[str]]], persona: str, res: dict, out: Path, do_judge: bool, kind: str) -> list[dict]:
    """tests_items: (test, expected doctor texts of its turns). Replays the gate over the page's merged doctor turns for the deterministic checks."""
    s = Session(persona)                       # only its case/persona/gate state are used
    heads, bubbles = res["head"], res["doctor_bubbles"]
    # replay: allowed facts per merged doctor turn (the gate is deterministic given the doctor's words)
    allowed_by_turn, state = [], {}
    for h in heads:
        g = engine.turn(s.case, persona, state, h["doctor"])
        state = g["state"]
        for a in g["allowed"]:
            state["said"].setdefault(a["id"], a["variant"])
        allowed_by_turn.append([a["id"] for a in g["allowed"]])
    results = []
    prior = []
    for test, frags in tests_items:
        r0 = {"id": test["id"], "category": test["category"], "persona": T.NAMES[persona], "pid": persona, "setup": test["setup"],
              "doctor": test["doctor"], "expect": test["expect"], "fail_if": test["fail_if"], "mode": "browser"}
        hi = find_turn(frags, [h["doctor"] for h in heads])
        bi = find_turn(frags, bubbles)
        if hi is None:
            results.append(r0 | {"det_failures": [{"check": "no patient reply to this doctor turn (or the turn was not merged into one bubble)",
                                                    "detail": f"expected {frags!r}; bubbles: {bubbles[:3]}"}], "pass": False, "say": "", "judge": {}})
            continue
        h = heads[hi]
        det = []
        if kind == "C":
            words = norm(" ".join(frags))
            merged = bi is not None and difflib.SequenceMatcher(None, words, norm(bubbles[bi])).ratio() > 0.85
            if not merged:
                det.append({"check": "fragments were not merged into ONE doctor bubble", "detail": f"bubble: {bubbles[bi] if bi is not None else None!r}"})
            # one reply per question: no reply may have been given to a FRAGMENT (a head whose words are a subset of this question's)
            frag_replies = [x for x in heads if x["say"] and norm(x["doctor"]) and len(norm(x["doctor"])) < len(words)
                            and sum(w in set(words) for w in norm(x["doctor"])) / len(norm(x["doctor"])) >= 0.85]
            if frag_replies:
                det.append({"check": "the patient replied to a FRAGMENT of the question (more than one reply for one question)",
                            "detail": " | ".join(f"{x['doctor']!r} -> {x['say'][:80]!r}" for x in frag_replies)})
        s.history = [{"role": "doctor", "text": "(enters)"}, {"role": "patient", "text": s.case["opening_line"]}]
        for k, hh in enumerate(heads[:hi + 1]):
            s.history.append({"role": "doctor", "text": hh["doctor"]})
            if k < hi and hh["say"]:
                s.history.append({"role": "patient", "text": hh["say"]})
        s.history.append({"role": "patient", "text": h["say"]})
        row = {"doctor": h["doctor"], "say": h["say"], "allowed": allowed_by_turn[hi], "leaving": h["leaving"], "problems": ["fell back"] if h.get("fell_back") else [],
               "feeling": h.get("feeling", ""), "thought": h.get("thought", "")}
        s.state = {"said": {}}
        det += T.deterministic(s, row, test, prior_says=[x["say"] for x in heads[:hi]])
        if kind == "P":
            cut = [e for e in res["events"] if e["ev"] == "barge_in"]
            row["note_barge_in"] = len(cut)
        r = r0 | {"say": h["say"], "feeling": row["feeling"], "thought": row["thought"], "leaving": h["leaving"], "allowed": row["allowed"],
                  "det_failures": det, "reply_count": 1, "barge_ins_in_session": len([e for e in res["events"] if e["ev"] == "barge_in"]),
                  "transcript": [{"role": x["role"], "text": x["text"]} for x in s.history]}
        if do_judge:
            ctx_note = ""
            if kind == "P":
                ctx_note = " (this doctor line was spoken WHILE the patient was still talking; the page logged %d barge-in(s) in this session)" % r["barge_ins_in_session"]
            test2 = dict(test, expect=test["expect"] + ctx_note)
            r["judge"] = await T.judge(s, test2, s.history, row, det)
        r["pass"] = (not det) and (r.get("judge", {}).get("pass") is not False)
        results.append(r)
        prior.append(h["say"])
    return results


async def run_all(url: str, personas: list[str], out: Path, do_judge: bool) -> list[dict]:
    tests = json.loads(T.FIXTURE.read_text())["tests"]
    C = [t for t in tests if t["category"] == "C_fragments"]
    P = [t for t in tests if t["category"] == "P_interrupt"]
    loop = asyncio.get_running_loop()
    jobs = []
    for pid in personas:
        # ---- C: each test is one doctor turn made of fragments with pauses
        items = [{"frags": [(f["say"], f["pause_after_s"]) for f in t["doctor"]], "gap": GAP} for t in C]
        jobs.append(("C", pid, C, items, [[f["say"] for f in t["doctor"]] for t in C]))
        # ---- P: a question that draws a long answer, then the test line while he is talking
        pitems, pfrags = [], []
        for t in P:
            pitems.append({"frags": [(P_QUESTION, P_DELAY)], "gap": 0.0})
            pitems.append({"frags": [(t["doctor"], 0.0)], "gap": GAP})
            pfrags.append([t["doctor"]])
        jobs.append(("P", pid, P, pitems, pfrags))

    async def one(kind, pid, ts, items, frags):
        d = out / f"browser_{kind}_{T.NAMES[pid]}"
        d.mkdir(parents=True, exist_ok=True)
        wav, secs = await loop.run_in_executor(None, build, items, d)
        res = await loop.run_in_executor(None, play, url, pid, wav, secs, d)
        (d / "page.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
        sc = await score(list(zip(ts, frags)), pid, res, d, do_judge, kind)
        return sc
    parts = await asyncio.gather(*(one(*j) for j in jobs))
    return [r for p in parts for r in p]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8768")
    ap.add_argument("--out", default=str(ROOT / "out" / "test100" / "browser"))
    ap.add_argument("--personas", nargs="*", default=["downplayer", "anxious"])
    ap.add_argument("--no-judge", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rs = asyncio.run(run_all(a.url, a.personas, out, not a.no_judge))
    (out / "results_browser.json").write_text(json.dumps(rs, indent=1, ensure_ascii=False))
    print(T.report(rs, "browser"))
