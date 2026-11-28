"""FastAPI app: serves the web client and the patient/doctor APIs.

    uvicorn vip.server:app --reload --port 8000

Modes
* Live voice: the browser asks /api/realtime/session for an ephemeral key and talks to the realtime
  model over WebRTC (no audio passes through this server, which keeps latency low).
* Auto / text: /api/patient_turn and /api/doctor_turn return one turn as JSON; /api/tts speaks it.
Every session can be saved with /api/log for the evaluation harness.
"""

from __future__ import annotations

import json
import time
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from vip import delivery, inner_life, llm, memory, prompts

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
    question: str = ""  # the doctor's last utterance; lets the tagger spot facts nobody asked for


# Extra rules for live voice only (Person A). The realtime model hears raw audio, so fillers,
# noise and half sentences reach it as turns; first live test (2026-11-28) showed it volunteering
# the chest tightness after a bare "um".
VOICE_RULES = """

VOICE CONVERSATION RULES
- If what you hear is only a filler, a noise, a cough or an unfinished sentence ("um", "so...",
  "and"), do not give any facts: say at most "Mm?" or "Sorry?" and wait.
- After your opening line, never bring up a symptom or fact the doctor has not asked about.
- One fact per answer. If asked something broad ("anything else?"), give one small thing, not a list.
- Sound like a real person speaking: short, with natural pauses; never read out lists."""

# How a real patient talks (live voice). {delivery} = the persona's voice notes. Openers, pauses,
# pitch and length vary per reply via a temporary "DELIVERY FOR THIS REPLY ONLY" note planned by
# vip/delivery.py, so no fixed rhythm (e.g. always "uh..." first) becomes a pattern.
HUMAN_DELIVERY = """

HOW YOU SPEAK (you are a real person, a bit uneasy about being at the doctor's)
- Before most replies you get a note "DELIVERY FOR THIS REPLY ONLY". Follow it exactly for that reply
  (how to open, pace, pitch, what to stress, how long), then forget it. Never mention it.
- Without a note: vary how you start; often just answer.
- Never sound like you are reading; real speech has small imperfections.
- Voice and delivery: {delivery}"""


class Live(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    # Defaults tuned after the first real test (2026-11-28): semantic VAD on "auto" waited seconds
    # before answering, and noise/echo triggered replies nobody asked for.
    vad: str = "server_vad"     # server_vad (silence, predictable) | semantic_vad
    silence_ms: int = 550       # server_vad: silence that ends your turn
    auto_respond: bool = False  # False: the browser decides when to reply (drops noise/fillers, waits
                                # on unfinished sentences); True: the server replies to every turn
    threshold: float = 0.6      # server_vad: 0..1, higher ignores more background noise and echo
    eagerness: str = "high"     # semantic_vad: low | medium | high | auto
    noise: str = "near_field"   # mic noise reduction: near_field (headset) | far_field (laptop) | off
    visit: str = "fresh"        # fresh | remembered | good | bad (teacher difficulty, vip/memory.py)
    doctor: str = "student"     # whose memory: the student's name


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
            "patient_name": case["identity"]["name"].split()[0],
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
    facts = "\n".join(f'[{f["id"]}] ({f["topic"]}) {f["value"]}' for f in case["facts"])
    system = ("You label a simulated patient's utterance. Return the ids of the facts below whose "
              "CONTENT the utterance states or confirms (minimised versions count). Be strict: "
              "mentioning a person, a feeling or a reason for coming is not a fact unless it matches "
              "a fact's content. Also return `unasked`: the subset of those ids whose TOPIC the doctor's "
              "question did not ask about, in any wording (all of them if there was no real question, e.g. "
              "only 'um'). Open questions count for their topic: 'How do you feel about this?' or 'What "
              "worries you?' ask about ideas/concerns/expectations; 'Anything else?' asks about symptoms. "
              "Facts:\n" + facts +
              '\nReply ONLY with JSON: {"fact_ids": [...], "unasked": [...]}')
    msg = f"Doctor's question: {t.question or '(none)'}\nPatient's utterance: {t.text}"
    out = await llm.chat_json(system, [{"role": "user", "content": msg}], temperature=0, max_tokens=100)
    known = {f["id"] for f in case["facts"]}
    ids = [f for f in out.get("fact_ids", []) if f in known]
    tier = {f["id"]: f["tier"] for f in case["facts"]}
    # A leak = a hidden (tier 2/3) fact given without being asked.
    leaks = [f for f in out.get("unasked", []) if f in ids and tier[f] >= 2]
    return {"fact_ids": ids, "leaks": leaks}


@app.post("/api/realtime/session")
async def realtime_session(lv: Live) -> dict:
    case, p = prompts.load_case(lv.case), _persona("patients", lv.patient)
    if lv.vad == "none":
        vad = None  # push-to-talk: the browser commits the audio when Space is released
    elif lv.vad == "server_vad":
        vad = {"type": "server_vad", "threshold": min(max(lv.threshold, 0.0), 1.0),
               "silence_duration_ms": lv.silence_ms, "prefix_padding_ms": 300}
    else:
        vad = {"type": "semantic_vad", "eagerness": lv.eagerness}
    # With auto_respond off the browser also handles barge-in (duck, then cancel only on real words).
    if vad:
        vad |= {"create_response": lv.auto_respond, "interrupt_response": lv.auto_respond}
    noise = lv.noise if lv.noise in ("near_field", "far_field") else None
    mem = memory.resolve(lv.visit, lv.case, lv.patient, lv.doctor)
    mem_block, trust_start = memory.block(mem, case)
    instructions = (prompts.patient_instructions(case, p) + VOICE_RULES + mem_block
                    + inner_life.block(lv.case, lv.patient)
                    + HUMAN_DELIVERY.format(delivery=p.get("tts_instructions", "")))
    secret = await llm.realtime_secret(instructions, p["voice"], vad, noise)
    return {"secret": secret, "model": llm.REALTIME_MODEL, "opening_line": case["opening_line"],
            "transcribe_prompt": llm.TRANSCRIBE_PROMPT,  # the client drops transcripts that echo it
            "visit": lv.visit if (mem or lv.visit == "fresh") else "fresh",  # "remembered" w/o memory -> fresh
            "trust_start": trust_start}                  # None = persona default


class VisitRecord(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    doctor: str = "student"
    trust_start: float | None = None
    trust_end: float
    facts: list[str] = []          # fact ids disclosed this visit
    doctor_lines: list[str] = []   # the doctor's transcribed turns
    interruptions: int = 0


@app.post("/api/memory")
def memory_save(r: VisitRecord) -> dict:
    """Save how this visit went, for the patient's next visit with this doctor."""
    jargon = _jargon(r.case)
    rec = {"trust_start": r.trust_start, "trust_end": round(r.trust_end, 3), "facts": r.facts,
           "behaviour": memory.summarise(r.doctor_lines, r.interruptions, jargon)}
    path = memory.save(r.case, r.patient, r.doctor, rec)
    return {"saved": path.name, **rec}


@app.get("/api/memory")
def memory_get(case: str = "chest_pain", patient: str = "downplayer", doctor: str = "student") -> dict:
    return {"memory": memory.load(case, patient, doctor)}


class VoicePlan(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    question: str = ""      # the doctor's turn (empty in push-to-talk before the transcript)
    state: dict = {}        # delivery.State echoed back by the client (trust, openers so far)
    traits: dict = {}       # overrides, e.g. from evaluation metrics: {"trust_start": .2, "bluff": .9}
    variants: bool = False  # True: all 8 plans keyed by question features (client picks, zero latency)


@lru_cache(maxsize=8)
def _jargon(case_id: str) -> tuple:
    return tuple(prompts.load_case(case_id)["vocabulary"]["does_not_understand"])


@app.post("/api/voice/plan")
def voice_plan(v: VoicePlan) -> dict:
    """Per-reply delivery plan (opener, gap, prosody, length, trust). Hot path: pure Python, ~1 ms."""
    _persona("patients", v.patient)
    t = delivery.persona_traits(v.patient, v.traits)
    jargon = _jargon(v.case)
    st = delivery.State.from_dict(v.state)
    if v.variants:
        return delivery.plan_variants(t, st, jargon) | {"traits": delivery.asdict(t)}
    return delivery.plan_turn(t, st, v.question, jargon) | {"traits": delivery.asdict(t)}


@app.post("/api/log")
def log(session: dict) -> dict:
    LOGS.mkdir(exist_ok=True)
    path = LOGS / f"{time.strftime('%Y%m%d-%H%M%S')}-{session.get('mode', 'x')}.json"
    path.write_text(json.dumps(session, indent=1))
    return {"saved": path.name}
