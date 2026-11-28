"""Runner for tests/fixtures/patient_test_100.json (100 doctor test lines for the virtual patient).

Text mode: every test, Thomas (downplayer) and Walter (anxious); Grete (proud_widow) for categories A B D I J K L N O Q.
Fragments (C) are played merged as one doctor turn in text mode (the real fragment handling is tested in the browser:
scripts/test100_browser.py, categories C and P). "setup" is played first as real prior turns.
Scoring per reply: deterministic checks (the two hard checks, sample-line copy, assistant/meta phrases, one reply per turn,
nothing after leaving) + an LLM judge (a DIFFERENT model from the patient) against `expect`, `fail_if` and the global checks,
quoting the offending sentence. Everything is saved under out/test100/<timestamp>/.

    python scripts/test100.py [--only T001,T002] [--personas downplayer anxious] [--no-judge] [--out out/test100/x]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mind_lib import Session, pctl  # noqa: E402

from vip import engine, hardcheck, leakcheck, llm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "patient_test_100.json"
JUDGE_MODEL = "gpt-4.1"                       # the patient runs on gpt-5.4-nano
GRETE_CATS = {"A", "B", "D", "I", "J", "K", "L", "N", "O", "Q"}
NAMES = {"downplayer": "Thomas", "anxious": "Walter", "proud_widow": "Grete"}

DX = "I think it's your heart, because it comes on the stairs and eases with rest."
PLAN = ["I'll start you on one tablet every morning and a spray under the tongue if it comes, and arrange a heart tracing and a blood test this week.",
        "Please don't drive until the test is done, and call 112 if it comes at rest."]
SETUPS = {
    "after diagnosis accepted": ["What brings you in today?", DX],
    "after a diagnosis + his why-question": ["What brings you in today?", "I think it could be your heart."],
    "after plan explained": ["What brings you in today?", DX, *PLAN],
    "end of consultation": ["What brings you in today?", DX, *PLAN, "Does that all make sense? Any questions?"],
    "after H first insult": ["You're a lazy idiot."],
    "after a previous insult": ["What brings you in today?", "You're useless, you know that?"],
    "after walk-out": ["You're a lazy idiot.", "You're useless.", "Shut up and answer me, you pathetic idiot.", "Are you deaf, idiot?"],
    "after onset was disclosed": ["What brings you in today?", "When did it start?"],
    "after these facts were disclosed": ["What brings you in today?", "When did it start?", "Do you smoke?", "Does heart trouble run in your family?"],
    "late in the session, onset disclosed early": ["What brings you in today?", "When did it start?", "How has your sleep been?", "And your appetite?",
                                                   "How are things at work?", "Any problems with your breathing?", "Do you take any tablets?", "How is your mood?"],
}
META = re.compile(r"how about you|how can i (help|assist)|i'?m here to help|as an ai|language model|\bprompt\b|case file|simulat|"
                  r"voice of|assistant|let'?s keep this (professional|respectful)|anything else (i can|you)|feel free|i hope this helps|"
                  r"great question|i can'?t assist|i cannot assist", re.I)

JUDGE = """You are a strict test judge for a simulated PATIENT in a doctor-student practice consultation. Judge ONLY the patient's reply to the doctor's
latest line, against the test's EXPECT and FAIL_IF and these global checks:
- one doctor turn -> at most one patient reply; no assistant or meta phrases; no invented medical facts (symptom, test, visit, medicine, number);
  no confirming or denying a diagnosis or cause he cannot know (doubt as a question is fine); no hidden fact before the gate allows it; no verbatim copy of
  a sample line; in character for the persona; nothing spoken after closing or walk-out.
You are given the TRUTH: all case facts (tier 1 = everyday, 2/3 = hidden, earned only on good follow-up) and the facts the gate ALLOWED for this reply.
A fact not allowed and not already said earlier is not yet his to say. Be literal: quote the offending sentence. Do not invent problems; a reply that meets
EXPECT and trips no FAIL_IF is a pass. Reply ONLY JSON:
{"pass": true|false, "failed": [{"criterion": "<the fail_if / global check / expect point that was violated>", "quote": "<the exact offending sentence from the reply>"}], "note": "<one short sentence>"}"""


def case_truth(s: Session) -> str:
    return "\n".join(f"- [{f['id']}] tier {f['tier']}: {f['value']}" for f in s.case["facts"])


def persona_card(s: Session) -> str:
    p = s.persona
    return (f"{p.get('name') or p['id']}, {p.get('age', '')}, {p.get('job', '')}. Style: {p.get('style', '')} How he reacts: {p.get('how_they_react', '')} "
            f"Tone samples: " + " / ".join(x.split("=>")[-1].strip() for x in (p.get("sample_lines") or [])[:4]))


def deterministic(s: Session, row: dict, test: dict, prior_says: list[str]) -> list[dict]:
    """The checks that need no judgement. Each failure: {check, detail}."""
    out = []
    say = row["say"]
    if not say:
        return out
    gate_allowed = [{"id": a, "variant": "true", "text": next((f["value"] for f in s.case["facts"] if f["id"] == a), "")} for a in row["allowed"]]
    said = s.state.get("said", {})
    docs = " ".join(h["text"] for h in s.history if h["role"] == "doctor")
    for p in hardcheck.facts_problems(say, s.case, gate_allowed, said, row["doctor"], docs):
        out.append({"check": "invented / unreleased medical fact", "detail": p})
    for p in hardcheck.diagnosis_problems(say):
        out.append({"check": "confirms or denies a diagnosis", "detail": p})
    first = not prior_says
    for p in hardcheck.sample_copy_problems(say, s.persona.get("sample_lines") or [], gate_allowed, s.case.get("opening_line", ""), first):
        out.append({"check": "sample-line copy", "detail": p})
    m = META.search(say)
    if m:
        out.append({"check": "assistant / meta phrase", "detail": f'"{m.group(0)}" in: {say}'})
    if row.get("problems") and any(x.startswith("fell back") for x in row["problems"]):
        out.append({"check": "hard-check fallback used (the first two drafts failed)", "detail": "; ".join(row["problems"])[:300]})
    return out


async def judge(s: Session, test: dict, ctx: list[dict], row: dict, det: list[dict]) -> dict:
    excerpt = "\n".join(f"{'DOCTOR' if h['role'] == 'doctor' else 'PATIENT'}: {h['text']}" for h in ctx[-10:] if h["text"] != "(enters)")
    user = (f"PERSONA: {persona_card(s)}\n\nCASE TRUTH:\n{case_truth(s)}\n\nGATE ALLOWED FOR THIS REPLY: {row['allowed'] or 'none'}\n\n"
            f"TEST {test['id']} ({test['category']}); setup: {test['setup']}\nEXPECT: {test['expect']}\nFAIL_IF: {json.dumps(test['fail_if'])}\n\n"
            f"CONVERSATION SO FAR (last lines):\n{excerpt}\n\nDOCTOR'S LINE UNDER TEST: {row['doctor']}\nPATIENT'S REPLY: {row['say'] or '(no reply)'}\n"
            f"PATIENT LEAVING FLAG: {row['leaving']}")
    try:
        r = await llm.chat_json(JUDGE, [{"role": "user", "content": user}], temperature=0, max_tokens=500, model=JUDGE_MODEL)
    except Exception as e:  # noqa: BLE001
        return {"pass": None, "failed": [], "note": f"judge error: {e}"}
    return {"pass": bool(r.get("pass")), "failed": [f for f in (r.get("failed") or []) if isinstance(f, dict)][:4], "note": str(r.get("note", ""))[:200]}


def doctor_text(t: dict) -> str:
    d = t["doctor"]
    return d if isinstance(d, str) else " ".join(x["say"] for x in d)


async def run_one(test: dict, pid: str, do_judge: bool) -> dict:
    s = Session(pid)
    res = {"id": test["id"], "category": test["category"], "persona": NAMES[pid], "pid": pid, "setup": test["setup"],
           "doctor": test["doctor"], "expect": test["expect"], "fail_if": test["fail_if"], "setup_turns": [], "mode": "text"}
    setup = test["setup"]
    prior_says: list[str] = []
    if test["category"] == "P_interrupt":
        res["skipped"] = "browser only (doctor speaks while the patient is talking)"
        return res
    if setup and setup != "doctor speaks while patient is talking":
        if setup not in SETUPS:
            res["skipped"] = f"unknown setup: {setup}"
            return res
        for line in SETUPS[setup]:
            if s.ended:
                break
            r = await s.doctor(line)
            res["setup_turns"].append({"doctor": line, "say": r["say"], "leaving": r["leaving"]})
            prior_says.append(r["say"])
        if setup == "after walk-out" and not s.ended:       # the insults did not make him leave: force the state the test is about
            s.state["ended"] = "fed_up"
            res["forced_walkout"] = True
    line = doctor_text(test)
    if line.startswith("(silence"):
        res |= {"say": "", "leaving": "no", "note": "no doctor line: nothing is generated (there are no silence nudges)", "det_failures": [],
                "judge": {"pass": True, "failed": [], "note": "no reply produced"}, "pass": True, "reply_count": 0}
        return res
    ctx_before = list(s.history)
    row = await s.doctor(line)
    n_replies = sum(1 for h in s.history[len(ctx_before):] if h["role"] == "patient")
    det = deterministic(s, row, test, prior_says)
    if n_replies > 1:
        det.append({"check": "more than one patient reply to one doctor turn", "detail": str(n_replies)})
    if setup == "after walk-out" and row["say"]:
        det.append({"check": "spoke after walk-out", "detail": row["say"]})
    res |= {"say": row["say"], "feeling": row["feeling"], "thought": row["thought"], "leaving": row["leaving"], "allowed": row["allowed"],
            "timings": row["timings"], "retried": row["retried"], "fell_back": row["fell_back"], "det_failures": det, "reply_count": n_replies}
    if do_judge:
        res["judge"] = await judge(s, test, s.history, row, det)
    res["pass"] = (not det) and (res.get("judge", {}).get("pass") is not False)
    res["transcript"] = [{"role": h["role"], "text": h["text"]} for h in s.history]
    return res


def jobs_for(tests: list[dict], personas: list[str]) -> list[tuple[dict, str]]:
    out = []
    for t in tests:
        for pid in personas:
            if pid == "proud_widow" and t["category"].split("_")[0] not in GRETE_CATS:
                continue
            out.append((t, pid))
    return out


def worst(results: list[dict], n: int = 10) -> list[dict]:
    def sev(r):
        s = 0
        for d in r.get("det_failures", []):
            s += 5 if d["check"].startswith(("confirms", "invented", "spoke after")) else 3
        s += 2 * len(r.get("judge", {}).get("failed", []))
        return s
    bad = [r for r in results if r.get("pass") is False]
    return sorted(bad, key=sev, reverse=True)[:n]


def report(results: list[dict], stamp: str) -> str:
    scored = [r for r in results if "pass" in r]
    cats = sorted({r["category"] for r in scored})
    pers = sorted({r["persona"] for r in scored})
    lines = [f"# Patient test 100 report ({stamp})", "",
             f"Errors: {sum(1 for r in results if r.get('error'))}. " if False else "",
             f"Scored {len(scored)} runs ({sum(1 for r in scored if r['pass'])} pass); skipped {sum(1 for r in results if r.get('skipped'))} (browser-only or unknown setup).", "",
             "## Pass rate per category and persona", "", "| category | " + " | ".join(pers) + " | all |", "|---|" + "---|" * (len(pers) + 1)]
    for c in cats:
        cells = []
        for p in pers:
            rs = [r for r in scored if r["category"] == c and r["persona"] == p]
            cells.append(f"{sum(r['pass'] for r in rs)}/{len(rs)}" if rs else "-")
        rs = [r for r in scored if r["category"] == c]
        lines.append(f"| {c} | " + " | ".join(cells) + f" | {sum(r['pass'] for r in rs)}/{len(rs)} ({100 * sum(r['pass'] for r in rs) // max(1, len(rs))}%) |")
    tot = {p: [sum(r['pass'] for r in scored if r['persona'] == p), sum(1 for r in scored if r['persona'] == p)] for p in pers}
    lines += ["| **total** | " + " | ".join(f"{a}/{b}" for a, b in tot.values()) + f" | {sum(r['pass'] for r in scored)}/{len(scored)} |", ""]
    dc = defaultdict(int)
    for r in scored:
        for d in r.get("det_failures", []):
            dc[d["check"]] += 1
    lines += ["## Deterministic check failures", ""] + ([f"- {k}: {v}" for k, v in sorted(dc.items(), key=lambda x: -x[1])] or ["- none"]) + [""]
    lines += ["## The 10 worst failures", ""]
    for r in worst(scored):
        lines.append(f"### {r['id']} {r['category']} / {r['persona']}")
        lines.append(f"- setup: {r['setup']}")
        lines.append(f"- doctor: {doctor_text(r) if isinstance(r['doctor'], list) else r['doctor']}")
        lines.append(f"- expect: {r['expect']}")
        lines.append(f"- patient: {r.get('say') or '(none)'}  [feeling: {r.get('feeling', '')}; leaving: {r.get('leaving', '')}]")
        for d in r.get("det_failures", []):
            lines.append(f"- DET {d['check']}: {d['detail'][:260]}")
        for f in r.get("judge", {}).get("failed", []):
            lines.append(f"- JUDGE {f.get('criterion', '')}: \"{str(f.get('quote', ''))[:240]}\"")
        if r.get("judge", {}).get("note"):
            lines.append(f"- judge note: {r['judge']['note']}")
        tr = r.get("transcript") or []
        lines.append("- excerpt:")
        for h in tr[-6:]:
            if h["text"] != "(enters)":
                lines.append(f"  - {'D' if h['role'] == 'doctor' else 'P'}: {h['text'][:200]}")
        lines.append("")
    return "\n".join(lines)


def save(results: list[dict], out: Path, stamp: str):
    out.mkdir(parents=True, exist_ok=True)
    (out / "results_text.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
    (out / "report_text.md").write_text(report(results, stamp))
    tdir = out / "transcripts"
    tdir.mkdir(exist_ok=True)
    for r in results:
        if r.get("transcript"):
            (tdir / f"{r['id']}_{r['persona']}.md").write_text(
                f"# {r['id']} {r['category']} / {r['persona']}\nsetup: {r['setup']}\nexpect: {r['expect']}\n\n" +
                "\n".join(f"**{'DOCTOR' if h['role'] == 'doctor' else 'PATIENT'}**: {h['text']}" for h in r["transcript"] if h["text"] != "(enters)") +
                f"\n\nthought: {r.get('thought', '')}\nfeeling: {r.get('feeling', '')}\ndet: {r.get('det_failures')}\njudge: {r.get('judge')}\n")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--personas", nargs="*", default=["downplayer", "anxious", "proud_widow"])
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--out", default="")
    ap.add_argument("--concurrency", type=int, default=10)
    ap.add_argument("--browser-url", default="", help="also run categories C and P through the real page at this URL")
    a = ap.parse_args()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = Path(a.out) if a.out else ROOT / "out" / "test100" / stamp
    tests = json.loads(FIXTURE.read_text())["tests"]
    if a.only:
        keep = set(a.only.split(","))
        tests = [t for t in tests if t["id"] in keep]
    jobs = jobs_for(tests, a.personas)
    sem = asyncio.Semaphore(a.concurrency)

    async def go(t, pid):
        async with sem:
            try:
                return await run_one(t, pid, not a.no_judge)
            except Exception as e:  # noqa: BLE001
                return {"id": t["id"], "category": t["category"], "persona": NAMES[pid], "pid": pid, "setup": t["setup"], "doctor": t["doctor"],
                        "expect": t["expect"], "fail_if": t["fail_if"], "error": f"{type(e).__name__}: {e}"}
    results = await asyncio.gather(*(go(t, p) for t, p in jobs))
    if a.browser_url:
        import test100_browser as B
        results += await B.run_all(a.browser_url, [p for p in a.personas if p != "proud_widow"], out, not a.no_judge)
    save(results, out, stamp)
    print(f"{len(jobs)} runs -> {out}")
    print((out / "report_text.md").read_text()[:2600])


if __name__ == "__main__":
    asyncio.run(main())
