"""One doctor turn against the real text patient engine, for agent-driven stress tests (e.g. Haiku doctors).

    python scripts/agent_turn.py <run_id> <patient> "<doctor line>"     # first call starts the run
    python scripts/agent_turn.py <run_id> --show                        # print the conversation so far
    VIP_VISIT=results python scripts/agent_turn.py ...                  # first call: breaking-bad-news visit
    python scripts/agent_turn.py <run_id> --spikes                      # SPIKES score of a results visit
    python scripts/agent_turn.py <run_id> --facts                       # ground truth (audit AFTER the talk)

Every call autosaves the whole conversation (with per-turn engine metadata and latency) to
logs/haiku_stress/<run_id>.json, so no run is lost. Server: http://localhost:8000 (override with VIP_URL).
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "logs" / "haiku_stress"
URL = os.environ.get("VIP_URL", "http://localhost:8000")


def post(path: str, body: dict) -> dict:
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(), headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")   # Windows consoles printed apostrophes as U+FFFD
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    run_id = "".join(c for c in sys.argv[1] if c.isalnum() or c in "-_")[:60]
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{run_id}.json"
    run = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    if sys.argv[2] == "--facts":       # ground truth, for checking the transcript AFTER the conversation
        q = urllib.parse.urlencode({"case": run["case"], "patient": run["patient"], "visit": run.get("visit", "fresh")})
        print(json.dumps(json.loads(urllib.request.urlopen(f"{URL}/api/engine/ground_truth?{q}", timeout=20).read()),
                         indent=1, ensure_ascii=False))
        return
    if sys.argv[2] == "--spikes":
        print(json.dumps(post("/api/bad_news/score", {"case": run["case"], "patient": run["patient"],
                                                      "history": run["history"]}), indent=1))
        return
    if sys.argv[2] == "--show":
        for h in (run or {}).get("history", []):
            print(f"{h['role'].upper()}: {h['text']}")
        return
    if run is None:
        if len(sys.argv) < 4:
            sys.exit("first call needs: <run_id> <patient> \"<doctor line>\"")
        cfg = json.loads(urllib.request.urlopen(URL + "/api/config", timeout=20).read())
        patient = sys.argv[2]
        case = cfg["patient_cases"][patient]["id"] if patient in cfg["patient_cases"] else "chest_pain"
        run = {"run_id": run_id, "patient": patient, "case": case, "visit": os.environ.get("VIP_VISIT", "fresh"),
               "history": [], "state": {}, "turns": []}
        line = sys.argv[3]
    else:
        line = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == run["patient"] else sys.argv[2]
    run["history"].append({"role": "doctor", "text": line})
    t0 = time.perf_counter()
    try:
        r = post("/api/engine/patient_turn", {"case": run["case"], "patient": run["patient"],
                                              "history": run["history"], "state": run["state"],
                                              "visit": run.get("visit", "fresh")})
    except Exception as e:  # keep the run file even when the server fails
        run["turns"].append({"doctor": line, "error": repr(e)})
        path.write_text(json.dumps(run, indent=1), encoding="utf-8")
        sys.exit(f"SERVER ERROR: {e!r}")
    ms = round((time.perf_counter() - t0) * 1000)
    speech = r.get("speech", "")
    run["history"].append({"role": "patient", "text": speech})
    run["state"] = r.get("state") or run["state"]
    run["turns"].append({"doctor": line, "patient": speech, "ms": ms, "fact_ids": r.get("fact_ids"),
                         "problems": r.get("problems"), "withheld": [w.get("id") if isinstance(w, dict) else w for w in r.get("withheld") or []],
                         "trust": r.get("trust"), "mood": r.get("mood"), "why": r.get("why"),
                         "exit_action": r.get("exit_action"), "proximity": r.get("proximity")})
    path.write_text(json.dumps(run, indent=1), encoding="utf-8")
    print(f"PATIENT: {speech}")
    print(f"[meta] {ms} ms | facts={r.get('fact_ids')} | trust={r.get('trust')} | mood={r.get('mood')} "
          f"| problems={r.get('problems')} | exit={r.get('exit_action')}")


if __name__ == "__main__":
    main()
