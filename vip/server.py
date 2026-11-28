"""FastAPI app: serves the web client and the patient/doctor APIs.

    uvicorn vip.server:app --reload --port 8000

Modes
* Live voice: the browser asks /api/realtime/session for an ephemeral key and talks to the realtime
  model over WebRTC (no audio passes through this server, which keeps latency low).
* Auto / text: /api/patient_turn and /api/doctor_turn return one turn as JSON; /api/tts speaks it.
Every session can be saved with /api/log for the evaluation harness.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import json
import os
import time
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from vip import avatar, casting, delivery, engine, engine_api, inner_life, llm, memory, naturalness, prompts, realtime_config, roster

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    try:
        yield
    finally:
        await llm.aclose()


app = FastAPI(title="VIP – Virtual Interview Patient", lifespan=_lifespan)
app.add_middleware(GZipMiddleware, minimum_size=1000)
# The static client on GitHub Pages calls this API cross-origin. VIP_CORS_ORIGINS = comma list.
app.add_middleware(CORSMiddleware, allow_methods=["*"], allow_headers=["*"],
                   allow_origins=[o.strip() for o in os.environ.get(
                       "VIP_CORS_ORIGINS", "https://kartikdangi1.github.io").split(",") if o.strip()])

_IMMUTABLE_EXTS = (".glb", ".wasm", ".webp", ".png", ".jpg", ".woff2")


@app.middleware("http")
async def no_stale_client(request, call_next):
    """Never let the browser reuse an old page or script: a cached app.js silently ran a test
    session without the patient engine (2026-11-28). Cache heavy immutable binary assets."""
    resp = await call_next(request)
    path = request.url.path
    if path == "/" or (path.startswith("/static/") and path.endswith((".js", ".html", ".css"))):
        resp.headers["Cache-Control"] = "no-store"
    elif path.startswith("/static/") and path.endswith(_IMMUTABLE_EXTS):
        resp.headers.setdefault("Cache-Control", "public, max-age=86400")
    return resp
app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")
app.include_router(engine_api.router)  # patient engine: /api/engine/* (vip/engine_api.py)


class Turn(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    doctor: str = "thorough"
    history: list[dict] = []  # [{"role": "doctor"|"patient", "text": "..."}]
    state: dict = {}          # optional adaptive consultation state (trust, trust_vector, turn)


class Speak(BaseModel):
    text: str
    kind: str = "patients"  # "patients" | "doctors"
    persona: str = "downplayer"


class Tag(BaseModel):
    case: str = "chest_pain"
    patient: str = ""       # persona: tag against the case as this persona lives it
    text: str
    question: str = ""  # the doctor's last utterance; lets the tagger spot facts nobody asked for


# Extra rules for live voice only (Person A). The realtime model hears raw audio, so fillers,
# noise and half sentences reach it as turns; first live test (2026-11-28) showed it volunteering
# the chest tightness after a bare "um".
VOICE_RULES = """

VOICE CONVERSATION RULES
- If what you hear is only a filler, a noise, a cough or an unfinished sentence ("um", "so...",
  "and"), do not give any facts: say at most "Mm?" or "Sorry?" and wait.
- After your opening line, never bring up a symptom or MEDICAL fact the doctor has not asked about. Your everyday life,
  your feelings and your guesses are free: answer those like a person, specifically, never with "nothing much".
- One MEDICAL fact per answer. If asked something broad about your health ("anything else?"), give one small thing, not a list.
- If the doctor speaks while you are mid-sentence or finishes a question in two parts, pause for them,
  then naturally weave your interrupted thought together with what they just added.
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
    silence_ms: int = 350       # server_vad (transcript gate catches unfinished turns): silence that ends your turn
    auto_respond: bool = False  # False: the browser decides when to reply (drops noise/fillers, waits
                                # on unfinished sentences); True: the server replies to every turn
    threshold: float = 0.6      # server_vad: 0..1, higher ignores more background noise and echo
    eagerness: str = "high"     # semantic_vad: low | medium | high | auto
    noise: str = "near_field"   # mic noise reduction: near_field (headset) | far_field (laptop) | off
    visit: str = "fresh"        # fresh | remembered | good | bad (teacher difficulty, vip/memory.py)
    doctor: str = "student"     # whose memory: the student's name
    engine: bool = False        # True: gated prompt, hidden facts only via per-turn engine notes
    profile: str = ""           # "" = server default (VIP_REALTIME_PROFILE, else "default"); see vip/realtime_config.py


def live_prompt(case: dict, p: dict, case_id: str, patient: str, engine_on: bool = True, mem_block: str = "") -> str:
    """The realtime session prompt (shared with scripts/stress_lib so the stress suite tests exactly what live voice gets).
    engine.instructions = the patient prompt minus hidden (tier 2/3) facts: those arrive per turn, only when earned
    (vip/engine.py); then memory, inner life, delivery."""
    base = engine.instructions(case, p) if engine_on else prompts.patient_instructions(case, p)
    return (base + VOICE_RULES + mem_block + inner_life.block(case_id, patient)
            + HUMAN_DELIVERY.format(delivery=p.get("tts_instructions", "")))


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


@app.get("/avatar-studio")
def avatar_studio() -> FileResponse:
    return FileResponse(ROOT / "web" / "avatar-studio.html")


@lru_cache(maxsize=1)
def _static_config() -> dict:
    p = prompts.personas()
    cases = {}

    def view(c: dict) -> dict:
        return {
            "id": c["id"],
            "title": c["title"],
            "identity": c["identity"],
            "setting": c.get("setting", ""),
            "opening_line": c.get("opening_line", ""),
            "medical_record": c.get("medical_record", {}),
            "custom": bool(c.get("custom", False)),
            "facts": [{k: f[k] for k in ("id", "tier", "topic")} for f in c["facts"]],
        }

    # The case each persona actually lives (vip/casting.py): own identity, pronouns, triage note, so the
    # Chart / Coach / facts panels show Emma's record and not Thomas's.
    patient_cases = {}
    for x in p["patients"]:
        try:
            patient_cases[x["id"]] = view(casting.case_for(x.get("case", "chest_pain"), x["id"]))
        except FileNotFoundError:
            pass
    for x in p["patients"]:
        cid = x.get("case", "chest_pain")
        if cid not in cases:
            c = prompts.load_case(cid)
            cases[cid] = {"id": c["id"], "title": c["title"], "identity": c["identity"],
                          "facts": [{k: f[k] for k in ("id", "tier", "topic")} for f in c["facts"]]}
    case = cases["chest_pain"]
    return {
        "patient_name": case["identity"]["name"].split()[0],
        "case": case,       # default case; each patient entry names its own in "case"
        "cases": cases,
        "patient_cases": patient_cases,   # persona id -> case as that persona lives it (preferred by the UI)
        "patients": [{k: x[k] for k in ("id", "label")} | {"case": x.get("case", "chest_pain")}
                     | {"avatar": avatar.build_avatar_spec(x.get("case", "chest_pain"), x["id"])}
                     for x in p["patients"]],
        "doctors": [{k: x[k] for k in ("id", "label")} for x in p["doctors"]],
    }


@app.get("/api/config")
async def config() -> dict:
    text = llm.text_cfg()
    return {"fake": llm.text_fake(),            # text turns are offline stubs
            "openai_voice": not llm.fake(),     # False -> browser speech recognition + synthesis
            "text_provider": text["provider"], "text_model": text["model"],
            **_static_config()}


# More variety in the student roster: asthma, migraine, appendicitis, diabetes patients (vip/roster.py).
if roster.register():
    _static_config.cache_clear()


@app.post("/api/patient_turn")
async def patient_turn(t: Turn) -> dict:
    case, p = casting.case_for(t.case, t.patient), _persona("patients", t.patient)
    if not t.history:
        av = avatar.build_avatar_state(t.case, t.patient, state=t.state)
        return {"speech": case["opening_line"], "fact_ids": [], "ms": 0, "avatar": av}
    system = prompts.patient_instructions(case, p) + "\n\n" + prompts.TEXT_TURN_FORMAT
    t0 = time.perf_counter()
    out = await llm.chat_json(system, _messages(t.history, "patient"))
    known = {f["id"] for f in case["facts"]}
    out["fact_ids"] = [f for f in out.get("fact_ids", []) if f in known]
    out["ms"] = round((time.perf_counter() - t0) * 1000)
    last_q = next((h.get("text", "") for h in reversed(t.history) if h.get("role") == "doctor"), "")
    tr = delivery.persona_traits(t.patient)
    feats = delivery.features(last_q, _jargon(t.case))
    next_trust = delivery.update_trust(
        tr.trust_start if t.state.get("trust") is None else float(t.state["trust"]), feats
    )
    out["avatar"] = avatar.build_avatar_state(
        t.case, t.patient,
        state={**t.state, "trust": next_trust, "phase": "speaking"},
        question=last_q,
        fact_ids=out["fact_ids"],
        traits=tr,
        feats=feats,
    )
    return out


@app.post("/api/doctor_turn")
async def doctor_turn(t: Turn) -> dict:
    case, d = casting.case_for(t.case, t.patient), _persona("doctors", t.doctor)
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
    case = casting.case_for(t.case, t.patient) if t.patient else prompts.load_case(t.case)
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
    case, p = casting.case_for(lv.case, lv.patient), _persona("patients", lv.patient)
    # One config block (vip/realtime_config.py). The default profile keeps the page's own boxes in charge.
    opts = realtime_config.resolve(lv.profile, {
        "vad": lv.vad, "silence_ms": lv.silence_ms, "threshold": lv.threshold, "eagerness": lv.eagerness,
        "noise": lv.noise, "auto_respond": lv.auto_respond})
    vad, noise = realtime_config.turn_detection(opts), realtime_config.noise_reduction(opts)
    mem = memory.resolve(lv.visit, lv.case, lv.patient, lv.doctor)
    mem_block, trust_start = memory.block(mem, case)
    # engine.instructions = the patient prompt minus hidden (tier 2/3) facts: those arrive per turn,
    # only when earned (vip/engine.py); then memory, inner life, delivery.
    instructions = live_prompt(case, p, lv.case, lv.patient, lv.engine, mem_block)
    extra = {} if opts["transcription_language"] == "en" else {"transcription_language": opts["transcription_language"]}
    secret = await llm.realtime_secret(instructions, p["voice"], vad, noise, **extra)
    return {"secret": secret, "model": llm.REALTIME_MODEL, "opening_line": case["opening_line"],
            "profile": opts["profile"],
            "transcribe_prompt": llm.TRANSCRIBE_PROMPT,  # the client drops transcripts that echo it
            "visit": lv.visit if (mem or lv.visit == "fresh") else "fresh",  # "remembered" w/o memory -> fresh
            "trust_start": trust_start,                  # None = persona default
            "said": {f: "true" for f in (mem or {}).get("facts", [])}}  # engine said ledger carries over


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


class AvatarSpecReq(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    identity: dict = {}     # {"age": 42, "gender": "female", "name": "Emma"}
    traits: dict = {}       # persona vector overrides
    state: dict = {}        # {"trust": 0.62, "trust_vector": {...}, "phase": "speaking"}
    question: str = ""
    opener: str = "direct"
    fact_ids: list[str] = []
    bluffing: bool = False
    emotion: str = "auto"
    emotion_mix: dict[str, float] = {}
    expression_intensity: float = 1.0
    facs_overrides: dict[str, float] = {}


@lru_cache(maxsize=8)
def _jargon(case_id: str) -> tuple:
    return tuple(prompts.load_case(case_id)["vocabulary"]["does_not_understand"])


@app.post("/api/voice/plan")
async def voice_plan(v: VoicePlan) -> dict:
    """Per-reply delivery plan (opener, gap, prosody, length, trust, avatar FACS). Hot path: <1 ms."""
    _persona("patients", v.patient)
    t = delivery.persona_traits(v.patient, v.traits)
    theta = avatar._theta_for(v.patient, v.traits)
    jargon = _jargon(v.case)
    st = delivery.State.from_dict(v.state)
    tvec_in = v.state.get("trust_vector")
    if v.variants:
        res = delivery.plan_variants(t, st, jargon)
        for key, plan in res["variants"].items():
            s_flag, e_flag, j_flag = (key[0] == "1"), (key[1] == "1"), (key[2] == "1")
            ctx = avatar.AvatarTurnContext(
                question="?", sensitive=s_flag, empathy=e_flag, jargon=j_flag,
                opener=plan["opener"], phase="speaking", turn=plan["state"]["turn"],
            )
            plan["avatar"] = avatar.compute_avatar_state(
                t, theta_by_tier=theta, trust=plan["state"]["trust"], trust_vector=tvec_in, ctx=ctx
            )
        return res | {"traits": delivery.asdict(t)}

    feats = delivery.features(v.question, jargon) if v.question else {"sensitive": False, "empathy": False, "jargon": False}
    plan = delivery.plan_turn(t, st, v.question, jargon, feats=feats)
    av_state = avatar.build_avatar_state(
        v.case, v.patient, trait_overrides=v.traits,
        state={**v.state, "trust": plan["state"]["trust"], "phase": "speaking"},
        question=v.question, opener=plan["opener"],
        traits=t, theta=theta, jargon_terms=jargon, feats=feats,
    )
    return plan | {"traits": delivery.asdict(t), "avatar": av_state}


@app.post("/api/avatar/spec")
async def avatar_spec(req: AvatarSpecReq) -> dict:
    """Standalone Avatar Generator SDK endpoint for custom age/gender/persona/trust/expression vectors."""
    return avatar.build_avatar_spec(
        case_id=req.case,
        patient=req.patient,
        identity_overrides=req.identity,
        trait_overrides=req.traits,
        state=req.state,
        question=req.question,
        opener=req.opener,
        fact_ids=req.fact_ids,
        bluffing=req.bluffing,
        emotion=req.emotion,
        emotion_mix=req.emotion_mix,
        expression_intensity=req.expression_intensity,
        facs_overrides=req.facs_overrides,
    )


class NaturalnessReq(BaseModel):
    turns: list[str] = []
    latencies_ms: list[float] = []


@app.post("/api/naturalness")
async def naturalness_score(req: NaturalnessReq) -> dict:
    """Live PriMock57 naturalness score for the current session's patient replies + latencies."""
    return naturalness.score(req.turns, req.latencies_ms)


@app.post("/api/log")
def log(session: dict) -> dict:
    LOGS.mkdir(exist_ok=True)
    path = LOGS / f"{time.strftime('%Y%m%d-%H%M%S')}-{session.get('mode', 'x')}.json"
    path.write_text(json.dumps(session, indent=1))
    return {"saved": path.name}
