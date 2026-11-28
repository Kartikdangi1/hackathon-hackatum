"""In-process session on the one-mind engine (vip/mind.py): the same call the browser's voice path makes."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
env = ROOT / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="):
            os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')

from vip import casting, mind, prompts, roster  # noqa: E402

roster.register()
PERSONAS = {"downplayer": "Thomas", "anxious": "Walter", "proud_widow": "Grete"}


def pctl(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))] if xs else 0.0


class Session:
    def __init__(self, patient: str, model: str | None = None, trust: float | None = None):
        self.patient, self.model = patient, model
        self.persona = prompts.persona("patients", patient)
        self.case_id = self.persona.get("case", "chest_pain")
        self.case = casting.case_for(self.case_id, patient)
        self.history = [{"role": "doctor", "text": "(enters)"}, {"role": "patient", "text": self.case["opening_line"]}]
        self.state: dict = {} if trust is None else {"trust": trust}
        self.rows: list[dict] = []

    @property
    def ended(self) -> str:
        return self.state.get("ended", "")

    async def doctor(self, line: str) -> dict:
        self.history.append({"role": "doctor", "text": line})
        t0 = time.perf_counter()
        fin = await mind.reply(self.case, self.patient, self.persona, self.history, self.state, case_id=self.case_id, model=self.model)
        self.state = fin["state"] or self.state
        if fin["say"]:
            self.history.append({"role": "patient", "text": fin["say"]})
        row = {"doctor": line, "say": fin["say"], "feeling": fin["feeling"], "thought": fin["thought"], "leaving": fin["leaving"],
               "problems": fin["problems"], "first_draft_problems": fin.get("first_draft_problems", []),
               "retried": fin.get("retried"), "fell_back": fin.get("fell_back"), "timings": fin["timings"],
               "ms": round((time.perf_counter() - t0) * 1000), "allowed": [a["id"] for a in fin.get("allowed", [])]}
        self.rows.append(row)
        return row
