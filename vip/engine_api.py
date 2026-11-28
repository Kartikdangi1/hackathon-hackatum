"""HTTP routes for the patient engine (mounted by vip/server.py). Kept separate from server.py so the
engine can evolve without touching the main app file.

  POST /api/mind/turn            live voice: THINK -> CHECK streamed (feeling early, then the checked "say")
  POST /api/engine/check         validate a spoken/written patient reply (deterministic)
  POST /api/engine/patient_turn  text mode: full loop (gate -> LLM -> validate -> retry/fallback -> ledger)
  GET  /api/engine/lint          case problems
"""

from __future__ import annotations

import json
import logging
import re
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from vip import access, avatar, bad_news, casting, companion, engine, fhir, hardcheck, llm, mind, prompts, validate

router = APIRouter()


def _case(case_id: str, patient: str = "") -> dict:
    """The case as this patient persona lives it (vip/casting.py): own name, age, family, pronouns."""
    try:
        return casting.case_for(case_id, patient) if patient else prompts.load_case(case_id)
    except FileNotFoundError as e:
        raise HTTPException(404, f"no case {case_id}") from e


class Check(BaseModel):
    case: str = "chest_pain"
    patient: str = ""
    question: str = ""
    reply: str
    allowed: list[dict] = []
    said: dict = {}


@router.post("/api/engine/check")
async def engine_check(c: Check) -> dict:
    return {"problems": validate.validate(c.reply, _case(c.case, c.patient), c.allowed, c.said, c.question)}


@router.get("/api/engine/lint")
async def engine_lint(case: str = "chest_pain") -> dict:
    return {"problems": engine.lint_case(_case(case))}


class TextTurn(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    history: list[dict] = []   # [{"role": "doctor"|"patient", "text": ...}]
    state: dict = {}
    visit: str = "fresh"       # "results" = breaking-bad-news visit, "companion" = spouse in the room, or a memory visit
    doctor: str = "student"    # whose memory (vip/memory.py) for a returning patient


def _prep(t: TextTurn):
    t.history = [{"role": h.get("role", "doctor"), "text": h.get("text") or ""} for h in t.history]
    case = _case(t.case, t.patient)
    if t.visit == "results":
        case = bad_news.cast(case, t.patient)
    try:
        persona = prompts.persona("patients", t.patient)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    return case, persona


def _memory_block(t: TextTurn, case: dict) -> str:
    """A returning patient remembers the doctor (vip/memory.py): part of what the thinking pass is told."""
    if t.visit in ("results", "companion", "fresh"):
        return ""
    from vip import memory
    return memory.block(memory.resolve(t.visit, t.case, t.patient, t.doctor), case)[0]


def _avatar(t: TextTurn, st: dict, question: str, fin: dict) -> dict:
    return avatar.build_avatar_state(
        t.case, t.patient,
        state={"trust": st["trust"], "trust_vector": (t.state or {}).get("trust_vector"), "phase": "speaking", "turn": st["turn"]},
        question=question, fact_ids=[a["id"] for a in fin.get("allowed", [])],
        bluffing=any(a["variant"] == "minimised" for a in fin.get("allowed", [])),
        emotion="frustrated" if fin.get("leaving") == "fed_up" else None)


@router.post("/api/engine/patient_turn")
async def engine_patient_turn(t: TextTurn) -> dict:
    """One doctor turn -> at most one patient reply: gate -> ONE thinking pass -> two hard checks (vip/mind.py)."""
    case, persona = _prep(t)
    if not t.history:
        return {"speech": case["opening_line"], "fact_ids": [], "state": t.state, "problems": [], "ms": 0,
                "closing": False, "ended": "", "thought": "", "feeling": ""}
    t0 = time.perf_counter()
    fin = await mind.reply(case, t.patient, persona, t.history, t.state, t.visit, case_id=t.case, memory_block=_memory_block(t, case))
    st = fin["state"] or {}
    question = next((h["text"] for h in reversed(t.history) if h["role"] == "doctor"), "")
    out = {"speech": fin["say"], "thought": fin["thought"], "feeling": fin["feeling"], "leaving": fin["leaving"],
           "ended": fin.get("ended", ""), "closing": fin["leaving"] == "satisfied",
           "exit_action": "walkout" if fin["leaving"] == "fed_up" else None, "exit_line": fin["say"] if fin["leaving"] == "fed_up" else "",
           "fact_ids": [a["id"] for a in fin.get("allowed", [])], "state": st, "problems": fin.get("problems", []),
           "first_draft_problems": fin.get("first_draft_problems", []), "retried": fin.get("retried", False),
           "allowed": fin.get("allowed", []), "withheld": fin.get("withheld", []), "proximity": fin.get("proximity", ""),
           "trust": st.get("trust"), "trust_delta": fin.get("trust_delta", 0), "why": fin.get("why", []),
           "timings": fin.get("timings", {}), "ms": round((time.perf_counter() - t0) * 1000)}
    if fin["say"] and st:
        out["avatar"] = _avatar(t, st, question, fin)
    return out


class SpeakReq(BaseModel):
    patient: str = "downplayer"
    text: str
    token: str
    feeling: str = ""


@router.post("/api/speak")
async def speak(r: SpeakReq) -> StreamingResponse:
    """THE patient's voice: pure TTS of a line the hard checks passed (signed by vip/mind.py). No conversational model is
    involved, so it cannot produce words that are not in `text`; an unsigned or altered line is refused."""
    if not mind.verify(r.text, r.token):
        raise HTTPException(403, "this line did not pass the checks")
    try:
        p = prompts.persona("patients", r.patient)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    feeling = re.sub(r"[^\w ,.'-]", "", r.feeling)[:80]
    delivery = (p.get("tts_instructions", "") + (f" Right now he feels: {feeling}. Let it colour the voice: angry or offended = clipped, "
                "sharper; scared or shocked = quieter, slower, a catch; relieved = softer, a breath out; unsure = hesitant; "
                "embarrassed = low and quick." if feeling else "")).strip()

    async def gen():
        async for chunk in llm.tts_stream(r.text, p["voice"], delivery):
            yield chunk
    return StreamingResponse(gen(), media_type="application/octet-stream", headers={"Cache-Control": "no-store", "X-Audio": "pcm16-24000-mono"})


@router.post("/api/mind/turn")
async def mind_turn(t: TextTurn) -> StreamingResponse:
    """Streamed THINK -> CHECK for the voice client: events {"type": "thinking"} at once, {"type": "feeling"} as soon as
    it exists, then {"type": "final"} with the CHECKED "say" (nothing is spoken before that)."""
    case, persona = _prep(t)
    question = next((h["text"] for h in reversed(t.history) if h["role"] == "doctor"), "")

    async def events():
        t0 = time.perf_counter()
        async for ev in mind.run_turn(case, t.patient, persona, t.history, t.state, t.visit, case_id=t.case,
                                      memory_block=_memory_block(t, case)):
            ev["at_ms"] = round((time.perf_counter() - t0) * 1000)
            if ev["type"] == "final" and ev.get("say") and ev.get("state"):
                ev["avatar"] = _avatar(t, ev["state"], question, ev)
                ev["closing"] = ev["leaving"] == "satisfied"
            yield "data: " + json.dumps(ev, ensure_ascii=False) + "\n\n"
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


class NewsScore(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    history: list[dict] = []


@router.post("/api/bad_news/score")
async def bad_news_score(r: NewsScore) -> dict:
    """SPIKES debrief for a results visit (breaking bad news), with evidence quotes per step."""
    return await bad_news.score(_case(r.case, r.patient), r.history)


@router.get("/api/bad_news/{case_id}")
def bad_news_brief(case_id: str) -> dict:
    """Teacher/student brief for a results visit: what the tests showed and the plan (the student's script)."""
    return {"case": case_id, **bad_news.result_for(case_id), "spikes": [
        {"key": k, "name": n, "rubric": d} for k, n, d in bad_news.SPIKES]}


class HistoryExport(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    facts: list[str] = []          # fact ids the student elicited
    said: dict = {}                # optional engine ledger: fact id -> "true" | "minimised"
    student_diagnosis: str = ""
    doctor_name: str = "Student Doctor"


@router.post("/api/fhir/history")
def fhir_history(r: HistoryExport) -> dict:
    """The elicited history as an HL7 FHIR R4 document Bundle (vip/fhir.py)."""
    return fhir.bundle(_case(r.case, r.patient), r.facts, r.said, r.student_diagnosis, r.doctor_name)


class CertifyReq(BaseModel):
    patient: str = ""              # persona to play the case ("" = one cast on it, or a fresh constructor persona)
    doctors: list[str] = []        # bot doctor styles (vip/certify.py DOCTORS); [] = the default five
    turns: int = 8


@router.post("/api/cases/{case_id}/certify")
async def certify_case(case_id: str, r: CertifyReq) -> dict:
    """Start a certification run: bot doctors interview the case, a judge checks it (poll /api/certify/{id})."""
    from vip import certify
    try:
        return certify.start(case_id, r.patient, r.doctors, r.turns)
    except (KeyError, FileNotFoundError) as e:
        raise HTTPException(404, f"unknown case: {case_id}") from e


@router.get("/api/certify/{job_id}")
def certify_status(job_id: str) -> dict:
    from vip import certify
    job = certify.JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "unknown certification job")
    return certify.public(job)


@router.get("/api/cases/{case_id}/certificate")
def case_certificate(case_id: str) -> dict:
    """The latest certificate of a case, and whether it still matches the case's current sealed hash."""
    from vip import certify, post_visit
    cert = certify.latest_certificate(case_id)
    if not cert:
        return {"case": case_id, "certified": False}
    try:
        current = post_visit.sealed_case_hash(prompts.load_case(case_id))
    except (KeyError, FileNotFoundError):
        current = None
    return {"case": case_id, "certified": True, "status": cert.get("verdict", {}).get("status"),
            "stale": current is not None and current != cert.get("case_hash"), "finished": cert.get("finished"),
            "verdict": cert.get("verdict"), "doctors": cert.get("doctors"), "spent": cert.get("spent")}


@router.post("/api/cases/from_fhir")
async def case_from_fhir(bundle: dict) -> dict:
    """Patient twin: a FHIR R4 Bundle in, a de-identified draft case ledger out (review, save, certify)."""
    from vip import twin
    try:
        return await twin.from_fhir(bundle)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


class ScribeReq(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    history: list[dict] = []
    facts: list[str] = []          # elicited fact ids (client); used when no engine ledger is given
    said: dict = {}                # engine ledger: fact id -> "true" | "minimised"


@router.post("/api/scribe/check")
async def scribe_check(r: ScribeReq) -> dict:
    """AI-scribe check: extract a structured history from the talk, grade it against VIP ground truth."""
    from vip import scribe
    disclosed = dict(r.said) or {fid: "true" for fid in r.facts}
    return await scribe.check(_case(r.case, r.patient), r.history, disclosed)


class OsceReq(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    history: list[dict] = []
    facts: list[str] = []
    leaks: list[str] = []
    walked_out: bool = False
    minutes: float | None = None


@router.post("/api/osce/mark")
async def osce_mark(r: OsceReq) -> dict:
    """OSCE examiner sheet: Calgary-Cambridge process marks + history content coverage + pass/borderline/fail."""
    from vip import osce
    return await osce.mark(_case(r.case, r.patient), r.history, r.facts, r.leaks, r.walked_out, r.minutes)


@router.get("/api/engine/ground_truth")
def ground_truth(request: Request, case: str = "chest_pain", patient: str = "downplayer", visit: str = "fresh") -> dict:
    """The case as this persona plays it (identity, every fact, results-visit news): for auditing a transcript.
    Teacher only: it holds every hidden value."""
    access.require_teacher(request)
    c = _case(case, patient)
    out = {"identity": c["identity"], "opening_line": c["opening_line"], "hidden_diagnosis": c.get("true_condition_hidden"),
           "facts": [{k: f.get(k) for k in ("id", "tier", "topic", "value", "minimised", "cover")} for f in c["facts"]],
           "medical_record": c.get("medical_record")}
    if visit == "results":
        out["results_news"] = bad_news.result_for(c.get("id", ""))
    if visit == "companion":
        out["companion"] = companion.who(c)
    return out
