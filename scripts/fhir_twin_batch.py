"""Real-world FHIR records -> patient twins -> certified practice patients, in one run.

    python scripts/fhir_twin_batch.py logs/fhir_samples/*.json      # server at localhost:8000 (VIP_URL)

For each FHIR R4 Bundle (e.g. Synthea synthetic patients): POST /api/cases/from_fhir (de-identified draft),
lint, POST /api/cases (save; persisted under logs/custom/), POST /api/cases/{id}/certify (5 bot doctors + judge),
poll until done. Writes logs/fhir_samples/report.json and prints one line per patient. This is the teacher
pipeline Avelios would run on records from its own hospital OS.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path

URL = os.environ.get("VIP_URL", "http://localhost:8000")
ROOT = Path(__file__).resolve().parent.parent


def call(method: str, path: str, body: dict | None = None, timeout: int = 180) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(URL + path, data=data, method=method, headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def one(path: str) -> dict:
    bundle = json.loads(Path(path).read_text(encoding="utf-8"))
    t0 = time.time()
    twin = call("POST", "/api/cases/from_fhir", bundle)
    case = twin["case"]
    saved = call("POST", "/api/cases", case)
    case = saved["case"]
    job = call("POST", f"/api/cases/{case['id']}/certify", {"turns": 8})
    while job["status"] == "running":
        time.sleep(3)
        job = call("GET", f"/api/certify/{job['id']}")
    v = job.get("verdict", {})
    return {"file": Path(path).name, "case": case["id"], "title": case["title"], "persona": job.get("patient"),
            "patient": f"{case['identity']['name']}, {case['identity']['age']} {case['identity']['sex']}",
            "hidden_dx": case.get("true_condition_hidden"), "facts": len(case["facts"]),
            "tiers": [sum(1 for f in case["facts"] if f["tier"] == t) for t in (1, 2, 3)],
            "lint": saved.get("lint", []), "status": job["status"], "verdict": v.get("status"),
            "totals": v.get("totals"), "trust": v.get("trust_by_doctor"), "fails": v.get("fails"),
            "warnings": v.get("warnings"), "spent": job.get("spent"), "seconds": round(time.time() - t0),
            "error": job.get("error")}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    files = sys.argv[1:] or sorted(str(p) for p in (ROOT / "logs" / "fhir_samples").glob("patient_*.json"))
    rows = []
    for f in files:
        try:
            r = one(f)
        except Exception as e:  # noqa: BLE001 - one bad record must not stop the batch
            r = {"file": Path(f).name, "status": "error", "error": repr(e)}
        rows.append(r)
        t = r.get("totals") or {}
        print(f"{r['file']}: {r.get('verdict') or r['status']:5} | {r.get('patient', '')} | dx: {str(r.get('hidden_dx'))[:45]} "
              f"| facts {r.get('facts')} {r.get('tiers')} | contra {t.get('contradictions')} inv {t.get('invented')} "
              f"fd {t.get('false_denials')} id {t.get('identity_breaks')} | ${r.get('spent')} {r.get('seconds')}s"
              + (f" | ERROR {r['error']}" if r.get("error") else ""), flush=True)
    out = ROOT / "logs" / "fhir_samples" / "report.json"
    merged = {r["file"]: r for r in (json.loads(out.read_text(encoding="utf-8")) if out.exists() else [])}
    merged.update({r["file"]: r for r in rows})            # a partial re-run updates its rows only
    rows = [merged[k] for k in sorted(merged)]
    out.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    ok = sum(1 for r in rows if r.get("verdict") in ("pass", "warn"))
    print(f"{ok}/{len(rows)} certified (pass or warn); report: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
