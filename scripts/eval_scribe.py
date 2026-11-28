"""Score an AI scribe on the VIP history-extraction benchmark (scripts/export_extraction_benchmark.py).

    docker exec vip python scripts/eval_scribe.py [--n 12]

For each conversation the scribe (vip/scribe.py, gpt-4.1-mini by default) writes the record from the transcript
alone; the grader compares it with the ground truth. Prints recall, invented findings, truth leaks (the real
value of a fact the patient only downplayed) and minimisation flags caught, then writes
logs/benchmark/scribe_eval.json. This is the evaluation an AI-scribe team needs and cannot get from real
recordings: there, nobody knows what the patient was hiding.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from vip import casting, scribe  # noqa: E402


async def main(n: int) -> None:
    path = ROOT / "logs" / "benchmark" / "history_extraction.jsonl"
    items = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    items = [i for i in items if i["ground_truth"]["disclosed"]][:n]
    sem = asyncio.Semaphore(4)

    async def one(it: dict) -> dict:
        async with sem:
            case = casting.case_for(it["case"], it["patient"])
            history = [{"role": "doctor" if t["speaker"] == "doctor" else "patient", "text": t["text"]} for t in it["transcript"]]
            disclosed = {d["id"]: d["variant"] for d in it["ground_truth"]["disclosed"]}
            r = await scribe.check(case, history, disclosed)
            return {"id": it["id"], **{k: r[k] for k in ("recall", "unsupported", "truth_leaks", "minimising_caught",
                                                          "n_findings", "n_disclosed")}}

    rows = await asyncio.gather(*(one(i) for i in items))
    rec = [r["recall"] for r in rows if r["recall"] is not None]
    caught = [tuple(map(int, r["minimising_caught"].split("/"))) for r in rows if r["minimising_caught"] != "n/a"]
    summary = {"conversations": len(rows), "mean_recall": round(sum(rec) / len(rec), 3) if rec else None,
               "findings": sum(r["n_findings"] for r in rows), "invented": sum(r["unsupported"] for r in rows),
               "truth_leaks": sum(r["truth_leaks"] for r in rows),
               "downplays_flagged": f"{sum(c for c, _ in caught)}/{sum(t for _, t in caught)}"}
    out = ROOT / "logs" / "benchmark" / "scribe_eval.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=12)
    asyncio.run(main(ap.parse_args().n))
