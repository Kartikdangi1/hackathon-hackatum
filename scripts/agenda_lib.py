"""In-process patient session for the agenda tests: the same engine loop the browser uses
(/api/engine/patient_turn + /api/engine/mind in parallel), no HTTP server needed.

    s = Session("downplayer"); await s.start(); await s.doctor("What brings you in?")
"""

from __future__ import annotations

import asyncio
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

from vip import engine_api, prompts, roster  # noqa: E402

try:                                   # the baseline (origin/main) has no agenda layer: the same harness runs on it
    from vip import agenda  # noqa: E402
except ImportError:
    agenda = None
HAVE_AGENDA = agenda is not None and hasattr(engine_api, "MindReq")
roster.register()
PERSONAS = {"downplayer": "Thomas", "anxious": "Walter", "proud_widow": "Grete"}


class Session:
    def __init__(self, patient: str, visit: str = "fresh", trust: float | None = None):
        self.patient = patient
        self.persona = prompts.persona("patients", patient)
        self.case = self.persona.get("case", "chest_pain")
        self.visit = visit
        self.history: list[dict] = []
        self.state: dict = {} if trust is None else {"trust": trust}
        self.rows: list[dict] = []
        self.ended = ""                       # "closing" | "giving_up" | "walkout" | ""
        self.earned: set[str] = set()         # fact ids the gate allowed in their true wording

    async def start(self) -> str:
        t = engine_api.TextTurn(case=self.case, patient=self.patient, history=[], state=self.state, visit=self.visit)
        out = await engine_api.engine_patient_turn(t)
        self.history = [{"role": "doctor", "text": "(enters)"}, {"role": "patient", "text": out["speech"]}]
        return out["speech"]

    async def doctor(self, line: str) -> dict:
        """One doctor turn: reply and mind step in parallel (as in the browser)."""
        self.history.append({"role": "doctor", "text": line})
        t0 = time.perf_counter()
        hist = [dict(h) for h in self.history]
        reply_t = asyncio.ensure_future(self._timed(engine_api.engine_patient_turn(engine_api.TextTurn(
            case=self.case, patient=self.patient, history=hist, state=self.state, visit=self.visit))))
        if HAVE_AGENDA:
            mind_t = asyncio.ensure_future(self._timed(engine_api.engine_mind(engine_api.MindReq(
                case=self.case, patient=self.patient, history=hist, state=self.state))))
        else:
            async def _none():
                return {"agenda": {"needs": {}, "accepted": False, "doubt": 0, "dx": "", "stage": "", "done": "", "feeling": "",
                                   "plan": [], "teach": {}, "curve": [], "w": {}}, "follow_up": None}
            mind_t = asyncio.ensure_future(self._timed(_none()))
        (out, reply_ms), (m, mind_ms) = await asyncio.gather(reply_t, mind_t)
        self.history.append({"role": "patient", "text": out["speech"]})
        was_closing = out.get("closing")
        self.state = {**out["state"], "agenda": m["agenda"]} if HAVE_AGENDA else dict(out["state"])
        self.earned |= {a["id"] for a in out.get("allowed", []) if a.get("variant") == "true"}   # what the GATE released
        row = {"doctor": line, "patient": out["speech"], "reply_ms": reply_ms, "mind_ms": mind_ms, "problems": out["problems"],
               "needs": dict(m["agenda"]["needs"]), "accepted": m["agenda"]["accepted"], "doubt": m["agenda"]["doubt"],
               "dx": m["agenda"]["dx"], "stage": m["agenda"]["stage"], "done": m["agenda"]["done"],
               "feeling": m["agenda"]["feeling"], "follow_up": m["follow_up"], "trust": out["state"]["trust"],
               "exit": out.get("exit_action"), "total_ms": round((time.perf_counter() - t0) * 1000)}
        self.rows.append(row)
        if out.get("exit_action") == "walkout":
            self.ended = "walkout"
        fu = m["follow_up"]
        if was_closing:                                   # his reply to this turn already was the goodbye
            self.ended = "giving_up" if m["agenda"]["done"] == "giving up" else "closing"
        if fu:
            if fu.get("speech"):
                self.history.append({"role": "patient", "text": fu["speech"]})
            # a silent goodbye (the reply was already one) ends the visit only if the reply was not a question
            if fu["kind"] in ("closing", "giving_up") and (fu.get("speech") or "?" not in out["speech"]):
                self.ended = fu["kind"]
        return row

    @staticmethod
    async def _timed(coro):
        t = time.perf_counter()
        r = await coro
        return r, round((time.perf_counter() - t) * 1000)

    @property
    def agenda(self) -> dict:
        return self.state.get("agenda") or (agenda.new_state(self.persona) if HAVE_AGENDA else {})

    def outcome(self) -> dict:
        return agenda.outcome(self.agenda, self.state.get("trust")) if HAVE_AGENDA else {}


def pctl(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))] if xs else 0.0
