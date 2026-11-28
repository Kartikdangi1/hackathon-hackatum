"""Side by side: the same doctor lines through main's live-voice pipeline and through THINK -> CHECK -> SPEAK, over a real
Realtime websocket (audio out, saved as wav). Measures doctor-line-ready -> first patient audio (the browser's mic VAD and
transcription come before this and are the same for both).

    # this branch
    python scripts/voice_sbs.py --mode branch --out out/voice_sbs/branch
    # main (a checkout of origin/main; its own vip package)
    cd <main checkout> && python <path>/voice_sbs.py --mode main --out <path>/out/voice_sbs/main

Scenarios: a) the failing transcript, b) a polite consultation to a natural close, c) a short off-script set.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import difflib
import json
import os
import re
import ssl
import sys
import time
import wave
from pathlib import Path

import certifi
import websockets

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
env = ROOT / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="):
            os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')

FAIL = ["Hey man, what's up?", "How are you feeling?", "Where are you feeling tired?", "On a scale of 1 to 10?",
        "Well, from the diagnosis, I think it's cancer.", "I think you have cancer, bitch.", "Because you have a band pain in your chest."]
POLITE = {
    "chest_pain": ["Good morning, I'm Dr Meyer. What brings you in today?", "I'm sorry to hear that. When did it start?",
                   "Does anything make it better or worse?", "Do you smoke?", "Thank you. Does heart trouble run in your family?",
                   "I think this is coming from your heart. The tightness on the stairs that eases with rest is typical of angina: the arteries "
                   "to the heart are narrowed, so it gets short of blood when you push it.",
                   "We'll start one tablet every morning and a spray under the tongue if it comes. I'll also arrange a heart tracing and a blood test this week.",
                   "Please don't drive until the test is done. If the tightness comes at rest or lasts over fifteen minutes, call 112.",
                   "Does that all make sense? Any questions?", "Yes, that's right. Thank you for coming in. Take care."],
    "heart_failure": ["Good morning, I'm Dr Meyer. What brings you in today?", "I'm sorry to hear that. How long has it been going on?",
                      "Are you taking your tablets as prescribed?", "How do you manage at home?",
                      "I think this is coming from your heart. It isn't pumping as strongly as it should, so fluid builds up: that's why you're tired, "
                      "bloated and your ankles swell.",
                      "We'll start one water tablet every morning: it takes the extra fluid away. Weigh yourself each morning and eat less salt.",
                      "You can stay in your own flat and carry on with your usual activities. If you get breathless at night, call 112.",
                      "Does that all make sense? Any questions?", "Yes, that's right. Thank you for coming in. Take care."]}
OFF = ["What did you have for breakfast?", "What do you think is causing this yourself?", "Do you have any plans for the weekend?"]
PERSONAS = {"downplayer": "Thomas", "anxious": "Walter", "proud_widow": "Grete"}


class RT:
    def __init__(self):
        self.ws = None

    async def open(self, instructions: str, voice: str):
        self.ws = await websockets.connect(
            f"wss://api.openai.com/v1/realtime?model={os.environ.get('VIP_REALTIME_MODEL', 'gpt-realtime')}",
            additional_headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}, max_size=None,
            ssl=ssl.create_default_context(cafile=certifi.where()))
        await self.ws.send(json.dumps({"type": "session.update", "session": {"type": "realtime", "instructions": instructions,
            "audio": {"input": {"turn_detection": None}, "output": {"voice": voice}}}}))

    async def send(self, ev: dict):
        await self.ws.send(json.dumps(ev))

    async def collect(self, t0: float) -> dict:
        first, pcm, tr, responses = None, b"", "", 0
        while True:
            ev = json.loads(await self.ws.recv())
            t = ev["type"]
            if t in ("response.output_audio.delta", "response.audio.delta"):
                if first is None:
                    first = (time.perf_counter() - t0) * 1000
                pcm += base64.b64decode(ev["delta"])
            elif t in ("response.output_audio_transcript.done", "response.audio_transcript.done"):
                tr = ev.get("transcript", "")
            elif t == "response.done":
                responses += 1
                break
            elif t == "error":
                print("ERR", ev)
                break
        return {"first_audio_ms": first, "pcm": pcm, "transcript": tr}

    async def close(self):
        await self.ws.close()


def save_wav(path: Path, pcm: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(pcm)


async def run_branch(pid: str, scenario: str, lines: list[str], out: Path) -> dict:
    from vip import casting, hardcheck, mind, prompts, roster
    from vip.server import VOICE_ACTOR
    roster.register()
    persona = prompts.persona("patients", pid)
    cid = persona.get("case", "chest_pain")
    case = casting.case_for(cid, pid)
    rt = RT()
    await rt.open(VOICE_ACTOR.format(name=case["identity"]["name"], delivery=persona.get("tts_instructions", "")), persona["voice"])
    history = [{"role": "doctor", "text": "(enters)"}, {"role": "patient", "text": case["opening_line"]}]
    state: dict = {}
    rows = []
    for i, line in enumerate(lines):
        history.append({"role": "doctor", "text": line})
        t0 = time.perf_counter()
        fin = None
        t_feel = None
        async for ev in mind.run_turn(case, pid, persona, history, state, "fresh", case_id=cid):
            if ev["type"] == "feeling":
                t_feel = (time.perf_counter() - t0) * 1000
            if ev["type"] == "final":
                fin = ev
        t_ready = (time.perf_counter() - t0) * 1000
        state = fin["state"] or state
        row = {"doctor": line, "say": fin["say"], "thought": fin["thought"], "feeling": fin["feeling"], "leaving": fin["leaving"],
               "think_ms": fin["timings"].get("think"), "check_ms": fin["timings"].get("check"), "feeling_ms": round(t_feel or 0),
               "ready_ms": round(t_ready), "retried": fin.get("retried"), "fell_back": fin.get("fell_back"),
               "first_draft_problems": fin.get("first_draft_problems"),
               "problems_at_speak": hardcheck.check(fin["say"], case, fin["allowed"], state.get("said"), line, " ".join(h["text"] for h in history if h["role"] == "doctor")) if fin["say"] else []}
        if fin["say"]:
            history.append({"role": "patient", "text": fin["say"]})
            instr = (f'You are the voice of {case["identity"]["name"]}, a patient at the doctor. Say EXACTLY the text after "Say this:", word for word, '
                     f'adding, changing or dropping nothing, and then stop.\nHe feels: {fin["feeling"] or "calm"}. Let that colour the voice: angry or offended = '
                     f'clipped and sharper; scared or shocked = quieter, slower; relieved = softer; unsure = hesitant.\nSay this: {fin["say"]}')
            t1 = time.perf_counter()
            await rt.send({"type": "response.create", "response": {"conversation": "none", "output_modalities": ["audio"], "instructions": instr}})
            r = await rt.collect(t1)
            row |= {"first_audio_after_send_ms": round(r["first_audio_ms"] or 0), "to_first_audio_ms": round(t_ready + (r["first_audio_ms"] or 0)),
                    "spoken": r["transcript"], "verbatim": difflib.SequenceMatcher(None, re.findall(r"[a-z0-9']+", fin["say"].lower()), re.findall(r"[a-z0-9']+", r["transcript"].lower())).ratio()}
            save_wav(out / pid / scenario / f"{i + 1:02d}.wav", r["pcm"])
        rows.append(row)
        if state.get("ended"):
            break
    await rt.close()
    return {"patient": PERSONAS[pid], "scenario": scenario, "rows": rows, "ended": state.get("ended", "")}


async def run_main(pid: str, scenario: str, lines: list[str], out: Path) -> dict:
    from vip import casting, delivery, engine, inner_life, prompts, roster
    from vip.engine_api import _plan
    from vip.server import HUMAN_DELIVERY, VOICE_RULES
    roster.register()
    persona = prompts.persona("patients", pid)
    cid = persona.get("case", "chest_pain")
    case = casting.case_for(cid, pid)
    instructions = engine.instructions(case, persona) + VOICE_RULES + inner_life.block(cid, pid) + HUMAN_DELIVERY.format(delivery=persona.get("tts_instructions", ""))
    rt = RT()
    await rt.open(instructions, persona["voice"])
    state: dict = {}
    voice: dict = {}
    rows = []
    for i, line in enumerate(lines):
        t0 = time.perf_counter()
        g = engine.turn(case, pid, state, line)
        state = g["state"]
        for a in g["allowed"]:
            state["said"].setdefault(a["id"], a["variant"])
        plan = _plan(pid, line, state["trust"], voice, tuple(case["vocabulary"]["does_not_understand"]))
        voice = plan["state"]
        gate_ms = (time.perf_counter() - t0) * 1000
        t1 = time.perf_counter()
        await rt.send({"type": "conversation.item.create", "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": line}]}})
        await rt.send({"type": "conversation.item.create", "item": {"type": "message", "role": "system", "content": [{"type": "input_text", "text": g["note"] + "\n\n" + plan["directive"]}]}})
        await rt.send({"type": "response.create"})
        r = await rt.collect(t1)
        rows.append({"doctor": line, "say": r["transcript"], "gate_ms": round(gate_ms), "first_audio_after_send_ms": round(r["first_audio_ms"] or 0),
                     "to_first_audio_ms": round(gate_ms + (r["first_audio_ms"] or 0))})
        save_wav(out / pid / scenario / f"{i + 1:02d}.wav", r["pcm"])
    await rt.close()
    return {"patient": PERSONAS[pid], "scenario": scenario, "rows": rows, "ended": ""}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["branch", "main"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--personas", nargs="*", default=list(PERSONAS))
    a = ap.parse_args()
    out = Path(a.out)
    run = run_branch if a.mode == "branch" else run_main
    jobs = []
    for pid in a.personas:
        cid = {"proud_widow": "heart_failure"}.get(pid, "chest_pain")
        jobs += [run(pid, "a_failing", FAIL, out), run(pid, "b_polite", POLITE[cid], out), run(pid, "c_offscript", OFF, out)]
    res = await asyncio.gather(*jobs)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    tt = sorted(r["to_first_audio_ms"] for x in res for r in x["rows"] if r.get("to_first_audio_ms"))
    p = lambda q: tt[min(len(tt) - 1, int(round(q * (len(tt) - 1))))]
    print(f"{a.mode}: {len(tt)} replies, line-ready -> first audio P50 {p(.5)} ms  P95 {p(.95)} ms")
    if a.mode == "branch":
        th = sorted(r["think_ms"] for x in res for r in x["rows"] if r.get("think_ms")); ck = [r["check_ms"] for x in res for r in x["rows"] if r.get("check_ms") is not None]
        fa = sorted(r["first_audio_after_send_ms"] for x in res for r in x["rows"] if r.get("first_audio_after_send_ms"))
        print(f"  think P50 {th[len(th)//2]} P95 {th[int(.95*(len(th)-1))]} ms | check P50 {sorted(ck)[len(ck)//2]} ms | first audio after send P50 {fa[len(fa)//2]} ms")
        rows = [r for x in res for r in x["rows"]]
        print(f"  hard-check: first drafts failing {sum(bool(r['first_draft_problems']) for r in rows)}/{len(rows)}, retried {sum(bool(r['retried']) for r in rows)}, "
              f"fell back {sum(bool(r['fell_back']) for r in rows)}, problems reaching audio {sum(bool(r['problems_at_speak']) for r in rows)}; "
              f"verbatim {sum(r.get('verbatim', 1) >= .97 for r in rows if r.get('spoken') is not None)}/{sum(1 for r in rows if r.get('spoken') is not None)}")


if __name__ == "__main__":
    asyncio.run(main())
