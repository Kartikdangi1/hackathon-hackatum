"""Naturalness score: how close our patient's speech is to real patients in PriMock57.

Reference (computed once by scripts/naturalness.py from the PriMock57 patient transcripts, CC BY 4.0;
saved to docs/05-research/data/primock57_style.json) vs one of our session logs (logs/*.json).

Metrics per patient turn, each compared with the real distribution:
  words_per_turn   real patients answer short; long monologues expose a bot
  filler_rate      uh/um/hmm per 100 words (real speech ~6)
  filler_opener    share of turns that START with a filler (a fixed "uh..." opener is a pattern)
  short_turns      share of turns of <= 3 words ("Yeah.", "No, never.")
  gap_ms           reply gap, from the latency panel (PriMock57: median 517 ms after a question)
Each metric scores 0..1 (1 = matches the real median within its spread); total = mean x 100.
"""

from __future__ import annotations

from functools import lru_cache
import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF = ROOT / "docs" / "05-research" / "data" / "primock57_style.json"
FILLERS = {"uh", "um", "uhm", "umm", "er", "erm", "hmm", "hm", "mm", "mhm", "ah", "eh"}
_TAG_RE = re.compile(r"<[^>]+>")
_WORD_RE = re.compile(r"[a-z']+")


@lru_cache(maxsize=1)
def _ref() -> dict:
    return json.loads(REF.read_text(encoding="utf-8"))


def clean(text: str) -> str:
    return _TAG_RE.sub(" ", text or "")          # PriMock tags like <UNSURE>, <UNIN/>


def turn_stats(turns: list[str]) -> dict:
    """Per-turn style numbers for a list of patient utterances."""
    wpt, fill, words, openers, short = [], 0, 0, 0, 0
    for t in turns:
        w = _WORD_RE.findall(clean(t).lower())
        if not w:
            continue
        wpt.append(len(w))
        words += len(w)
        fill += sum(x in FILLERS for x in w)
        openers += w[0] in FILLERS
        short += len(w) <= 3
    n = len(wpt)
    return {"n": n, "words_per_turn": wpt, "filler_rate": 100 * fill / words if words else 0.0,
            "filler_opener": openers / n if n else 0.0, "short_turns": short / n if n else 0.0}


def _q(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else 0.0


def reference_from(turns: list[str], gaps_ms: dict) -> dict:
    s = turn_stats(turns)
    w = s["words_per_turn"]
    return {"source": "PriMock57 patient transcripts (CC BY 4.0)", "turns": s["n"],
            "words_per_turn": {"p25": _q(w, .25), "p50": _q(w, .5), "p75": _q(w, .75)},
            "filler_rate": round(s["filler_rate"], 2), "filler_opener": round(s["filler_opener"], 3),
            "short_turns": round(s["short_turns"], 3),
            "gap_ms": {k: gaps_ms[k] for k in ("p25", "p50", "p75")}}


def _closeness(ours: float, ref: float, spread: float) -> float:
    return round(max(0.0, 1.0 - abs(ours - ref) / spread), 3) if spread > 0 else 0.0


def score(patient_turns: list[str], latencies_ms: list[float], ref: dict | None = None) -> dict:
    ref = ref or _ref()
    s = turn_stats(patient_turns)
    if not s["n"]:
        return {"score": None, "reason": "no patient turns"}
    w = ref["words_per_turn"]
    g = ref["gap_ms"]
    m = {
        "words_per_turn": (statistics.median(s["words_per_turn"]), w["p50"], max(1, w["p75"] - w["p25"])),
        "filler_rate": (s["filler_rate"], ref["filler_rate"], ref["filler_rate"]),
        "filler_opener": (s["filler_opener"], ref["filler_opener"], max(0.1, ref["filler_opener"])),
        "short_turns": (s["short_turns"], ref["short_turns"], max(0.1, ref["short_turns"])),
    }
    if latencies_ms:
        m["gap_ms"] = (statistics.median(latencies_ms), g["p50"], max(1, g["p75"] - g["p25"]))
    parts = {k: {"ours": round(o, 2), "real": r, "score": _closeness(o, r, sp)} for k, (o, r, sp) in m.items()}
    total = round(100 * statistics.mean(p["score"] for p in parts.values()))
    return {"score": total, "turns": s["n"], "metrics": parts}


def score_log(path: Path, ref: dict | None = None) -> dict:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    turns = [h["text"] for h in d.get("history", []) if h.get("role") == "patient"][1:]  # skip opening line
    lat = [x["ms"] for x in d.get("latencies", []) if isinstance(x, dict) and "ms" in x]
    return {"log": Path(path).name, **score(turns, lat, ref)}
