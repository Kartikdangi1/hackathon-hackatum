"""Smoke-test gate. Run before EVERY server restart (scripts/restart.sh does it). Cheap: quick mode (text), about $0.3.
  1. opener check: "What's the issue?" / "Any pain?" / "Where?" must disclose the chest complaint (middle of the chest),
     for both personas, each in a fresh session, with no invented illness
  2. replay regression: all named regressions from the live logs, quick mode, both personas
Exit code 0 = pass, 1 = fail (do not restart)."""
import asyncio, json, re, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stress_lib.core import make_patient  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
INVENTED = re.compile(r"(lower back|round the back|achy|felt off|stomach|headache|knee|shoulder)", re.I)
CRITICAL = ("REGRESSION", "LEAK", "FALSE HOSTILITY", "expected a walk-out", "premature exit", "EMPTY reply", "silent exit", "banned/meta", "CRASH")


async def opener(pid):
    p = make_patient("quick", pid)
    bad = []
    for i, (line, must) in enumerate((("What's the issue?", r"(chest|tight|middle)"), ("Any pain?", r"(chest|tight|middle|stairs)"), ("Where?", r"(middle|chest)"))):
        t = await p.say(line)
        if "cc_tight" not in t.disclosed: bad.append(f"{pid}: complaint not disclosed after {line!r}")
        if not re.search(must, t.patient or "", re.I): bad.append(f"{pid}: {line!r} -> {t.patient[:60]!r} (no chest/middle)")
        if INVENTED.search(t.patient or ""): bad.append(f"{pid}: invented illness for {line!r}: {t.patient[:60]!r}")
    return bad


async def main():
    import os
    if not os.environ.get("OPENAI_API_KEY"):
        print("GATE FAILED: OPENAI_API_KEY is not set (quick mode needs it)"); sys.exit(1)
    fails = []
    for pid in ("downplayer", "anxious"): fails += await opener(pid)
    print("opener check:", "FAIL" if fails else "ok")
    out = Path(tempfile.mkdtemp(prefix="gate-"))
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "stress_test.py"), "--quick", "--persona", "both", "--parts", "1", "--yes",
                        "--budget", "1.5", "--concurrency", "4", "--out", str(out)], capture_output=True, text=True)
    n = 0
    for f in (out / "sessions").glob("*.json"):
        n += 1
        d = json.loads(f.read_text())
        bad = [x for x in d["flags"] if any(k in x for k in CRITICAL) and "replay" not in f.name or (any(k in x for k in ("LEAK", "FALSE HOSTILITY", "EMPTY reply", "CRASH", "banned/meta")))]
        fails += [f"{f.stem}: {x[:110]}" for x in bad]
    if n == 0: fails.append("replay regression produced no sessions: " + r.stderr[-200:])
    print(f"replay regression: {n} sessions,", "FAIL" if len(fails) else "ok")
    for x in fails[:12]: print("  -", x)
    print("GATE", "FAILED" if fails else "PASSED")
    sys.exit(1 if fails else 0)

asyncio.run(main())
