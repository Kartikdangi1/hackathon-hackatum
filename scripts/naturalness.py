"""Build the PriMock57 style reference, then score our session logs against it.

    python scripts/naturalness.py                 # build reference (if missing) + score all logs/*session*.json
    python scripts/naturalness.py logs/X.json     # score one log
    python scripts/naturalness.py --rebuild       # recompute the reference

Needs the PriMock57 transcripts (scripts/primock_gaps.py fetches them into logs/primock57/).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.primock_gaps import CACHE, fetch, intervals  # noqa: E402
from vip import naturalness  # noqa: E402

GAPS = ROOT / "docs" / "05-research" / "data" / "primock57_gaps.json"


def build() -> dict:
    if not list(CACHE.glob("*_patient.TextGrid")):
        fetch()
    turns = [t for p in sorted(CACHE.glob("*_patient.TextGrid")) for _, _, t in intervals(p)]
    ref = naturalness.reference_from(turns, json.loads(GAPS.read_text())["question"])
    naturalness.REF.write_text(json.dumps(ref, indent=1))
    return ref


def main(args: list[str]) -> None:
    ref = build() if "--rebuild" in args or not naturalness.REF.exists() else json.loads(naturalness.REF.read_text())
    print("reference:", json.dumps(ref))
    logs = [Path(a) for a in args if a.endswith(".json")] or sorted((ROOT / "logs").glob("*session*.json"))
    for p in logs:
        r = naturalness.score_log(p, ref)
        print(f"\n{r['log']}: naturalness {r.get('score')} / 100 over {r.get('turns')} patient turns")
        for k, v in (r.get("metrics") or {}).items():
            print(f"  {k:15} ours {v['ours']:>7}  real {v['real']}  -> {v['score']}")


if __name__ == "__main__":
    main(sys.argv[1:])
