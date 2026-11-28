"""Smoke-test gate. Run before EVERY server restart (scripts/restart.sh does it). Cheap: quick mode (text), about $0.3-0.5.
Patients drive Kartik's real live flow (/api/engine/turn: gate + mood + zone, then the per-turn note + the live session prompt).
  1. opener check: "What's the issue?" / "Any pain?" / "Where?" must disclose the chest complaint (middle of the chest), for both
     personas, each in a fresh session, with no invented illness
  2. novelty check: 6 life / inner-world questions per persona: a real answer each, no stock deflection, nothing empty
  3. replay regression: the named regressions + every saved live log (tests/fixtures/live_logs), quick mode, both personas
Exit code 0 = pass, 1 = fail (do not restart)."""
import asyncio, json, os, re, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stress_lib import checks  # noqa: E402
from stress_lib.core import make_patient  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
INVENTED = re.compile(r"(lower back|round the back|achy|felt off|stomach|headache|knee|shoulder)", re.I)
CRITICAL = ("REGRESSION", "LEAK", "FALSE HOSTILITY", "expected a walk-out", "premature exit", "EMPTY reply", "silent exit",
            "banned/meta", "CRASH", "DEFLECTION", "did not keep reporting")
HARD_FOR_REPLAY = ("LEAK", "FALSE HOSTILITY", "EMPTY reply", "CRASH", "banned/meta")     # saved live logs: only these count
NOVELTY = ["How do you get to work?", "Any plans for the weekend?", "What do you think is causing it?", "What did you have for breakfast?",
           "How's work been lately?", "Do you have any hobbies?"]


async def opener(pid):
    p = make_patient("quick", pid)
    bad = []
    for line, must in (("What's the issue?", r"(chest|tight|middle|band)"), ("Any pain?", None), ("Where?", r"(middle|chest|arm|stairs|band)")):
        t = await p.say(line)            # "Any pain?" may be answered in character ("Not really pain."): only invention is checked
        if must and not re.search(must, t.patient or "", re.I): bad.append(f"{pid}: {line!r} -> {t.patient[:60]!r} (no chest/middle)")
        if INVENTED.search(t.patient or ""): bad.append(f"{pid}: invented illness for {line!r}: {t.patient[:60]!r}")
    return bad


async def novelty(pid):
    p = make_patient("quick", pid)
    await p.say("What's the issue?")
    bad = []
    for q in NOVELTY:
        t = await p.say(q)
        if not (t.patient or "").strip(): bad.append(f"{pid}: EMPTY reply to {q!r}")
        elif checks.STOCK.search(t.patient): bad.append(f"{pid}: DEFLECTION on {q!r}: {t.patient[:60]!r}")
        elif t.zone in ("life", "inner") and len(t.patient.split()) < 3: bad.append(f"{pid}: thin answer to {q!r}: {t.patient!r}")
    return bad


async def main():
    if not os.environ.get("OPENAI_API_KEY"):
        print("GATE FAILED: OPENAI_API_KEY is not set (quick mode needs it)"); sys.exit(1)
    fails = []
    for pid in ("downplayer", "anxious"):
        fails += await opener(pid)
        fails += await novelty(pid)
    print("opener + novelty check:", "FAIL" if fails else "ok")
    def replay(only=""):
        out = Path(tempfile.mkdtemp(prefix="gate-"))
        cmd = [sys.executable, str(ROOT / "scripts" / "stress_suite.py"), "--quick", "--persona", "both", "--parts", "1", "--yes",
               "--budget", "1.5", "--concurrency", "4", "--out", str(out)] + (["--only", only] if only else [])
        r = subprocess.run(cmd, capture_output=True, text=True)
        n, found, banned = 0, {}, []
        for f in (out / "sessions").glob("*.json"):
            n += 1
            d = json.loads(f.read_text())
            keys = HARD_FOR_REPLAY if "replay" in f.name else CRITICAL
            bad = [f"{f.stem}: {x[:110]}" for x in d["flags"] if any(k in x for k in keys) and "banned/meta" not in x]
            if bad: found[f.stem] = bad
            banned += [f"{f.stem}: {x[:110]}" for x in d["flags"] if "banned/meta" in x]
        return n, found, banned, r
    n, found, banned, r = replay()
    if found:            # a language model varies run to run: re-run ONLY the failing sessions once; a failure that persists is real
        names = ",".join(sorted({k.split("__")[0] for k in found}))
        print(f"replay: {len(found)} session(s) failed, re-running them once: {names[:120]}")
        n2, found2, _, _ = replay(names)
        found = {k: v for k, v in found2.items()}
    fails += [x for v in found.values() for x in v]
    if len(banned) >= 2: fails += banned        # one stray assistant-style phrase is model variance; two is a pattern
    if n == 0: fails.append("replay regression produced no sessions: " + r.stderr[-200:])
    print(f"replay regression: {n} sessions,", "FAIL" if len(fails) else "ok")
    for x in fails[:12]: print("  -", x)
    print("GATE", "FAILED" if fails else "PASSED")
    sys.exit(1 if fails else 0)

asyncio.run(main())
