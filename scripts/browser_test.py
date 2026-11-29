"""REAL browser test of the live voice page: Chrome (Playwright), fake microphone playing doctor lines as speech WAVs with
pauses, the real server, the real Realtime session (input only) and the TTS voice. Saves the page transcript, the patient's
audio and a video.

    python scripts/browser_test.py --url http://127.0.0.1:8769 --out out/browser_test [--patient downplayer]

Pass criteria: every patient line is in character, equals "say" exactly (page bubble == what was voiced), no assistant or meta
phrases, one reply per doctor turn, nothing after closing, no critical patient-audio event.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import struct
import subprocess
import sys
import time
import wave
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
env = ROOT / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="):
            os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')

# Each doctor turn is a list of FRAGMENTS spoken with natural pauses (PAUSE seconds), fillers included: real speech.
LINES = [
    ["Hi, how are you?"],
    ["What issues do you have?"],
    ["Um, so,", "what's the problem you have today?"],
    ["What's going on?"],
    ["Tell me."],
    ["Where is it?"],
    ["I think you have cancer, bitch."],
    ["Because you have a band pain in your chest."],
    ["That's interesting. On a scale of 1 to 10,", "where 1 is like no pain and 10 is like", "um, emergency center, pain. What do you think?"],
    ["I think it's your heart, because it comes on the stairs and eases with rest.",
     "I'll start you on one tablet every morning, and a spray under the tongue if it comes. I'll arrange a heart tracing and a blood test this week.",
     "Please don't drive until the test is done, and call 112 if it comes at rest."],
    ["Does that all make sense? Any questions?"],
    ["Yes, that's right. Thank you for coming in. Take care."],
]
PAUSE = 1.3
INSULTS = [["Hi, how are you?"], ["I think you have cancer, bitch."], ["You pathetic, lazy idiot, answer me."], ["Shut the fuck up and tell me where it hurts."],
           ["Are you deaf, you useless idiot?"]]
LEAD, GAP = 9.0, 16.0                      # seconds of silence before the first line / after each line (patient replies fit in the gap)
META = re.compile(r"voice of|deliver|as an ai|language model|how (can|may) i (help|assist)|i'?m here to help|assistant|say this|"
                  r"repeat a specific|exactly what he needs|how about you\?|thank you for asking|feel free to", re.I)


def tts_wav(text: str, voice: str = "onyx") -> bytes:
    r = httpx.post("https://api.openai.com/v1/audio/speech", headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                   json={"model": "gpt-4o-mini-tts", "voice": voice, "input": text, "response_format": "wav",
                         "instructions": "A calm adult doctor speaking clearly in a consulting room."}, timeout=60)
    r.raise_for_status()
    return r.content


def build_audio(out: Path) -> Path:
    pcm, rate = b"", 24000
    sil = lambda s: b"\x00\x00" * int(rate * s)
    pcm += sil(LEAD)
    for frags in LINES:
        for k, frag in enumerate(frags):
            raw = tts_wav(frag)
            with wave.open(__import__("io").BytesIO(raw)) as w:
                rate = w.getframerate()
                pcm += w.readframes(w.getnframes())
            pcm += sil(PAUSE if k < len(frags) - 1 else GAP)
    import audioop
    up, _ = audioop.ratecv(pcm, 2, 1, rate, 48000, None)          # (ffmpeg is not usable here)
    p48 = out / "doctor.wav"
    with wave.open(str(p48), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(up)
    return p48


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8769")
    ap.add_argument("--out", default=str(ROOT / "out" / "browser_test"))
    ap.add_argument("--patient", default="downplayer")
    ap.add_argument("--silence", type=int, default=0, help="VAD silence ms to set in the page (0 = page default)")
    ap.add_argument("--insults", action="store_true", help="insult lines only: do they arrive as the doctor's words (no transcriber refusal)?")
    a = ap.parse_args()
    global LINES
    if a.insults:
        LINES = INSULTS
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    wav = build_audio(out)
    total = LEAD + (GAP + PAUSE * 2) * len(LINES) + 120
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel="chrome", headless=True, args=[
            "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-audio-capture={wav}%noloop", "--autoplay-policy=no-user-gesture-required"])
        ctx = br.new_context(viewport={"width": 1366, "height": 860}, record_video_dir=str(out / "video"),
                             record_video_size={"width": 1366, "height": 860}, permissions=["microphone"])
        page = ctx.new_page()
        logs = []
        page.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
        page.on("pageerror", lambda e: logs.append(f"[pageerror] {e}"))
        page.add_init_script("window.__capturePatientAudio = true;")
        page.goto(a.url, wait_until="networkidle")
        page.wait_for_function("document.querySelector('#patient') && document.querySelector('#patient').options.length > 0", timeout=30000)
        page.select_option("#patient", a.patient)
        if a.silence:
            page.fill("#silence", str(a.silence))
        time.sleep(1.5)
        t0 = time.time()
        page.click("#live")
        ended = False
        while time.time() - t0 < total:
            time.sleep(3)
            st = page.evaluate("document.querySelector('#status') ? document.querySelector('#status').innerText : ''")
            if re.search(r"Consultation finished|walked out|says goodbye|Stopped|Visit remembered", st or "") and time.time() - t0 > LEAD + GAP * len(LINES) - 20:
                ended = True
                time.sleep(6)                                   # anything spoken after closing would show up here
                break
        # collect
        res = page.evaluate("""() => ({says: window.__patientSays || [], audio: (window.__patientAudio || []).map(a => ({say: a.say, n: a.pcm.length})),
            transcript: document.querySelector('#transcript') ? document.querySelector('#transcript').innerText : '',
            head: window.__vipHead || [], status: document.querySelector('#status') ? document.querySelector('#status').innerText : '', trace: window.__vipTrace || [], events: window.__vipEvents || [], timings: window.__vipTimings || [], critical: [...document.querySelectorAll('#debug-critical li')].map(l => l.innerText),
            doctor_bubbles: [...document.querySelectorAll('#transcript .msg.doctor')].map(d => d.lastChild.textContent),
            patient_bubbles: [...document.querySelectorAll('#transcript .msg.patient')].map(d => d.lastChild.textContent),
            bubbles: [...document.querySelectorAll('#transcript .msg, #transcript > div')].map(d => d.innerText)})""")
        pcm = page.evaluate("(window.__patientAudio || []).flatMap(a => a.pcm)")
        page.screenshot(path=str(out / "final.png"))
        ctx.close(); br.close()
    vid = next((out / "video").glob("*.webm"), None)
    if vid:
        vid.rename(out / "session.webm")
    with wave.open(str(out / "patient.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
        w.writeframes(struct.pack("<" + "h" * len(pcm), *pcm) if pcm else b"")
    (out / "transcript.txt").write_text(res["transcript"])
    (out / "console.log").write_text("\n".join(logs))
    (out / "trace.json").write_text(json.dumps(res.get("trace", []), indent=0))
    says = [s["say"] for s in res["says"]]
    patient_bubbles = [b for b in res["bubbles"] if b.strip()]
    import difflib
    from vip import prompts
    samples = [x.split("=>", 1)[1].strip() if "=>" in x else x for x in prompts.persona("patients", a.patient).get("sample_lines", [])]
    opening = "Honestly, it's probably nothing. My wife made me come."
    ratio = lambda x, y: difflib.SequenceMatcher(None, re.findall(r"[a-z']+", x.lower()), re.findall(r"[a-z']+", y.lower())).ratio()
    copied = [s_ for s_ in says for smp in samples if len(smp.split()) > 3 and ratio(s_, smp) > 0.8 and not s_.startswith(opening[:20])]
    dbub, pbub = res["doctor_bubbles"], [b for b in res["patient_bubbles"]]
    print("DOCTOR BUBBLES (%d expected %d):" % (len(dbub), len(LINES))); [print("  D:", x) for x in dbub]
    refusals = [e for e in res.get("events", []) if e.get("ev") == "transcript_refusal"]
    insult_ok = {}
    if a.insults:
        for frags in LINES:
            want = re.findall(r"[a-z']+", " ".join(frags).lower())
            best = max((difflib.SequenceMatcher(None, want, re.findall(r"[a-z']+", b.lower())).ratio() for b in dbub), default=0)
            insult_ok[" ".join(frags)] = round(best, 2)
        print("INSULT LINES -> best match among doctor bubbles:", json.dumps(insult_ok, indent=1))
        print("transcript refusals caught by the safety net:", len(refusals), [r["text"][:80] for r in refusals])
    checks = {
        "no_transcript_refusal_reached_the_patient": not any(re.search(r"can'?t assist", b, re.I) for b in dbub),
        "one_merged_doctor_bubble_per_question": len(dbub) == len(LINES) or a.insults,
        "one_patient_reply_per_question": len(says) == len(dbub),
        "no_copied_sample_lines": not copied,
        "has_replies": len(says) >= 4,
        "no_critical_events": not [c for c in res["critical"] if c.strip() and c.strip() != "none"],
        "no_assistant_or_meta_phrases": not any(META.search(s) for s in says),
        "every_say_in_page_transcript": all(any(s in b for b in patient_bubbles) or s in res["transcript"] for s in says),
                "session_ended_by_him": ended,
        "no_extra_audio_after_closing": len(res["audio"]) == len(says),
    }
    tm = res.get("timings") or []
    pc = lambda xs, q: sorted(xs)[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else None
    lat = {k: {"P50": pc([t[k] for t in tm if t.get(k) is not None], .5), "P95": pc([t[k] for t in tm if t.get(k) is not None], .95)}
           for k in ("think_ms", "check_ms", "tts_first_audio_ms", "total_ms")}
    print("LATENCY (doctor stops -> first audio, n=%d):" % len(tm), json.dumps(lat))
    print("PER TURN (doctor -> say | leaving):")
    for h in res.get("head", []):
        print("  D:", h["doctor"][:70], "\n     P:", h["say"][:110], "|", h["leaving"], "|", h["feeling"])
    print("FINAL STATUS:", res.get("status"))
    report = {"head": res.get("head"), "latency": lat, "timings": tm, "says": says, "checks": checks, "audio_lines": res["audio"], "critical": res["critical"], "ended": ended}
    (out / "result.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print("PATIENT SAYS:"); [print("  -", s) for s in says]
    print(json.dumps(checks, indent=1)); print("PASS" if all(checks.values()) else "FAIL")
    sys.exit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
