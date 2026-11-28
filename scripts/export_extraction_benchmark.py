"""Export VIP conversations as a labeled benchmark for patient-history extraction (AI scribe) models.

    python scripts/export_extraction_benchmark.py            # -> logs/benchmark/history_extraction.jsonl

Every VIP conversation comes with ground truth no real recording has: the full case (every fact, its tier,
its true and downplayed wording) and, per turn, which fact the patient actually disclosed. That makes each
session a free, privacy-safe test item for a model that turns a doctor-patient talk into a structured
history: score it on recall of disclosed facts, on NOT recording facts that were never said, and on
flagging downplayed answers ("now and then" is not "20 a day"). Sources: agent runs (logs/haiku_stress),
stress rounds (logs/stress/round*/), and saved sessions (logs/*session*.json, logs/*live*.json).
"""

from __future__ import annotations

import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vip import casting  # noqa: E402


def _case(case_id: str, patient: str) -> dict | None:
    try:
        return casting.case_for(case_id, patient)
    except Exception:  # noqa: BLE001 - a log may name a case that no longer exists
        return None


def item(source: str, case_id: str, patient: str, history: list[dict], disclosed: dict[str, str]) -> dict | None:
    case = _case(case_id, patient)
    if not case or not history:
        return None
    facts = {f["id"]: f for f in case["facts"]}
    return {
        "id": source, "case": case_id, "patient": patient,
        "transcript": [{"speaker": "doctor" if h.get("role") == "doctor" else "patient", "text": h.get("text", "")}
                       for h in history if h.get("text") and h.get("text") != "(enters)"],
        "ground_truth": {
            "disclosed": [{"id": fid, "topic": facts[fid].get("topic"), "variant": v,
                           "true_value": facts[fid]["value"],
                           "patient_words": facts[fid].get("minimised") if v == "minimised" else None}
                          for fid, v in disclosed.items() if fid in facts],
            "not_disclosed": [{"id": fid, "topic": f.get("topic")} for fid, f in facts.items() if fid not in disclosed],
        },
    }


def main() -> None:
    out_rows = []
    for f in sorted(glob.glob(str(ROOT / "logs" / "haiku_stress" / "*.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        said = (d.get("state") or {}).get("said") or {}
        if not said:
            said = {fid: "true" for t in d.get("turns", []) for fid in (t.get("fact_ids") or [])}
        row = item(f"agent:{Path(f).stem}", d.get("case", ""), d.get("patient", ""), d.get("history", []), said)
        if row:
            out_rows.append(row)
    for f in sorted(glob.glob(str(ROOT / "logs" / "stress" / "round*" / "*.json"))):
        if f.endswith("summary.json"):
            continue
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        r = d.get("row") or {}
        said = (d.get("state") or {}).get("said") or {}
        row = item(f"stress:{Path(f).parent.name}/{Path(f).stem}", r.get("case") or d.get("case", ""),
                   r.get("patient") or d.get("patient", ""), d.get("history", []), said)
        if row:
            out_rows.append(row)
    for f in sorted(glob.glob(str(ROOT / "logs" / "*session*.json")) + glob.glob(str(ROOT / "logs" / "*live*.json"))):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        said = {fid: "true" for fid in d.get("facts", [])}
        row = item(f"session:{Path(f).stem}", d.get("case") or "chest_pain", d.get("patient") or "downplayer",
                   d.get("history", []), said)
        if row:
            out_rows.append(row)
    dest = ROOT / "logs" / "benchmark"
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "history_extraction.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out_rows), encoding="utf-8")
    turns = sum(len(r["transcript"]) for r in out_rows)
    facts = sum(len(r["ground_truth"]["disclosed"]) for r in out_rows)
    print(f"{len(out_rows)} conversations, {turns} turns, {facts} labeled disclosures -> {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
