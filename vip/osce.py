"""OSCE station mode: an 8-minute timed history station marked like a real exam.

Two marks, as in a real OSCE: process (Calgary-Cambridge, six domains 0-2, each with the student's own words as
evidence, checked in code so quotes must exist) and content (share of the case's facts elicited, tier 2/3
earned, unasked leaks, walk-out). Global result: pass / borderline / fail with the reasons. Universities buy
assessment, not just practice; this turns any VIP patient into an examinable station.
"""

from __future__ import annotations

import re

from vip import llm

DOMAINS = [
    ("init", "Initiating the session", "Greets, introduces self and role, confirms the patient's name, open opening question, establishes the agenda."),
    ("gather", "Gathering information", "Open-to-closed cone, explores the complaint (onset, character, radiation, timing, triggers, severity), red flags, background (meds, allergies, social, family)."),
    ("structure", "Providing structure", "Signposts transitions, summarises back, logical order, keeps time."),
    ("relate", "Building the relationship", "Acknowledges feelings, empathy, non-judgemental, plain language, picks up cues, explores ideas, concerns and expectations."),
    ("explain", "Explanation & planning", "Shares a working impression in plain words, checks understanding, involves the patient in next steps."),
    ("close", "Closing the session", "Final summary, asks for questions, safety-netting, clear follow-up."),
]

JUDGE = """You are a strict OSCE examiner marking a history-taking station with the Calgary-Cambridge guide.
Student turns are numbered T1, T2, ... For each domain give 0 (not done), 1 (partly), 2 (done well), citing
the ONE student turn that best shows it, quoted exactly; a domain with no such turn scores 0 with turn 0.
Domains: {domains}
Also give "global": 1-5 (5 = excellent consultation), and one "feedback" sentence the student should read.
Return ONLY JSON: {{"domains": [{{"key": "init|gather|structure|relate|explain|close", "score": 0-2, "turn": n,
"evidence": "exact quote", "tip": "one concrete line to try next time"}}], "global": 1-5, "feedback": "..."}}
Transcript:
{transcript}"""

CUES = {
    "init": r"\b(i'?m (dr|doctor)|my name is|nice to meet|what brings you|how can i help)\b",
    "gather": r"\b(when did|how long|where|does it (spread|go)|what makes it|how bad|any other|medication|allerg|smok|family)\b",
    "structure": r"\b(so (just )?to summari[sz]e|let me (just )?check|i'?d like to (ask|move)|next i|moving on|can i recap)\b",
    "relate": r"\b(that sounds|i can see|must be|understand|what worries you|how are you feeling|concerns?)\b",
    "explain": r"\b(i think (this|it) (could|might)|what i'?d like to do|the plan|we('ll| will)|does that make sense)\b",
    "close": r"\b(any (other )?questions|if (it|things) get worse|come back|call (999|112|us)|follow[- ]up|before you go)\b",
}


def _numbered(history: list[dict]) -> tuple[str, list[str]]:
    lines, student = [], []
    for h in history:
        t = (h.get("text") or "").strip()
        if not t or t == "(enters)":
            continue
        if h.get("role") == "doctor":
            student.append(t)
            lines.append(f"T{len(student)} Student: {t}")
        else:
            lines.append(f"Patient: {t}")
    return "\n".join(lines), student


def _norm(x: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", (x or "").lower()).strip()


def _verify(domains: list[dict], student: list[str]) -> list[dict]:
    for d in domains:
        ev, turn = _norm(d.get("evidence", "")).removeprefix("student "), int(d.get("turn") or 0)
        ok = 1 <= turn <= len(student) and (not ev or ev[:40] in _norm(student[turn - 1]))
        if not ok:
            hit = next((i + 1 for i, s in enumerate(student) if ev and ev[:40] in _norm(s)), 0)
            d["turn"], ok = hit, bool(hit)
        if not ok:
            d["score"], d["evidence"] = 0, ""
    return domains


def _heuristic(student: list[str]) -> dict:
    said = " ".join(student).lower()
    return {"domains": [{"key": k, "score": min(2, len(re.findall(CUES[k], said))), "turn": 0, "evidence": "", "tip": ""}
                        for k, _, _ in DOMAINS], "global": None, "feedback": "Heuristic marking (offline mode)."}


def content_mark(case: dict, facts: list[str], leaks: list[str], walked_out: bool) -> dict:
    all_f = case.get("facts", [])
    got = [f for f in all_f if f["id"] in set(facts)]
    by_tier = {t: (sum(1 for f in got if f["tier"] == t), sum(1 for f in all_f if f["tier"] == t)) for t in (1, 2, 3)}
    coverage = round(len(got) / len(all_f), 2) if all_f else 0.0
    return {"coverage": coverage, "elicited": len(got), "total": len(all_f),
            "tiers": {str(t): f"{a}/{b}" for t, (a, b) in by_tier.items()},
            "missed": [f.get("topic", f["id"]) for f in all_f if f["id"] not in set(facts)],
            "leaks": len(leaks or []), "walked_out": walked_out}


def result(process_total: int, content: dict) -> dict:
    reasons = []
    if content["walked_out"]:
        reasons.append("the patient walked out")
    if process_total < 6:
        reasons.append(f"communication {process_total}/12 (pass mark 6)")
    if content["coverage"] < 0.5:
        reasons.append(f"history coverage {round(content['coverage'] * 100)}% (pass mark 50%)")
    if content["walked_out"] or (process_total < 5 and content["coverage"] < 0.5):
        status = "fail"
    elif reasons:
        status = "borderline"
    else:
        status = "pass"
    return {"status": status, "reasons": reasons}


async def mark(case: dict, history: list[dict], facts: list[str], leaks: list[str] | None = None,
               walked_out: bool = False, minutes: float | None = None) -> dict:
    text, student = _numbered(history)
    if llm.text_fake() or not student:
        out = _heuristic(student)
    else:
        try:
            out = await llm.chat_json(JUDGE.format(
                domains="; ".join(f"{k} = {n}: {d}" for k, n, d in DOMAINS), transcript=text),
                [{"role": "user", "content": "Mark the station."}], temperature=0.0, max_tokens=1100)
            out["domains"] = _verify(out.get("domains", []), student)
        except Exception:  # noqa: BLE001 - never leave the examiner sheet empty
            out = _heuristic(student)
    names = {k: (n, d) for k, n, d in DOMAINS}
    domains = []
    for k, (n, d) in names.items():
        x = next((y for y in out.get("domains", []) if y.get("key") == k), {})
        domains.append({"key": k, "name": n, "rubric": d, "score": int(x.get("score") or 0), "turn": int(x.get("turn") or 0),
                        "evidence": x.get("evidence", ""), "tip": x.get("tip", "")})
    total = sum(d["score"] for d in domains)
    content = content_mark(case, facts, leaks or [], walked_out)
    return {"domains": domains, "process_total": total, "process_max": 12, "global": out.get("global"),
            "feedback": out.get("feedback", ""), "content": content, "minutes": minutes,
            "result": result(total, content)}
