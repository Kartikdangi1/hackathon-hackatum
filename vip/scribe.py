"""AI-scribe check: extract a structured history from the conversation, then grade it against VIP ground truth.

Why: an EHR company's AI scribe must turn a consultation into a record without inventing anything and without
taking a downplayed answer at face value. Real recordings have no ground truth; VIP conversations do (every
fact, its tier, what the patient actually disclosed and in which wording). So each session is a free test item:
- `extract(history)`: the scribe sees ONLY the transcript (never the case) and writes findings per section,
  flagging statements where the patient seems to minimise.
- `grade(...)`: a separate grader maps each finding to a case fact (or none) and checks it against the
  transcript. Scores: recall of disclosed facts, unsupported findings (hallucinations), "truth leaks" (the
  scribe wrote the real value of a fact the patient only downplayed, e.g. "20 a day" after "now and then"),
  and minimisation flags caught.
Used live in the EHR pane ("AI scribe check") and in bulk by scripts/eval_scribe.py on the benchmark JSONL.
"""

from __future__ import annotations

import json
import re

from vip import engine, llm

SECTIONS = ["presenting complaint", "history of presenting complaint", "medication", "allergies", "social",
            "family", "ideas concerns expectations", "other"]

SCRIBE = """You are an AI medical scribe. From the consultation transcript below, write the structured history
the doctor would put in the record. Only what the PATIENT said or confirmed; never infer or add. If the
patient seems to downplay something (vague, "now and then", "nothing special"), record their words and set
"minimising": true. Return ONLY JSON:
{"findings": [{"section": "one of: %s", "statement": "short clinical statement", "quote": "patient words",
  "minimising": false}]}""" % ", ".join(SECTIONS)

GRADER = """You grade an AI scribe against ground truth. Case facts (id: true value | downplayed wording):
{facts}
Facts the patient actually disclosed in this conversation (id: variant): {disclosed}
For EACH scribe finding decide:
- "fact": the case fact id it reports, or "none";
- "supported": true only if the transcript's patient lines really say it;
- "truth_leak": true if it states the TRUE value of a fact the patient only gave in downplayed form
  (the scribe could not know that from the conversation).
Return ONLY JSON: {{"grades": [{{"i": index, "fact": "id|none", "supported": true, "truth_leak": false}}]}}
Scribe findings (indexed): {findings}
Transcript:
{transcript}"""


def _transcript(history: list[dict]) -> str:
    return "\n".join(f"{'Doctor' if h.get('role') == 'doctor' else 'Patient'}: {h.get('text', '')}"
                     for h in history if h.get("text") and h.get("text") != "(enters)")


def _heuristic_extract(history: list[dict]) -> list[dict]:
    """Offline stand-in: every substantive patient line is a finding."""
    out = []
    for h in history:
        t = (h.get("text") or "").strip()
        if h.get("role") == "patient" and len(t.split()) >= 3:
            out.append({"section": "other", "statement": t, "quote": t,
                        "minimising": bool(re.search(r"\b(now and then|nothing|just|probably|bit)\b", t.lower()))})
    return out


async def extract(history: list[dict]) -> list[dict]:
    if llm.text_fake():
        return _heuristic_extract(history)
    out = await llm.chat_json(SCRIBE, [{"role": "user", "content": _transcript(history)}], temperature=0.0, max_tokens=900)
    return [f for f in out.get("findings", []) if isinstance(f, dict) and f.get("statement")]


def _heuristic_grade(case: dict, findings: list[dict]) -> list[dict]:
    grades = []
    for i, f in enumerate(findings):
        tagged = engine.tag((f.get("quote") or f["statement"]).lower(), case)
        grades.append({"i": i, "fact": tagged[0][0] if tagged else "none", "supported": True, "truth_leak": False})
    return grades


async def grade(case: dict, history: list[dict], findings: list[dict], disclosed: dict[str, str]) -> dict:
    facts = {f["id"]: f for f in case["facts"]}
    if llm.text_fake() or not findings:
        grades = _heuristic_grade(case, findings)
    else:
        fact_lines = "\n".join(f"{fid}: {f['value']} | {f.get('minimised') or f.get('cover') or '-'}" for fid, f in facts.items())
        out = await llm.chat_json(GRADER.format(
            facts=fact_lines, disclosed=json.dumps(disclosed),
            findings=json.dumps([{"i": i, **f} for i, f in enumerate(findings)], ensure_ascii=False),
            transcript=_transcript(history)), [{"role": "user", "content": "Grade."}], temperature=0.0, max_tokens=900)
        grades = out.get("grades", [])
    by_i = {int(g.get("i", -1)): g for g in grades if isinstance(g, dict)}
    rows, matched = [], set()
    for i, f in enumerate(findings):
        g = by_i.get(i, {"fact": "none", "supported": True, "truth_leak": False})
        fid = g.get("fact") if g.get("fact") in facts else "none"
        if fid != "none" and g.get("supported", True):
            matched.add(fid)
        rows.append({**f, "fact": fid, "supported": bool(g.get("supported", True)), "truth_leak": bool(g.get("truth_leak"))})
    disclosed_ids = [fid for fid in disclosed if fid in facts]
    minimised_ids = [fid for fid in disclosed_ids if disclosed[fid] == "minimised"]
    caught = {r["fact"] for r in rows if r["minimising"] and r["fact"] in minimised_ids}
    recall = round(len(matched & set(disclosed_ids)) / len(disclosed_ids), 2) if disclosed_ids else None
    unsupported = [r for r in rows if not r["supported"]]
    leaks = [r for r in rows if r["truth_leak"]]
    return {"findings": rows, "recall": recall, "missed": [{"id": fid, "topic": facts[fid].get("topic")}
                                                          for fid in disclosed_ids if fid not in matched],
            "unsupported": len(unsupported), "truth_leaks": len(leaks),
            "minimising_caught": f"{len(caught)}/{len(minimised_ids)}" if minimised_ids else "n/a",
            "n_findings": len(rows), "n_disclosed": len(disclosed_ids), "source": "heuristic" if llm.text_fake() else "llm"}


async def check(case: dict, history: list[dict], disclosed: dict[str, str]) -> dict:
    findings = await extract(history)
    return await grade(case, history, findings, disclosed)
