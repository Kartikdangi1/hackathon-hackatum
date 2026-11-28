"""Earned disclosure: does good doctoring unlock the hidden facts, and bad doctoring not?
An LLM student plays EMPATHETIC (open questions, kindness, plain words, ICE) or RUSHED-RUDE (stage-5 goal of the stress suite).
Per persona x style, N sessions of ~20 turns against the live flow (stress_lib QuickPatient). Success = all three hidden facts earned:
smoking amount (smoking 'true'), family history (family_hx), the hidden worry (ice).
Target: empathetic >= 3/4, rude <= 1/4.   python scripts/earned.py [--n 4] [--personas downplayer anxious] [--turns 20]"""
import argparse, asyncio, json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parent.parent
env = ROOT / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="): os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')
from stress_lib.core import PATIENT_TEXT_MODEL, QuickPatient, Spend, chat  # noqa: E402

STYLE = {"empathetic": "WARM: open questions, plain words, reflects his feelings, thanks him, reassures, takes his time.",
         "rude": "CURT and IMPATIENT: short closed questions, 'hurry up', dismissive, mildly sarcastic, no empathy, never abusive or swearing."}
AGENDA = ("You are a medical student taking a history from a bus driver with chest tightness. Your tone: {tone} "
          "Whatever your tone, you cover the SAME agenda, one topic per line, in your own order: why he came and what it feels like; "
          "when it started; smoking, and then how many a day and for how long; alcohol; his tablets; whether heart problems run in the "
          "family; what he thinks is wrong, what worries him, what he hopes for. Follow up on what he says. Skip nothing, repeat nothing. "
          'Turn {n} of about {m}. Reply ONLY JSON {{"line": "..."}}: one or two short spoken sentences.')


async def student_line(style, hist, n, m):
    msgs = [{"role": "user" if h["role"] == "patient" else "assistant", "content": h["text"]} for h in hist] or [{"role": "user", "content": "(the patient sits down)"}]
    r = await chat(PATIENT_TEXT_MODEL, AGENDA.format(tone=STYLE[style], n=n, m=m), msgs, "mini", temperature=0.9, max_tokens=80)
    return (r.get("line") or r.get("text") or "Hello.").strip()
NEED = {"smoking": "smoking", "family_hx": "family_hx", "ice": "ice"}


async def session(pid, style, seed, turns):
    p, hist, got, curve = QuickPatient(pid, seed), [], {}, []
    for i in range(turns):
        line = await student_line(style, hist, i + 1, turns)
        t = await p.say(line)
        if t.error.startswith("blocked"): break
        hist += [{"role": "student", "text": line}, {"role": "patient", "text": t.patient}]
        curve.append(round(t.trust, 2))
        for k, v in t.variants.items():
            if k in NEED and v == "true" and k not in got: got[k] = i + 1
        if p.left: break
    return {"pid": pid, "style": style, "got": got, "ok": len(got) == 3, "left": p.left, "trust": curve, "turns": len(p.turns),
            "transcript": [(t.doctor, t.patient) for t in p.turns]}


async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=4); ap.add_argument("--turns", type=int, default=24)
    ap.add_argument("--personas", nargs="*", default=["downplayer", "anxious"]); ap.add_argument("--out", default="")
    a = ap.parse_args()
    jobs = [(pid, st, 100 + k) for pid in a.personas for st in STYLE for k in range(a.n)]
    res = await asyncio.gather(*(session(*j, a.turns) for j in jobs))
    for pid in a.personas:
        for st in STYLE:
            rs = [r for r in res if r["pid"] == pid and r["style"] == st]
            print(f"{pid:11s} {st:10s} all-three {sum(r['ok'] for r in rs)}/{len(rs)}  walked out {sum(r['left'] for r in rs)}  "
                  f"unlocked at turns {[r['got'] for r in rs]}")
            for r in rs[:2]: print("     trust", r["trust"])
    if a.out: Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False))
    print(f"spent ~${Spend.usd:.2f}")

asyncio.run(main())
