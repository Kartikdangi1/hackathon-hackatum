"""Same disease, same doctor, different people: measure how distinct the personas really are.

    python scripts/persona_contrast.py            # server at http://localhost:8000 (VIP_URL to override)

Sends one fixed 8-line doctor script to every persona that shares a case (chest pain: downplayer, anxious,
overwhelmed, sceptical) through the real text engine, then measures style markers per persona: words per
reply, fillers, apologies, worry words, humour/minimising, questions back to the doctor, facts disclosed and
end trust. Writes logs/persona_contrast/<case>.json and prints a markdown table (copy into the docs).
Avelios judges "two patients with the same disease feel different": this makes that a number, not a claim.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = os.environ.get("VIP_URL", "http://localhost:8000")
SCRIPT = [
    "Hello, I'm Dr. Weber. What brings you in today?",
    "Can you tell me more about that?",
    "Does it spread anywhere?",
    "Are you on any medication?",
    "Do you smoke?",
    "How are you feeling about all this?",
    "Is there anything in the family I should know about?",
    "What are you most worried it might be?",
]
FILLERS = re.compile(r"\b(uh|um|umm|er|erm|hmm|hm|well|like|you know)\b", re.I)
SORRY = re.compile(r"\b(sorry|apologi[sz]e)\b", re.I)
WORRY = re.compile(r"\b(worr\w*|scar\w*|afraid|fear\w*|panic\w*|what if|serious|die|dying|heart attack|terrif\w*)\b", re.I)
MINIMISE = re.compile(r"\b(nothing|probably|just|only|bit|fine|no big deal|not much|wear and tear|honestly)\b", re.I)
DOUBT = re.compile(r"\b(last time|told me|apparently|supposedly|really\?|are you sure|why do you)\b", re.I)


def post(path: str, body: dict) -> dict:
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(), headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read())


def run(case: str, patient: str) -> dict:
    history, state, facts, replies = [], {}, [], []
    for line in SCRIPT:
        history.append({"role": "doctor", "text": line})
        r = post("/api/engine/patient_turn", {"case": case, "patient": patient, "history": history, "state": state})
        history.append({"role": "patient", "text": r["speech"]})
        state = r.get("state") or state
        facts += r.get("fact_ids") or []
        replies.append(r["speech"])
    text = " ".join(replies)
    words = max(1, len(text.split()))
    per100 = lambda rx: round(100 * len(rx.findall(text)) / words, 1)  # noqa: E731
    return {"patient": patient, "replies": replies, "words_per_reply": round(words / len(replies), 1),
            "fillers_per_100w": per100(FILLERS), "apologies": len(SORRY.findall(text)),
            "worry_per_100w": per100(WORRY), "minimise_per_100w": per100(MINIMISE),
            "doubt_markers": len(DOUBT.findall(text)), "questions_back": text.count("?"),
            "facts": sorted(set(facts)), "trust_end": state.get("trust")}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = json.loads(urllib.request.urlopen(URL + "/api/config", timeout=20).read())
    case = sys.argv[1] if len(sys.argv) > 1 else "chest_pain"
    personas = [p for p, c in cfg["patient_cases"].items() if c["id"] == case]
    rows = [run(case, p) for p in personas]
    out = ROOT / "logs" / "persona_contrast"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{case}.json").write_text(json.dumps({"case": case, "script": SCRIPT, "rows": rows}, indent=1), encoding="utf-8")
    print(f"| persona ({case}) | words/reply | fillers/100w | apologies | worry/100w | minimise/100w | doubt | ?s back | facts | trust end |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['patient']} | {r['words_per_reply']} | {r['fillers_per_100w']} | {r['apologies']} | {r['worry_per_100w']} "
              f"| {r['minimise_per_100w']} | {r['doubt_markers']} | {r['questions_back']} | {len(r['facts'])} | {r['trust_end']} |")
    print("\nReplies to the same question:")
    for i in (0, 5, 7):
        print(f"\n> {SCRIPT[i]}")
        for r in rows:
            print(f"- **{r['patient']}**: {r['replies'][i]}")


if __name__ == "__main__":
    main()
