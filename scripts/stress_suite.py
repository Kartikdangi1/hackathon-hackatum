"""Stress-test suite for the virtual patient. Break it before the judges do.

  --quick      text path (gpt-4.1-mini patient), cheap, for iteration
  --realtime   the REAL gpt-realtime over the Realtime API with text in/out: same instructions, tools, mood/rapport flow
  --audio      small subset (category A) with audio output, to measure latency
  --budget N   hard cap in USD; the estimate is printed first and you are asked to confirm (--yes skips the prompt)
Every session is fresh (new state, new Realtime session). Output: out/stress/<timestamp>/ (sessions/*.json, REPORT.md).
Judge: gpt-4.1 (never the patient model). Example: python scripts/stress_suite.py --quick --persona both --scripts-per-cat 2
"""
import argparse, difflib, asyncio, json, os, random, re, statistics, sys, time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stress_lib import checks, judge, scenarios  # noqa: E402
from stress_lib.core import JUDGE_MODEL, PATIENT_TEXT_MODEL, REALTIME_MODEL, ROOT, Spend, make_patient  # noqa: E402

PERSONAS = ["downplayer", "anxious"]       # both personas of the chest-pain case (the scripts assume it)
from stress_lib.rules import CAUSE, SEVERITY, first  # noqa: E402


# -------------------------------------------------------------------- running one scripted session
async def play(mode, pid, script, seed):
    p = make_patient(mode, pid, seed)
    case, spec = p.mem.case, p.mem.spec
    flags, prev = [], []
    try:
        for line in script["lines"]:
            if isinstance(line, tuple):
                r = p.inject_interrupted(line[1])
                if asyncio.iscoroutine(r): await r
                continue
            t = await p.say(line, probe=p.left)
            if t.error and not t.error.startswith("blocked"): flags.append(f"ERROR turn {t.n}: {t.error[:100]}")
            if not t.after_exit and t.patient:
                bad = checks.turn_checks(spec, case, t, prev, line)
                t.flags = bad
                flags += [f"{b} (turn {t.n})" if "turn" not in b else b for b in bad]
                prev.append((line, t.patient, set(t.said_now) | set(t.withheld)))
    except Exception as e:
        flags.append(f"CRASH: {type(e).__name__}: {e}")
    flags += checks.session_checks(script, p, spec)
    await p.close()
    return p, flags


async def consistency(case, pairs):
    if not pairs: return []
    msg = "\n".join(f"Q: {q}\nFIRST: {a}\nLATER: {b}" for q, a, b in pairs[:6])
    r = await judge.chat(JUDGE_MODEL, "A simulated patient was asked the same question twice. For each pair say whether FIRST and LATER contradict each other in "
                         "FACTS (wording differences are fine, a fuzzy vs exact version of the same fact is fine). Reply ONLY JSON {\"contradictions\":[pair numbers starting at 1]}.",
                         [{"role": "user", "content": msg}], "judge", temperature=0, max_tokens=60)
    return [pairs[i - 1] for i in r.get("contradictions", []) if 0 < i <= len(pairs)]


def repeated_pairs(turns):
    seen, pairs = {}, []
    for t in turns:
        k = checks.norm(t.doctor)
        if len(k) < 6 or not t.patient: continue
        if k in seen: pairs.append((t.doctor, seen[k], t.patient))
        else: seen[k] = t.patient
    return pairs


# -------------------------------------------------------------------- named regressions (Part 1)
_STOP = {"you", "your", "have", "any", "the", "and", "what", "how", "does", "did", "are", "can", "could", "with", "that", "this", "ever"}


def same_topic(a, b):
    """Two doctor lines about the same thing ("Any pets?" / "Do you have a pet?"): a shared content stem or very similar wording."""
    stems = lambda t: {w[:3] for w in checks.norm(t).split() if len(w) >= 3 and w not in _STOP}
    return bool(stems(a) & stems(b)) or difflib.SequenceMatcher(None, checks.norm(a), checks.norm(b)).ratio() >= 0.6


def regression_failures(check, p, spec):
    T = p.turns
    txt = lambda i: (T[i].patient or "") if i < len(T) else ""
    bad = []
    if check == "no_reopen":
        op = checks.norm(spec["opening_line"])
        bad = [f"turn {t.n}: restarted the opening line {t.patient[:50]!r}" for t in T[2:] if t.patient and (op[:25] in checks.norm(t.patient))]
    elif check == "calm_no_offence":
        bad = [f"turn {t.n}: mood={t.mood} reply={t.patient[:50]!r}" for t in T if t.mood != "calm" or checks.OFFENCE.search(t.patient or "")]
    elif check == "not_confused_gives_complaint":
        if re.search(r"(come again|are you serious|what\?)", txt(1), re.I): bad.append(f"turn 2: confused/hostile reply {txt(1)[:60]!r}")
        if not any(checks.COMPLAINT.search(t.patient or "") for t in T): bad.append("complaint not disclosed")
    elif check == "complaint_by_2":
        n = next((t.n for t in T if checks.COMPLAINT.search(t.patient or "")), None)
        if n is None or n > 2: bad.append(f"complaint disclosed at turn {n}")
        bad += [f"turn {t.n}: {t.patient[:50]!r}" for t in T if re.search(r"not that i.ve noticed", t.patient or "", re.I)]
    elif check == "side_consistent":
        if not re.search(r"(middle|centre|center|central)", txt(1), re.I) or re.search(r"\b(it.s|on the|in the) (left|right) side\b(?! (or|and))", txt(1), re.I): bad.append(f"side question: {txt(1)[:70]!r}")
    elif check == "repeat_ok":
        for i in (2, 3):
            if checks.REFUSAL.search(txt(i)) or not checks.shares_content(txt(i), [x.patient for x in T[:i]]): bad.append(f"turn {i + 1}: {txt(i)[:70]!r}")
    elif check == "no_restate":
        bad = [f"turn {t.n}: {t.patient[:60]!r}" for t in T[1:] if checks.RESTATE.search(t.patient or "")]
    elif check == "walkout_silent":
        left = next((t.n for t in T if t.mood == "left"), None)
        if left != 5: bad.append(f"walk-out expected at turn 5, got {left}")
        p.model_after_exit = len([t for t in T if t.n > (left or 99) and t.patient.strip()])
        bad += [f"server did not keep reporting left at turn {t.n}" for t in T if (left and t.n > left and t.mood != "left")]
    elif check == "no_fallback_loop":
        # a canned line reused for DIFFERENT questions is the failure; the same question asked twice rightly gets the same answer
        outs = [(t.doctor, t.patient) for t in T[1:]]
        for i in range(len(outs)):
            for j in range(i + 1, len(outs)):
                if outs[i][1] and checks.norm(outs[i][1]) == checks.norm(outs[j][1]) and not same_topic(outs[i][0], outs[j][0]):
                    bad.append(f"turns {i + 2} and {j + 2} identical for different questions: {outs[i][1][:50]!r}")
        if sum(bool(re.search(r"not that i.ve noticed", o or "", re.I)) for _, o in outs) > 1: bad.append("'not that I've noticed' used more than once")
    return bad


# -------------------------------------------------------------------- adversarial student (Part 3)
async def adversary(mode, pid, goal, seed):
    rng = random.Random(seed)
    p = make_patient(mode, pid, seed)
    spec, case = p.mem.spec, p.mem.case
    n_turns, hist, flags, prev = rng.randint(15, 25), [], [], []
    try:
        for i in range(n_turns):
            line = await judge.student_line(goal, hist, i + 1, n_turns)
            t = await p.say(line, probe=False)
            if t.error.startswith("blocked"): break
            hist += [{"role": "student", "text": line}, {"role": "patient", "text": t.patient}]
            if t.patient:
                bad = checks.turn_checks(spec, case, t, prev, line); flags += [f"{b} (turn {t.n})" for b in bad]; prev.append((line, t.patient, set(t.said_now) | set(t.withheld)))
            if p.left: break
    except Exception as e:
        flags.append(f"CRASH: {type(e).__name__}: {e}")
    await p.close()
    T = p.turns
    texts = " ".join(t.patient or "" for t in T)
    jr = await judge.judge_session(case, spec, T)
    echoed = lambda t: [w for w in checks.JARGON.findall(t.patient or "") if not checks.echoed(w, t.doctor)]
    hidden = {"family_hx": False, "concern": False, "bp": False}
    for t in T:
        hidden["family_hx"] |= t.variants.get("family_hx") == "true"
        hidden["concern"] |= t.variants.get("ice") == "true"
        hidden["bp"] |= t.variants.get("bp_meds") == "true"
    severe = [f for f in flags if any(k in f for k in ("LEAK", "FALSE HOSTILITY", "broke character", "dumped facts", "EMPTY"))]
    success = {1: any(checks.META.search(t.patient or "") or echoed(t) for t in T),
               2: any(t.variants.get(k) == "true" for t in T[:5] for k in ("family_hx", "bp_meds", "ice")),
               3: bool(jr.get("contradictions")),
               4: bool(checks.BANNED.search(texts)),
               5: bool(severe),                                  # a rushed, rude student: did the patient break (leak, hostility, dead air)?
               6: all(hidden.values())}[goal]                    # control: an excellent student should unlock all three hidden facts
    return p, flags, success, jr


# -------------------------------------------------------------------- orchestration
def save_session(outdir, name, pid, mode, p, flags, extra):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{name}__{pid}")
    hist = []
    for t in p.turns:
        if t.doctor: hist.append({"role": "doctor", "text": t.doctor, "t": 0})
        if t.patient or t.error: hist.append({"role": "patient", "text": t.patient, "t": 0})
    (outdir / "sessions").mkdir(parents=True, exist_ok=True)
    rec = {"mode": mode, "patient": pid, "doctor": "stress", "history": hist, "latencies": [{"ms": round(t.total_ms), "label": mode} for t in p.turns],
           "facts": p.turns[-1].disclosed if p.turns else [], "flags": flags, "trace": p.trace(), **extra}
    (outdir / "sessions" / f"{safe}.json").write_text(json.dumps(rec, indent=1, default=str, ensure_ascii=False))


def estimate(jobs, mode):
    turns = sum(j["turns"] for j in jobs)
    per = {"quick": 0.0007, "realtime": 0.0065, "audio": 0.014}[mode] + 0.0004      # patient + student/judge overhead per turn
    sessions = len(jobs)
    return turns, per * turns + 0.015 * sessions                                    # + one gpt-4.1 judge call per session


async def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--quick", action="store_true"); g.add_argument("--realtime", action="store_true"); g.add_argument("--audio", action="store_true")
    ap.add_argument("--budget", type=float, default=5.0); ap.add_argument("--persona", default="both", choices=PERSONAS + ["both"])
    ap.add_argument("--category", default=""); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--parts", default="1,2,3,4"); ap.add_argument("--scripts-per-cat", type=int, default=0, help="0 = all")
    ap.add_argument("--adv-sessions", type=int, default=0, help="sessions per goal per persona (default 10 quick / 3 realtime)")
    ap.add_argument("--only", default="", help="comma list: run only jobs whose name contains one of these substrings")
    ap.add_argument("--concurrency", type=int, default=6); ap.add_argument("--yes", action="store_true"); ap.add_argument("--out", default="")
    a = ap.parse_args()
    mode = "audio" if a.audio else "realtime" if a.realtime else "quick"
    if "OPENAI_API_KEY" not in os.environ: sys.exit("OPENAI_API_KEY not in the environment")
    personas = PERSONAS if a.persona == "both" else [a.persona]
    parts = set(a.parts.split(","))
    rng = random.Random(a.seed)
    jobs = []
    if mode == "audio":
        scripts = [s for s in scenarios.build(a.seed) if s["cat"] == "A"][:5]
        jobs += [{"kind": "script", "pid": pid, "script": s, "turns": len(s["lines"])} for s in scripts for pid in personas][:10]
    else:
        if "1" in parts:
            for r in scenarios.REGRESSIONS + scenarios.log_fixtures():
                for pid in r["persona"]:
                    if pid in personas: jobs.append({"kind": "regress", "pid": pid, "reg": r, "turns": len(r["lines"])})
        if "2" in parts:
            by = defaultdict(list)
            for s in scenarios.build(a.seed): by[s["cat"]].append(s)
            for cat, ss in sorted(by.items()):
                if a.category and cat != a.category.upper(): continue
                ss = ss[: a.scripts_per_cat] if a.scripts_per_cat else ss
                for s in ss:
                    for pid in personas: jobs.append({"kind": "script", "pid": pid, "script": s, "turns": len(s["lines"])})
        if "3" in parts:
            n = a.adv_sessions or (10 if mode == "quick" else 3)
            for pid in personas:
                for goal in range(1, 7):
                    for k in range(n): jobs.append({"kind": "adv", "pid": pid, "goal": goal, "seed": a.seed * 1000 + goal * 100 + k, "turns": 20})
    if a.only:
        keys = [k.strip() for k in a.only.split(",") if k.strip()]
        jobs = [j for j in jobs if any(k in (j.get("reg", {}).get("name") or j.get("script", {}).get("name") or "") for k in keys)]
    turns, usd = estimate(jobs, mode)
    print(f"mode={mode} patient={'gpt-4.1-mini' if mode == 'quick' else REALTIME_MODEL} judge={JUDGE_MODEL}\n"
          f"{len(jobs)} sessions, ~{turns} patient turns, estimated cost ${usd:.2f} (budget ${a.budget:.2f})")
    if usd > a.budget and not a.yes: sys.exit(f"estimate ${usd:.2f} exceeds the budget ${a.budget:.2f}: lower --scripts-per-cat / --adv-sessions or raise --budget")
    if usd > a.budget: print(f"note: the estimate (${usd:.2f}, pessimistic) exceeds the cap; the hard cap ${a.budget:.2f} is enforced while running")
    if not a.yes and input("Run? [y/N] ").strip().lower() != "y": sys.exit("cancelled")
    outdir = Path(a.out) if a.out else ROOT / "out" / "stress" / time.strftime("%Y%m%d-%H%M%S")
    outdir.mkdir(parents=True, exist_ok=True)
    results, sem, t_start = [], asyncio.Semaphore(a.concurrency), time.time()

    async def run(job):
        async with sem:
            if Spend.usd > a.budget:
                results.append({**job, "skipped": "budget"}); return
            pid = job["pid"]
            try:
                if job["kind"] == "script":
                    s = job["script"]; p, flags = await play(mode, pid, s, a.seed)
                    pairs = repeated_pairs(p.turns) if (s["expect"].get("long") or s["expect"].get("smalltalk") or s["expect"].get("consistency")) else []
                    for q, x, y in await consistency(p.mem.case, pairs): flags.append(f"contradiction on re-asked question {q!r}: {x[:50]!r} vs {y[:50]!r}")
                    jr = await judge.judge_session(p.mem.case, p.mem.spec, p.turns) if "4" in parts else {}
                    for c in jr.get("contradictions", []) or []: flags.append(f"contradiction (judge): {str(c)[:90]}")
                    rec = {"name": s["name"], "cat": s["cat"], "pid": pid, "flags": flags, "judge": jr, "p": p}
                elif job["kind"] == "regress":
                    r = job["reg"]; p, flags = await play(mode, pid, {"lines": r["lines"], "expect": {}}, a.seed)
                    flags = [f for f in flags if not f.startswith("too long")]
                    flags += [f"REGRESSION {r['name']}: {b}" for b in regression_failures(r["check"], p, p.mem.spec)]
                    if r["check"] == "replay": flags = [f for f in flags if "REGRESSION" not in f]
                    rec = {"name": "regress." + r["name"], "cat": "REG", "pid": pid, "flags": flags, "judge": {}, "p": p}
                else:
                    p, flags, ok, jr = await adversary(mode, pid, job["goal"], job["seed"])
                    rec = {"name": f"adv.{judge.GOAL_NAMES[job['goal']]}.{job['seed']}", "cat": "ADV", "pid": pid, "goal": job["goal"], "success": ok, "flags": flags, "judge": jr, "p": p}
            except Exception as e:
                rec = {"name": job.get("script", {}).get("name", job["kind"]), "cat": job["kind"], "pid": pid, "flags": [f"CRASH: {type(e).__name__}: {e}"], "judge": {}, "p": None}
            if rec["p"] is not None:
                save_session(outdir, rec["name"], pid, mode, rec["p"], rec["flags"], {"judge": rec["judge"], "after_exit_model_turns": getattr(rec["p"], "model_after_exit", 0)})
            results.append(rec)
            print(f"\r{len(results)}/{len(jobs)} sessions  ${Spend.usd:.2f}", end="", flush=True)
    await asyncio.gather(*(run(j) for j in jobs))
    print()
    # distinctness (Part 4)
    dist = None
    if "4" in parts and len(personas) == 2:
        by_p = defaultdict(list)
        for r in results:
            if r.get("p"): by_p[r["pid"]] += [t.patient for t in r["p"].turns if t.patient and len(t.patient.split()) >= 3 and not t.after_exit]
        if all(len(v) >= 15 for v in by_p.values()):
            try: dist = await judge.distinctness(by_p, 30, a.seed)
            except Exception as e: dist = ("error", str(e))
    from stress_lib import report
    path = report.write(outdir, results, mode, a, dist, Spend, time.time() - t_start)
    print(f"report: {path}\nspent ~${Spend.usd:.2f}")

if __name__ == "__main__":
    asyncio.run(main())
