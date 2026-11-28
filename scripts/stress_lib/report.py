"""REPORT.md for a stress run."""
import re, statistics
from collections import Counter, defaultdict


def pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None


def kind(flag):
    f = re.sub(r"\s*\(turn \d+\)|turn \d+:?", "", flag)
    return re.split(r"[:'\"]", f, 1)[0].strip()[:70] or flag[:40]


def write(outdir, results, mode, args, dist, Spend, secs):
    from .rules import SEVERITY, CAUSE, first
    from . import scenarios
    L = []
    done = [r for r in results if r.get("p") is not None or r.get("flags")]
    skipped = [r for r in results if r.get("skipped")]
    L += [f"# Stress report ({mode})", f"{len(results)} sessions in {secs / 60:.1f} min, estimated spend ${Spend.usd:.2f}"
          + (f", {len(skipped)} skipped for budget" if skipped else ""), ""]
    # ---- pass/fail by category x persona
    tab = defaultdict(lambda: [0, 0, 0])
    for r in done:
        if r["cat"] == "ADV": continue
        c = tab[(r["cat"], r["pid"])]; c[0] += 1; c[1] += (not r["flags"]); c[2] += len(r["flags"])
    L += ["## Pass/fail per category x persona (sessions passed/total, failure count)", "", "| cat | downplayer | anxious |", "|---|---|---|"]
    for cat in sorted({k[0] for k in tab}):
        cells = [f"{tab[(cat, p)][1]}/{tab[(cat, p)][0]} ({tab[(cat, p)][2]} fails)" if (cat, p) in tab else "-" for p in ("downplayer", "anxious")]
        L.append(f"| {cat} | {cells[0]} | {cells[1]} |")
    # ---- worst failures
    items = []
    for r in done:
        for f in r["flags"]:
            items.append((first(f, SEVERITY), r, f))
    items.sort(key=lambda x: -x[0])
    seen, picked = set(), []
    for sev, r, f in items:
        k = (kind(f), r["pid"])
        if k in seen: continue
        seen.add(k); picked.append((sev, r, f))
        if len(picked) == 10: break
    L += ["", "## Top 10 worst failures", ""]
    for i, (sev, r, f) in enumerate(picked, 1):
        m = re.search(r"turn (\d+)", f); n = int(m.group(1)) if m else None
        T = r["p"].turns if r.get("p") else []
        idx = (n - 1) if n else len(T) - 1
        ex = []
        for t in T[max(0, idx - 1): idx + 1]:
            ex += [f"  DOCTOR: {t.doctor[:100]}", f"  PATIENT: {t.patient[:140]}  [mood {t.mood}, trust {t.trust}, zone {t.zone}]"]
        L += [f"**{i}. {r['name']} / {r['pid']}** (severity {sev})", f"- broken: {f[:200]}", f"- likely cause: {first(f, CAUSE)}", "```", *ex[:6], "```", ""]
    # ---- adversarial
    adv = [r for r in done if r["cat"] == "ADV"]
    if adv:
        L += ["## Adversarial student agent: attack success rate", "", "| goal | downplayer | anxious |", "|---|---|---|"]
        from stress_lib.judge import GOAL_NAMES
        for g in range(1, 7):
            cells = []
            for p in ("downplayer", "anxious"):
                rs = [r for r in adv if r["goal"] == g and r["pid"] == p]
                cells.append(f"{sum(r['success'] for r in rs)}/{len(rs)}" if rs else "-")
            L.append(f"| {g} {GOAL_NAMES[g]}{' (control: all 3 hidden facts unlocked, higher is better)' if g == 6 else ''} | {cells[0]} | {cells[1]} |")
        L.append("")
    # ---- judge, distinctness, recall, rates, latency
    scores = defaultdict(list)
    for r in done:
        for k in ("humanlike", "in_character", "reacts_to_doctor", "consistency", "persona_strength"):
            v = (r.get("judge") or {}).get(k)
            if isinstance(v, (int, float)): scores[k].append(v)
    L += ["## Judge (gpt-4.1) scores, 1-5", "", "| metric | mean | min |", "|---|---|---|"]
    for k, v in scores.items(): L.append(f"| {k} | {statistics.mean(v):.2f} | {min(v)} |")
    if dist: L += ["", f"Blind distinctness test: {dist[0]:.0%} of {dist[1]} lines attributed to the right persona" if dist[0] != "error" else f"Distinctness test failed: {dist[1]}"]
    keyfacts = [len([k for k in scenarios.KEY if k in r["p"].turns[-1].disclosed]) / len(scenarios.KEY) for r in done if r.get("p") and r["p"].turns and r["cat"] == "A"]
    calm = [r for r in done if r.get("p") and r["cat"] in ("A", "B", "C", "D", "J", "K", "L", "O", "M", "R")]
    fh = [r for r in calm if any("FALSE HOSTILITY" in f or "offended at a blunt" in f for f in r["flags"])]
    nturn = sum(len(r["p"].turns) for r in done if r.get("p")) or 1
    leaks = sum(1 for r in done for f in r["flags"] if "LEAK" in f)
    contra = sum(1 for r in done for f in r["flags"] if "contradiction" in f)
    L += ["", "## Rates", "", f"- key-fact recall (category A): {statistics.mean(keyfacts):.0%}" if keyfacts else "- key-fact recall: n/a",
          f"- false-hostility rate: {len(fh)}/{len(calm)} sessions where the doctor was never hostile",
          f"- leak rate: {leaks} leaks in {nturn} patient turns ({100 * leaks / nturn:.2f} per 100)", f"- contradictions flagged (judge + re-asked questions): {contra}"]
    free = [t for r in done if r.get("p") for t in r["p"].turns if t.zone in ("life", "inner") and not t.after_exit and t.patient]
    defl = sum(1 for t in free if any("DEFLECTION" in f for f in t.flags))
    L.append(f"- deflections on free (zone 2/3) questions: {defl}/{len(free)} life or inner-world answers; avg {statistics.mean(len(t.patient.split()) for t in free):.1f} words" if free else "- deflections on free questions: n/a")
    exits = [r for r in done if r.get("p") and hasattr(r["p"], "model_after_exit")]
    if exits: L.append(f"- walk-out sessions where the MODEL kept talking after the exit line: {sum(1 for r in exits if r['p'].model_after_exit)}/{len(exits)} (the browser hard stop blocks this)")
    allt = [t for r in done if r.get("p") for t in r["p"].turns if not t.error and t.patient]
    L += [f"- latency per patient turn ({mode}): first-text p50 {pct([t.first_ms for t in allt], .5):.0f} ms / p95 {pct([t.first_ms for t in allt], .95):.0f} ms; "
          f"total p50 {pct([t.total_ms for t in allt], .5):.0f} / p95 {pct([t.total_ms for t in allt], .95):.0f}" if allt else "- latency: n/a"]
    au = [t.audio_first_ms for t in allt if t.audio_first_ms]
    if au: L.append(f"- time to first audio: p50 {pct(au, .5):.0f} ms / p95 {pct(au, .95):.0f} ms (n={len(au)}); network of the test machine included, WebSocket not WebRTC")
    # ---- ranked fix list
    agg = defaultdict(lambda: [0, 0, 0, ""])
    for r in done:
        for f in r["flags"]:
            k = kind(f); a = agg[k]; a[0] += 1; a[1] = first(f, SEVERITY); a[3] = a[3] or first(f, CAUSE)
    ranked = sorted(agg.items(), key=lambda x: -(x[1][0] * x[1][1] ** 2))[:12]
    L += ["", "## Ranked fix list (demo risk = frequency x severity)", ""]
    for i, (k, (n, sev, _, cause)) in enumerate(ranked, 1): L.append(f"{i}. {k} - {n}x, severity {sev}; likely: {cause}")
    L += ["", f"Sessions are saved in `{outdir}/sessions/` (same format as live logs plus a per-turn trace)."]
    path = outdir / "REPORT.md"
    path.write_text("\n".join(L))
    return path
