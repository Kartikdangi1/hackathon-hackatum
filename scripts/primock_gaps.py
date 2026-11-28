"""Measure real patient response gaps in PriMock57 (57 mock GP consultations, CC BY 4.0).

    python scripts/primock_gaps.py            # fetches transcripts (~2 MB) into logs/primock57/

Gap = start of the patient's reply - end of the doctor's preceding utterance (negative = overlap).
Writes docs/05-research/data/primock57_gaps.json and prints P10/P25/P50/P75/P90 overall, for
questions vs statements, and for sensitive vs routine topics. Source: github.com/babylonhealth/primock57
(Papadopoulos Korfiatis et al., "PriMock57: A Dataset Of Primary Care Mock Consultations", ACL 2022).
"""

from __future__ import annotations

import json
import re
import statistics
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "logs" / "primock57"
OUT = ROOT / "docs" / "05-research" / "data" / "primock57_gaps.json"
RAW = "https://raw.githubusercontent.com/babylonhealth/primock57/main/transcripts/"
API = "https://api.github.com/repos/babylonhealth/primock57/contents/transcripts"
SENSITIVE = re.compile(r"smok|cigar|alcohol|drink|famil|father|mother|dad|mum|worr|concern|scared|"
                       r"sex|drug|weight|stress|mood|depress|anxi|cancer|die|death", re.I)


def fetch() -> list[Path]:
    CACHE.mkdir(parents=True, exist_ok=True)
    names = [f["name"] for f in json.load(urllib.request.urlopen(API)) if f["name"].endswith(".TextGrid")]
    paths = []
    for n in names:
        p = CACHE / n
        if not p.exists():
            p.write_bytes(urllib.request.urlopen(RAW + n).read())
        paths.append(p)
    return paths


def intervals(path: Path) -> list[tuple[float, float, str]]:
    """Non-empty (start, end, text) intervals of a Praat TextGrid."""
    text = path.read_text(encoding="utf-8", errors="replace")
    out = []
    for m in re.finditer(r'xmin = ([\d.]+)\s+xmax = ([\d.]+)\s+text = "(.*?)"\s*$', text, re.M | re.S):
        t = m.group(3).strip()
        if t and not re.fullmatch(r"[<\[(].*[>\])]", t):  # skip empty and pure noise tags
            out.append((float(m.group(1)), float(m.group(2)), t))
    return sorted(out)


def pct(xs: list[float]) -> dict:
    xs = sorted(xs)
    q = lambda p: round(xs[min(len(xs) - 1, int(p * len(xs)))] * 1000)  # noqa: E731
    return {"n": len(xs), "p10": q(.1), "p25": q(.25), "p50": q(.5), "p75": q(.75), "p90": q(.9),
            "mean": round(statistics.mean(xs) * 1000)}


def main() -> None:
    paths = fetch()
    groups: dict[str, list[float]] = {"all": [], "question": [], "statement": [], "sensitive": [], "routine": []}
    for d in sorted(p for p in paths if p.name.endswith("_doctor.TextGrid")):
        pt = d.with_name(d.name.replace("_doctor", "_patient"))
        if not pt.exists():
            continue
        doc, pat = intervals(d), intervals(pt)
        for i, (_, dend, dtext) in enumerate(doc):
            nxt_doc = doc[i + 1][0] if i + 1 < len(doc) else float("inf")
            # first patient utterance starting after (or overlapping by <1 s) the doctor's end,
            # before the doctor speaks again: that is the reply to this doctor turn
            reply = next((s for s, _, _ in pat if dend - 1.0 < s < nxt_doc), None)
            if reply is None:
                continue
            gap = reply - dend
            if not -1.0 < gap < 5.0:  # long silences are examinations / typing, not turn gaps
                continue
            groups["all"].append(gap)
            groups["question" if dtext.rstrip().endswith("?") else "statement"].append(gap)
            groups["sensitive" if SENSITIVE.search(dtext) else "routine"].append(gap)
    res = {k: pct(v) for k, v in groups.items() if v}
    res["source"] = "PriMock57 transcripts (CC BY 4.0), gaps in ms, doctor end -> patient start"
    OUT.write_text(json.dumps(res, indent=1))
    for k, v in res.items():
        print(k, v)


if __name__ == "__main__":
    main()
