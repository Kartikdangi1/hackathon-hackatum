"""FastAPI app: serves the web client and the patient/doctor APIs.

    uvicorn vip.server:app --reload --port 8000

Modes
* Live voice: the browser asks /api/realtime/session for an ephemeral key and talks to the realtime
  model over WebRTC (no audio passes through this server, which keeps latency low).
* Auto / text: /api/patient_turn and /api/doctor_turn return one turn as JSON; /api/tts speaks it.
Every session can be saved with /api/log for the evaluation harness.
"""

from __future__ import annotations

import difflib
import json
import re
import time
from uuid import uuid4
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from vip import llm, memory, prompts
from vip.realtime_config import TUNING, turn_detection

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"
app = FastAPI(title="VIP – Virtual Interview Patient")
app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")


class Turn(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    doctor: str = "thorough"
    history: list[dict] = []  # [{"role": "doctor"|"patient", "text": "..."}]


class Speak(BaseModel):
    text: str
    kind: str = "patients"  # "patients" | "doctors"
    persona: str = "downplayer"


class Tag(BaseModel):
    case: str = "chest_pain"
    text: str


class Live(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    silence_ms: int | None = None      # overrides vip/realtime_config.py (server_vad only)
    eagerness: str | None = None       # semantic VAD: low | medium | high | auto
    vad: str | None = None             # semantic_vad | server_vad


ASSISTANT_PHRASES = re.compile(r"(i.m here to help|let.s keep this|respectful|how can i help|let.s focus|how may i assist|"
                               r"what do you need to ask me|what would you like to know|as an ai|language model|anything else\?|is there anything else|sure[.,]? anything else)", re.I)


class Said(BaseModel):
    session_id: str
    text: str


class Ask(BaseModel):
    session_id: str
    question: str


MEMORY: dict[str, memory.PatientMemory] = {}   # live sessions (in-memory, demo only)
MEMORY_TOOL = {"type": "function", "name": TUNING["tool_name"],
               "description": ("Look up what you remember and are willing to say about the doctor's question. "
                               "Call it for every question or remark about your health, history, habits, family, "
                               "medicines, worries or feelings. Pass the doctor's words as heard, not a paraphrase."),
               "parameters": {"type": "object", "properties": {"question": {"type": "string",
                              "description": "The doctor's words, as close as you heard them"}},
                              "required": ["question"]}}


def _messages(history: list[dict], me: str) -> list[dict]:
    """Map the shared transcript to chat roles from the point of view of ``me``."""
    return [{"role": "assistant" if h["role"] == me else "user", "content": h["text"]}
            for h in history]


def _persona(kind: str, pid: str) -> dict:
    try:
        return prompts.persona(kind, pid)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/api/config")
def config() -> dict:
    p = prompts.personas()
    case = prompts.load_case()
    text = llm.text_cfg()
    return {"fake": llm.text_fake(),            # text turns are offline stubs
            "openai_voice": not llm.fake(),     # False -> browser speech recognition + synthesis
            "text_provider": text["provider"], "text_model": text["model"],
            "case": {"id": case["id"], "title": case["title"],
                     "facts": [{k: f[k] for k in ("id", "tier", "topic")} for f in case["facts"]]},
            "patients": [{k: x[k] for k in ("id", "label")} for x in p["patients"]],
            "doctors": [{k: x[k] for k in ("id", "label")} for x in p["doctors"]]}


@app.post("/api/patient_turn")
async def patient_turn(t: Turn) -> dict:
    case, p = prompts.load_case(t.case), _persona("patients", t.patient)
    if not t.history:
        return {"speech": case["opening_line"], "fact_ids": [], "ms": 0}
    system = prompts.patient_instructions(case, p) + "\n\n" + prompts.TEXT_TURN_FORMAT
    t0 = time.perf_counter()
    out = await llm.chat_json(system, _messages(t.history, "patient"))
    known = {f["id"] for f in case["facts"]}
    out["fact_ids"] = [f for f in out.get("fact_ids", []) if f in known]
    out["ms"] = round((time.perf_counter() - t0) * 1000)
    return out


@app.post("/api/doctor_turn")
async def doctor_turn(t: Turn) -> dict:
    case, d = prompts.load_case(t.case), _persona("doctors", t.doctor)
    system = prompts.doctor_instructions(case, d) + '\nReply ONLY with JSON: {"speech": "..."}'
    t0 = time.perf_counter()
    msgs = _messages(t.history, "doctor") or [{"role": "user", "content": "(The patient sits down.)"}]
    out = await llm.chat_json(system, msgs)
    return {"speech": out.get("speech", ""), "ms": round((time.perf_counter() - t0) * 1000)}


@app.post("/api/tts")
async def tts(s: Speak) -> Response:
    p = _persona(s.kind, s.persona)
    audio = await llm.tts(s.text, p["voice"], p["tts_instructions"])
    return Response(audio, media_type="audio/mpeg")


@app.post("/api/tag_facts")
async def tag_facts(t: Tag) -> dict:
    """Which case facts does this patient utterance disclose? Runs after the audio, off the hot path."""
    case = prompts.load_case(t.case)
    facts = "\n".join(f'[{f["id"]}] {f["value"]}' for f in case["facts"])
    system = ("You label a simulated patient's utterance. Return the ids of the facts below that the "
              "utterance discloses or confirms, including minimised versions. Facts:\n" + facts +
              '\nReply ONLY with JSON: {"fact_ids": [...]}')
    out = await llm.chat_json(system, [{"role": "user", "content": t.text}], temperature=0, max_tokens=100)
    known = {f["id"] for f in case["facts"]}
    return {"fact_ids": [f for f in out.get("fact_ids", []) if f in known]}


@app.post("/api/realtime/session")
async def realtime_session(lv: Live) -> dict:
    over = {k: v for k, v in (("vad", lv.vad), ("semantic", {"eagerness": lv.eagerness} if lv.eagerness else None),
                              ("server", TUNING["server"] | ({"silence_duration_ms": lv.silence_ms} if lv.silence_ms else {})))
            if v}
    try:
        case, spec, init = memory.load(lv.case, lv.patient)
    except FileNotFoundError as e:
        raise HTTPException(404, f"unknown case or patient: {lv.case}/{lv.patient}") from e
    mem = memory.PatientMemory(case, spec, init)   # every live session starts fully fresh
    sid = uuid4().hex
    MEMORY.clear()                                  # one live consultation at a time (demo)
    MEMORY[sid] = mem
    secret = await llm.realtime_secret(
        prompts.persona_realtime_instructions(spec, init, "baseline"), spec["voice"]["name"],
        turn_detection(over), tools=[MEMORY_TOOL], speed=spec["voice"]["speed"],
        noise_reduction=TUNING["noise_reduction"], transcription=TUNING["transcription"])
    clip = ROOT / "web" / "static" / f"exit_{lv.patient}.wav"
    return {"secret": secret, "model": llm.REALTIME_MODEL, "opening_line": mem.opening(), "exit_line": spec["exit_line"],
            "exit_audio": f"/static/static/exit_{lv.patient}.wav" if clip.exists() else None, "session_id": sid}


@app.post("/api/patient/memory")
async def patient_memory(a: Ask) -> dict:
    """The Realtime tool call: which facts may the patient say, and in what mood? One small tone call at most."""
    mem = MEMORY.get(a.session_id)
    if mem is None:
        raise HTTPException(404, "unknown session")
    before = (memory.band(mem.rapport), mem.mood_name)
    tone = mem.tone_for(a.question)    # instant; any LLM tone check runs in the background
    output = mem.tool_output(a.question, tone=tone)
    now = ("left" if mem.left else mem.mood_name)
    res = {"output": output, "band": memory.band(mem.rapport), "mood": now, "rapport": mem.rapport, "tone": tone,
           "facts": sorted(mem.disclosed), "left": mem.left, "reason": mem.leave_reason, "untooled": len(mem.untooled)}
    if not mem.left and (memory.band(mem.rapport), mem.mood_name) != before:
        # mood or rapport moved: push new behaviour and delivery into the live session
        res["instructions"] = prompts.persona_realtime_instructions(mem.spec, mem.init, res["band"], mem.mood_name, mem.opened)
        res["speed"] = mem.spec["voice"]["speed"]
    return res


@app.post("/api/patient/heard")
def patient_heard(a: Said) -> dict:
    """Every final doctor transcript. Runs the mood machine whether or not the model calls the memory tool, so the
    server alone decides a walk-out. Returns fresh instructions at once when mood or rapport moved."""
    mem = MEMORY.get(a.session_id)
    if mem is None:
        raise HTTPException(404, "unknown session")
    before = (memory.band(mem.rapport), mem.mood_name)
    res = mem.hear(a.text)
    res["mood"] = "left" if mem.left else mem.mood_name
    if not mem.left and (memory.band(mem.rapport), mem.mood_name) != before:
        res["instructions"] = prompts.persona_realtime_instructions(mem.spec, mem.init, memory.band(mem.rapport), mem.mood_name, mem.opened)
        res["speed"] = mem.spec["voice"]["speed"]
    return res


@app.post("/api/patient/said")
def patient_said(a: Said) -> dict:
    """The browser reports each finished patient utterance: the opening line is spent after the first, and a
    verbatim repeat is flagged."""
    mem = MEMORY.get(a.session_id)
    if mem is None:
        raise HTTPException(404, "unknown session")
    norm = lambda t: " ".join(re.findall(r"[a-z0-9]+", t.lower()))
    repeat = any(len(norm(a.text)) > 15 and difflib.SequenceMatcher(None, norm(a.text), norm(u)).ratio() > 0.9
                 for u in mem.utterances)
    mem.utterances.append(a.text)
    mem.mark_spoken(a.text)
    mem.note_patient_utterance(a.text)
    res = {"repeat": repeat}
    bad = ASSISTANT_PHRASES.search(a.text)
    if bad:     # an assistant-style line is a critical failure of the simulation: log it where the session log can find it
        mem.critical.append({"phrase": bad.group(0), "text": a.text[:200]})
        print(f"[CRITICAL assistant phrase] {bad.group(0)!r} in {a.text[:100]!r}", flush=True)
        LOGS.mkdir(exist_ok=True)
        with (LOGS / "critical.jsonl").open("a") as f:
            f.write(json.dumps({"time": time.strftime("%Y%m%d-%H%M%S"), "session": a.session_id, "persona": mem.spec["id"],
                                "phrase": bad.group(0), "text": a.text[:200]}) + "\n")
        res["critical"] = bad.group(0)
    if not mem.opened:
        mem.opened = True
        res["instructions"] = prompts.persona_realtime_instructions(mem.spec, mem.init, memory.band(mem.rapport),
                                                                    "calm" if mem.mood_name == "calm" else mem.mood_name, True)
        res["speed"] = mem.spec["voice"]["speed"]
    return res


@app.post("/api/log")
def log(session: dict) -> dict:
    LOGS.mkdir(exist_ok=True)
    path = LOGS / f"{time.strftime('%Y%m%d-%H%M%S')}-{session.get('mode', 'x')}.json"
    path.write_text(json.dumps(session, indent=1))
    return {"saved": path.name}
