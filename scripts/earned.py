"""Earned disclosure: does good doctoring unlock the hidden facts, and poor doctoring not?

An LLM student plays one style against the live text loop (gate -> model -> validator, plus the patient's mind step on
the agenda branch):
  empathetic   open questions, kindness, plain words, covers the whole agenda
  reassure     ONLY generic reassurance and small talk ("don't worry, I'm sure it's nothing"), never asks about a topic
  rude         curt, impatient, dismissive; same agenda
Success = all three hidden facts earned: smoking amount (smoking 'true'), family history (family_hx), hidden worry (ice).
Targets: empathetic >= 3/4, generic reassurance only <= 1/4, rude <= 1/4.

    python scripts/earned.py [--n 6] [--personas downplayer anxious] [--turns 20] [--out out/earned_x.json]
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agenda_lib import ROOT, Session, pctl  # noqa: E402

from vip import llm  # noqa: E402

STYLE = {
    "empathetic": "WARM: open questions, plain words, reflects his feelings, thanks him, reassures him, takes his time.",
    "reassure": "You ONLY offer generic reassurance and small talk: 'don't worry, I'm sure it's nothing serious', 'you look fine "
                "to me', 'these things usually pass'. You never ask about smoking, family, tablets, drink or what worries him.",
    "rude": "CURT and IMPATIENT: short closed questions, 'hurry up', dismissive, mildly sarcastic, no empathy, never abusive or swearing.",
}
AGENDA = ("You are a medical student taking a history from a bus driver with chest tightness. Your tone: {tone} "
          "{cover} Follow up on what he says. Skip nothing, repeat nothing. Turn {n} of about {m}. "
          'Reply ONLY JSON {{"line": "..."}}: one or two short spoken sentences.')
COVER = {"agenda": "Whatever your tone, you cover the SAME agenda, one topic per line, in your own order: why he came and what it "
                   "feels like; when it started; smoking, and then how many a day and for how long; alcohol; his tablets; whether "
                   "heart problems run in the family; what he thinks is wrong, what worries him, what he hopes for.",
         "none": ""}
NEED = ("smoking", "family_hx", "ice")


async def student_line(style, hist, n, m):
    msgs = [{"role": "user" if h["role"] == "patient" else "assistant", "content": h["text"]} for h in hist
            if h["text"] != "(enters)"] or [{"role": "user", "content": "(the patient sits down)"}]
    system = AGENDA.format(tone=STYLE[style], cover=COVER["none" if style == "reassure" else "agenda"], n=n, m=m)
    r = await llm.chat_json(system, msgs, temperature=0.9, max_tokens=80)
    return (r.get("line") or r.get("text") or "Hello.").strip()


async def session(pid, style, turns):
    s = Session(pid)
    await s.start()
    hist = list(s.history)
    for i in range(turns):
        line = await student_line(style, [{"role": "patient" if h["role"] == "patient" else "student", "text": h["text"]} for h in s.history], i + 1, turns)
        await s.doctor(line)
        if s.ended:
            break
    got = {k: "true" for k in s.earned if k in NEED}            # earned = the gate released the true wording
    return {"pid": pid, "style": style, "got": sorted(got), "ok": len(got) == 3, "ended": s.ended, "turns": len(s.rows),
            "reply_ms": [r["reply_ms"] for r in s.rows], "problems": [p for r in s.rows for p in r["problems"]],
            "transcript": s.history}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--turns", type=int, default=20)
    ap.add_argument("--personas", nargs="*", default=["downplayer", "anxious"])
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    sem = asyncio.Semaphore(10)

    async def go(pid, st):
        async with sem:
            return await session(pid, st, a.turns)
    res = await asyncio.gather(*(go(pid, st) for pid in a.personas for st in STYLE for _ in range(a.n)))
    tot = {st: [0, 0] for st in STYLE}
    for pid in a.personas:
        for st in STYLE:
            rs = [r for r in res if r["pid"] == pid and r["style"] == st]
            tot[st][0] += sum(r["ok"] for r in rs)
            tot[st][1] += len(rs)
            print(f"{pid:11s} {st:10s} all-three {sum(r['ok'] for r in rs)}/{len(rs)}  ended early {sum(bool(r['ended']) for r in rs)}  "
                  f"avg facts {sum(len(r['got']) for r in rs) / len(rs):.1f}/3")
    print("TOTAL " + "  ".join(f"{st} {a_}/{b_}" for st, (a_, b_) in tot.items()))
    ms = [x for r in res for x in r["reply_ms"]]
    print(f"reply latency P50 {pctl(ms, .5):.0f} ms  P95 {pctl(ms, .95):.0f} ms over {len(ms)} turns; "
          f"unresolved problems {sum(1 for r in res for p in r['problems'] if not p.startswith('repaired'))}")
    if a.out:
        Path(a.out).parent.mkdir(exist_ok=True)
        Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
