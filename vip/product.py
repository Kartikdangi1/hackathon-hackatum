"""Anamnesis product API. Keep student attempts separate from the VIP laboratory."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from vip import avatar, bad_news, casting, engine, engine_api, fhir, llm, post_visit, prompts, validate, voices

def _uncache(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/anamnesis", dependencies=[Depends(_uncache)])
_DB_PATH = Path(__file__).resolve().parents[1] / "logs" / "anamnesis.sqlite3"
_EDUCATOR_COOKIE = "anamnesis_educator"
_STUDENT_COOKIE = "anamnesis_student"
_DEMO_CODE = secrets.token_urlsafe(12)
_AUTH_SECRET = secrets.token_bytes(32)
_AUTH_TTL = 12 * 60 * 60

_SPECIALTIES = {
    "cardiology": ("Cardiology", "Explore a patient's cardiovascular history."),
    "respiratory": ("Respiratory medicine", "Ask how breathing symptoms affect daily life."),
    "neurology": ("Neurology", "Clarify the pattern and impact of neurological symptoms."),
    "gastroenterology": ("Gastroenterology", "Build a history around abdominal and digestive symptoms."),
    "endocrinology": ("Endocrinology", "Explore symptoms that develop across several body systems."),
    "general_medicine": ("General medicine", "Take a history across a range of presentations."),
}
_CASE_METADATA = {
    "chest_pain": ("cardiology", "Stable angina", ("angina", "coronary artery disease")),
    "demo_angina": ("cardiology", "Stable angina", ("angina", "coronary artery disease")),
    "heart_failure": ("cardiology", "Chronic heart failure", ("heart failure",)),
    "asthma": ("respiratory", "Asthma exacerbation", ("asthma exacerbation", "asthma flare")),
    "migraine": ("neurology", "Migraine with visual aura", ("migraine", "medication-overuse headache")),
    "appendicitis": ("gastroenterology", "Acute appendicitis", ("appendicitis",)),
    "diabetes": ("endocrinology", "Type 2 diabetes mellitus", ("type 2 diabetes", "diabetes mellitus")),
}
_RIGS = {
    "avatarsdk": ("Male studio rig", "male", None),
    "avaturn": ("Female studio rig", "female", None),
    "brunette": ("Brunette studio rig", "female", None),
}
_FACES = Path(__file__).resolve().parents[1] / "web" / "avatars3d" / "faces"
_CLOSING = re.compile(
    r"\b(goodbye|good bye|bye(?: for now)?|take care|see you (soon|next (week|time)|later)|"
    r"have a (good|great|nice) (day|afternoon|evening)|that['’]?s (all|everything) for today|"
    r"all done for today|we['’]?re all done|end (the )?consultation)[.!\s]*$", re.I,
)
_VISUAL_STATE = (
    "emotion", "emotion_weights", "expression_intensity", "blendshapes", "gesture",
    "facs", "nonverbal", "micro_expression",
)


def educator_code() -> str:
    return os.environ.get("ANAMNESIS_EDUCATOR_CODE") or _DEMO_CODE


def _signature(value: str) -> str:
    key = hmac.digest(_AUTH_SECRET, educator_code().encode(), "sha256")
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


def is_educator(request: Request) -> bool:
    token = request.cookies.get(_EDUCATOR_COOKIE, "")
    expiry, sep, signature = token.partition(".")
    return bool(sep and expiry.isascii() and expiry.isnumeric() and len(expiry) <= 12
                and int(expiry) >= int(time.time())
                and hmac.compare_digest(signature.encode(), _signature(expiry).encode()))


def require_educator(request: Request) -> None:
    if not is_educator(request):
        raise HTTPException(403, "Educator access is required.")


def require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    site = request.headers.get("sec-fetch-site")
    try:
        parts = urlsplit(origin) if origin else None
        cross_origin = parts and (
            parts.scheme != request.url.scheme or parts.netloc != request.url.netloc
        )
    except ValueError:
        cross_origin = True
    if site == "cross-site" or cross_origin:
        raise HTTPException(403, "Open Anamnesis directly to make changes.")


def _cookie(request: Request, response: Response, name: str, token: str, max_age: int) -> None:
    response.set_cookie(name, token, max_age=max_age, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https")


def _owner(request: Request, response: Response | None = None) -> str | None:
    token = request.cookies.get(_STUDENT_COOKIE, "")
    if not re.fullmatch(r"[\w-]{43}", token, re.ASCII):
        if response is None:
            return None
        token = secrets.token_urlsafe(32)
        _cookie(request, response, _STUDENT_COOKIE, token, 365 * 24 * 60 * 60)
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


@contextmanager
def _db(write: bool = False):
    path = Path(os.environ.get("ANAMNESIS_DB", _DB_PATH))
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS pools (
                specialty_id TEXT PRIMARY KEY,
                data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS consultations (
                id TEXT PRIMARY KEY,
                owner TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                data TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS consultations_owner ON consultations(owner, status);
            CREATE TABLE IF NOT EXISTS patient_audio (
                session_id TEXT NOT NULL,
                message_id TEXT NOT NULL,
                data BLOB NOT NULL,
                PRIMARY KEY(session_id, message_id)
            );
        """)
        if write:
            connection.execute("BEGIN IMMEDIATE")
        with connection:
            yield connection
    finally:
        connection.close()


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Payload):
    code: str = Field(max_length=160)


class Entry(Payload):
    case_id: str = Field(max_length=100)
    persona_id: str = Field(max_length=100)
    avatar_id: str = Field(max_length=100)


class Pool(Payload):
    active: bool
    reveal_diagnosis: bool = False
    results_visit: bool = False
    entries: list[Entry] = Field(max_length=100)


class Assignment(Payload):
    specialty_id: str = Field(max_length=100)


class Notes(Payload):
    notes: str | None = Field(default=None, max_length=8000)
    impression: str | None = Field(default=None, max_length=4000)


class Turn(Payload):
    text: str = Field(min_length=1, max_length=2000)
    turn_id: str | None = Field(default=None, min_length=1, max_length=100)
    reply_gap_ms: int | None = Field(default=None, ge=0, le=300000)
    notes: Notes | None = None


class Feedback(Payload):
    feedback: str = Field(max_length=8000)


def _specialty(specialty_id: str) -> dict:
    if specialty_id not in _SPECIALTIES:
        raise HTTPException(404, "Specialty not found.")
    name, description = _SPECIALTIES[specialty_id]
    return {"id": specialty_id, "name": name, "description": description}


def _case_metadata(case: dict) -> tuple[str, str, tuple[str, ...]]:
    supplied = case.get("specialty_id")
    specialty, condition, aliases = _CASE_METADATA.get(case["id"], ("general_medicine", "", ()))
    if supplied in _SPECIALTIES:
        specialty = supplied
    condition = case.get("condition") or condition or re.split(r"[.(;:]", _diagnosis(case), maxsplit=1)[0].strip()
    return specialty, condition or case["title"], (*aliases, *case.get("diagnosis_aliases", ()))


@lru_cache(maxsize=1)
def _models() -> dict:
    models = dict(_RIGS)
    for path in sorted(_FACES.glob("*.json")):
        label, sep, age = path.stem.rpartition("_")
        if not sep or not age.isdecimal() or not path.with_name(f"{path.stem}_albedo.png").is_file():
            continue
        rig = Path(json.loads(path.read_text())["rig"]).stem
        if rig in _RIGS:
            models[path.stem] = (f"{label.replace('_', ' ').title()}, {age} (photo scan)", _RIGS[rig][1], int(age))
    return models


def _profiles(case_id: str, *, include_custom: bool = True) -> list[dict]:
    profiles = []
    models = _models()
    for persona in prompts.personas()["patients"]:
        if persona.get("case", "chest_pain") != case_id:
            continue
        if not include_custom and persona.get("custom"):
            continue
        identity = casting.case_for(case_id, persona["id"])["identity"]
        gender = avatar.normalize_gender(persona.get("gender") or identity.get("sex"))
        age = identity.get("age", 58)
        options = [
            {"id": model_id, "label": label}
            for model_id, (label, model_gender, scan_age) in models.items()
            if (gender == model_gender and (scan_age is None or abs(scan_age - age) <= 15))
            or (gender == "nonbinary" and scan_age is None)
        ]
        if not options:
            continue
        ids = {model["id"] for model in options}
        default_id = persona.get("avatar_model")
        if default_id not in ids:
            scans = sorted((abs(age - spec[2]), model_id) for model_id, spec in models.items()
                           if model_id in ids and spec[2] is not None)
            default_id = scans[0][1] if scans else options[0]["id"]
        profiles.append({"id": persona["id"], "label": persona["label"], "avatars": options,
                         "default_avatar_id": default_id})
    return profiles


def _entry(entry: Entry, specialty_id: str | None = None) -> dict:
    if entry.case_id not in prompts.list_case_ids():
        raise HTTPException(422, "This case is unavailable for the selected specialty.")
    case = prompts.load_case(entry.case_id)
    if specialty_id is not None and _case_metadata(case)[0] != specialty_id:
        raise HTTPException(422, "This case is unavailable for the selected specialty.")
    profile = next((p for p in _profiles(entry.case_id) if p["id"] == entry.persona_id), None)
    if not profile or entry.avatar_id not in {a["id"] for a in profile["avatars"]}:
        raise HTTPException(422, "Choose a compatible case, patient profile and avatar.")
    return entry.model_dump()


def _pools(db: sqlite3.Connection) -> dict:
    saved = {row["specialty_id"]: json.loads(row["data"]) for row in db.execute("SELECT * FROM pools")}
    for pool in saved.values():
        pool.setdefault("results_visit", False)
    for specialty_id in _SPECIALTIES:
        if specialty_id not in saved:
            entries = [{"case_id": case_id, "persona_id": profile["id"],
                        "avatar_id": profile["default_avatar_id"]}
                       for case_id in prompts.list_case_ids() if case_id in _CASE_METADATA
                       and _case_metadata(prompts.load_case(case_id))[0] == specialty_id
                       for profile in _profiles(case_id, include_custom=False)]
            saved[specialty_id] = {"specialty_id": specialty_id, "active": bool(entries),
                                   "reveal_diagnosis": False, "results_visit": False, "entries": entries}
    return saved


def _eligible(pool: dict) -> list[dict]:
    if not pool["active"]:
        return []
    entries = []
    for config in pool["entries"]:
        try:
            entries.append(_entry(Entry(**config), pool["specialty_id"]))
        except HTTPException:
            continue
    return entries


def _visual_state(state: dict) -> dict:
    return {key: state[key] for key in _VISUAL_STATE if key in state}


def _avatar(entry: dict, case: dict, persona: dict) -> dict:
    identity = case["identity"]
    return {
        "identity": {"name": identity["name"], "age": identity["age"],
                     "gender": avatar.normalize_gender(persona.get("gender") or identity["sex"]),
                     "avatar_model": entry["avatar_id"]},
        "state": _visual_state(avatar.build_avatar_state(entry["case_id"], entry["persona_id"])),
    }


def _duration(data: dict) -> int | None:
    start = data["started_at"]
    if start is None:
        return None
    end = data["ended_at"] or _now()
    return max(0, int((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()))


def _projection(session_id: str, data: dict, *, teacher: bool = False, summary: bool = False) -> dict:
    result = {key: data[key] for key in ("specialty_id", "patient", "status", "created_at", "started_at", "ended_at")}
    visit = data.get("visit", "history")
    result.update(visit=visit, completion_reason=data.get("completion_reason"))
    result.update(id=session_id, specialty=_SPECIALTIES[data["specialty_id"]][0], duration_seconds=_duration(data))
    if not summary:
        result.update({key: data[key] for key in ("avatar", "transcript", "notes", "impression", "feedback")})
        result.update(voice_available=not llm.fake(), offline=llm.text_fake(),
                      context=("Your patient has returned to discuss their test results."
                               if visit == "results" else "You are meeting this patient for a first consultation."),
                      can_follow_up=_can_follow_up(data), can_debrief=_can_reveal(data),
                      can_review=_has_student_turn(data) and data["status"] == "completed",
                      follow_up_id=data.get("follow_up_id"))
        if visit == "results":
            result.update(previous_session_id=data["previous_session_id"], results_brief=data["results_brief"])
        result["chart"] = _student_chart(_session_case(data))
    if teacher:
        result.update({key: data[key] for key in ("case_id", "case_title", "condition", "persona_id", "avatar_id")})
        if not summary:
            result.update(observations=data["observations"], diagnosis=data["diagnosis"],
                          case_hash=post_visit.sealed_case_hash(_session_case(data)))
    elif not summary and _can_reveal(data):
        result["diagnosis"] = data["diagnosis"]
    return result


def _load(db: sqlite3.Connection, session_id: str, owner: str | None = None, *, teacher=False):
    row = db.execute("SELECT owner, data FROM consultations WHERE id = ?", (session_id,)).fetchone()
    if row is None or (not teacher and (not owner or row["owner"] != owner)):
        raise HTTPException(404, "Consultation not found.")
    return json.loads(row["data"])


def _save(db: sqlite3.Connection, session_id: str, data: dict) -> None:
    db.execute("UPDATE consultations SET data = ?, status = ? WHERE id = ?",
               (json.dumps(data), data["status"], session_id))


def _message(role: Literal["doctor", "patient"], text: str) -> dict:
    return {"id": secrets.token_urlsafe(12), "role": role, "text": text, "timestamp": _now()}


def _notes(data: dict, notes: Notes) -> None:
    for key, value in notes.model_dump(exclude_none=True).items():
        data[key] = value.strip()


def _diagnosis(case: dict) -> str:
    return case["true_condition_hidden"].removesuffix("Never state a diagnosis.").strip()


def _has_student_turn(data: dict) -> bool:
    return any(message["role"] == "doctor" for message in data["transcript"])


def _can_reveal(data: dict) -> bool:
    return data["status"] == "completed" and data["reveal_diagnosis"] and _has_student_turn(data)


def _can_follow_up(data: dict) -> bool:
    return bool(_can_reveal(data) and data.get("visit", "history") == "history" and data.get("results_visit")
                and data["case_id"] in bad_news.RESULTS and data.get("completion_reason") != "walkout")


def _review_data(request: Request, session_id: str, *, teacher: bool = False) -> dict:
    if teacher:
        require_educator(request)
    with _db() as db:
        data = _load(db, session_id, _owner(request), teacher=teacher)
    if data["status"] != "completed" or not _has_student_turn(data):
        raise HTTPException(409, "Complete a consultation with at least one student turn before opening the review.")
    return data


def _session_case(data: dict) -> dict:
    return data.get("case_snapshot") or casting.case_for(data["case_id"], data["persona_id"])


def _session_persona(data: dict) -> dict:
    return data.get("persona_snapshot") or prompts.persona("patients", data["persona_id"])


def _complete(data: dict, reason: str) -> None:
    data.update(status="completed", ended_at=_now(), completion_reason=reason)


@router.get("/auth")
def auth_status(request: Request) -> dict:
    return {"educator": is_educator(request)}


@router.post("/auth")
def login(request: Request, response: Response, credentials: Credentials) -> dict:
    require_same_origin(request)
    if not hmac.compare_digest(credentials.code.encode(), educator_code().encode()):
        raise HTTPException(401, "The educator access code is incorrect.")
    expiry = str(int(time.time()) + _AUTH_TTL)
    _cookie(request, response, _EDUCATOR_COOKIE, f"{expiry}.{_signature(expiry)}", _AUTH_TTL)
    return {"educator": True}


@router.delete("/auth")
def logout(request: Request, response: Response) -> dict:
    require_same_origin(request)
    response.delete_cookie(_EDUCATOR_COOKIE)
    return {"educator": False}


@router.get("/teacher/catalog")
def catalog(request: Request) -> dict:
    require_educator(request)
    cases = []
    for case_id in prompts.list_case_ids():
        case = prompts.load_case(case_id)
        specialty_id, condition, _ = _case_metadata(case)
        profiles = _profiles(case_id)
        cases.append({"id": case_id, "title": case["title"], "condition": condition,
                      "specialty_id": specialty_id, "description": case["setting"],
                      "results_available": case_id in bad_news.RESULTS,
                      "diagnosis": _diagnosis(case), "opening_line": case["opening_line"],
                      "facts": [{"id": f["id"], "tier": f["tier"], "topic": f["topic"],
                                 "value": f["value"]} for f in case["facts"]], "profiles": profiles})
    with _db() as db:
        return {"specialties": [_specialty(key) for key in _SPECIALTIES], "cases": cases,
                "pools": list(_pools(db).values())}


@router.put("/teacher/pools/{specialty_id}")
def save_pool(request: Request, specialty_id: str, pool: Pool) -> dict:
    require_same_origin(request)
    require_educator(request)
    _specialty(specialty_id)
    entries = [_entry(entry, specialty_id) for entry in pool.entries]
    if pool.active and not entries:
        raise HTTPException(422, "An active pool needs at least one patient configuration.")
    if pool.results_visit and not pool.reveal_diagnosis:
        raise HTTPException(422, "Release diagnoses to enable a results visit.")
    if pool.active and pool.results_visit and not any(entry["case_id"] in bad_news.RESULTS for entry in entries):
        raise HTTPException(422, "Choose at least one case with authored test results.")
    if len({tuple(entry.values()) for entry in entries}) != len(entries):
        raise HTTPException(422, "The pool contains duplicate patient configurations.")
    data = {"specialty_id": specialty_id, **pool.model_dump(), "entries": entries}
    with _db(write=True) as db:
        db.execute("INSERT INTO pools VALUES (?, ?) ON CONFLICT(specialty_id) DO UPDATE SET data=excluded.data",
                   (specialty_id, json.dumps(data)))
    return data


@router.post("/teacher/preview")
def preview(request: Request, selection: Entry) -> dict:
    require_educator(request)
    config = _entry(selection)
    case = casting.case_for(selection.case_id, selection.persona_id)
    persona = prompts.persona("patients", selection.persona_id)
    return {**config, "avatar": _avatar(config, case, persona), "opening_line": case["opening_line"]}


@router.get("/student/specialties")
def specialties(request: Request, response: Response) -> dict:
    _owner(request, response)
    with _db() as db:
        return {"specialties": [_specialty(key) for key, pool in _pools(db).items() if _eligible(pool)]}


@router.get("/student/sessions")
def student_sessions(request: Request, response: Response) -> dict:
    owner = _owner(request, response)
    with _db() as db:
        rows = db.execute("SELECT id, data FROM consultations WHERE owner = ? ORDER BY created_at DESC", (owner,))
        return {"sessions": [_projection(row["id"], json.loads(row["data"]), summary=True) for row in rows]}


@router.post("/student/sessions")
def assign(request: Request, response: Response, selection: Assignment) -> dict:
    require_same_origin(request)
    specialty_id = selection.specialty_id
    _specialty(specialty_id)
    owner = _owner(request, response)
    with _db(write=True) as db:
        existing = db.execute("SELECT id, data FROM consultations WHERE owner = ? AND status != 'completed'",
                              (owner,)).fetchone()
        if existing:
            data = json.loads(existing["data"])
            if data["specialty_id"] != specialty_id:
                raise HTTPException(409, "Complete your current consultation before starting another.")
            return _projection(existing["id"], data)
        pool = _pools(db)[specialty_id]
        eligible = _eligible(pool)
        if not eligible:
            raise HTTPException(409, "No patients are currently available in this specialty.")
        entry = secrets.choice(eligible)
        case = casting.case_for(entry["case_id"], entry["persona_id"])
        registered = prompts.persona("patients", entry["persona_id"])
        profile = voices.profile(entry["persona_id"]) or voices.build_profiles([registered])[entry["persona_id"]]
        persona = {**registered, **{key: profile[key] for key in ("voice", "tts_instructions")}}
        spec = _avatar(entry, case, persona)
        patient = {key: spec["identity"][key] for key in ("name", "age")}
        created_at = _now()
        session_id = secrets.token_urlsafe(18)
        data = {**entry, "specialty_id": specialty_id, "status": "assigned",
                "case_title": case["title"], "condition": _case_metadata(case)[1],
                "diagnosis": _diagnosis(case), "reveal_diagnosis": pool["reveal_diagnosis"],
                "results_visit": pool["results_visit"], "visit": "history",
                "case_snapshot": case, "persona_snapshot": persona,
                "opening_line": case["opening_line"], "patient": patient, "avatar": spec,
                "created_at": created_at, "started_at": None, "ended_at": None,
                "transcript": [], "notes": "", "impression": "", "feedback": "", "observations": [],
                "engine_state": {}, "turn_ids": {}}
        db.execute("INSERT INTO consultations (id, owner, status, created_at, data) VALUES (?, ?, ?, ?, ?)",
                   (session_id, owner, data["status"], created_at, json.dumps(data)))
    return _projection(session_id, data)


@router.post("/student/sessions/{session_id}/follow-up")
def follow_up(request: Request, session_id: str) -> dict:
    require_same_origin(request)
    owner = _owner(request)
    with _db(write=True) as db:
        previous = _load(db, session_id, owner)
        if not _can_follow_up(previous):
            raise HTTPException(409, "A results visit is unavailable for this consultation.")
        existing_id = previous.get("follow_up_id")
        if existing_id:
            return _projection(existing_id, _load(db, existing_id, owner))
        if db.execute("SELECT 1 FROM consultations WHERE owner = ? AND status != 'completed'", (owner,)).fetchone():
            raise HTTPException(409, "Complete your current consultation before starting a results visit.")
        case = bad_news.cast(_session_case(previous), previous["persona_id"])
        authored = bad_news.result_for(case["id"])
        brief = {key: authored[key] for key in ("tests", "result", "plan")}
        created_at = _now()
        follow_up_id = secrets.token_urlsafe(18)
        data = {key: previous[key] for key in (
            "specialty_id", "case_id", "case_title", "condition", "diagnosis", "reveal_diagnosis",
            "persona_id", "avatar_id", "patient",
        )}
        # Preserve what the patient learned about the student's bedside manner across visits.
        trust = previous["engine_state"].get("trust")
        persona = _session_persona(previous)
        data.update(status="assigned", visit="results", previous_session_id=session_id, results_brief=brief,
                    case_snapshot=case, persona_snapshot=persona,
                    opening_line=case["opening_line"], avatar=_avatar(data, case, persona), created_at=created_at,
                    started_at=None, ended_at=None, transcript=[], notes="", impression="", feedback="",
                    observations=[], engine_state={"trust": trust}, trust_start=trust, turn_ids={})
        db.execute("INSERT INTO consultations VALUES (?, ?, ?, ?, ?)",
                   (follow_up_id, owner, data["status"], created_at, json.dumps(data)))
        previous["follow_up_id"] = follow_up_id
        _save(db, session_id, previous)
    return _projection(follow_up_id, data)


@router.get("/student/sessions/{session_id}")
def student_session(request: Request, session_id: str) -> dict:
    with _db() as db:
        data = _load(db, session_id, _owner(request))
    return _projection(session_id, data)


@router.post("/student/sessions/{session_id}/start")
def start(request: Request, session_id: str) -> dict:
    require_same_origin(request)
    with _db(write=True) as db:
        data = _load(db, session_id, _owner(request))
        if data["status"] == "completed":
            raise HTTPException(409, "This consultation has ended.")
        if data["status"] == "assigned":
            data["status"] = "active"
            data["started_at"] = _now()
            opening = data["opening_line"]
            if _mentions_diagnosis(opening, _session_case(data)):
                opening = "Hello, doctor. Thanks for seeing me."
            data["transcript"].append(_message("patient", opening))
            _save(db, session_id, data)
    return _projection(session_id, data)


def _case_turn(text: str, data: dict, case: dict, persona: dict, *, closing: bool = False,
               reply_gap_ms: int | None = None) -> dict:
    """Run the existing disclosure gate with authored replies when no text provider is configured."""
    started = time.perf_counter()
    case_id, persona_id = data["case_id"], data["persona_id"]
    result = engine.turn(case, persona_id, data["engine_state"], text, persona=persona,
                         reply_gap_ms=reply_gap_ms)
    earlier = {engine_api._core(message["text"]) for message in data["transcript"] if message["role"] == "patient"}
    first = next((f for f in result["allowed"] if engine_api._core(f["text"]) not in earlier
                  and not _mentions_diagnosis(f["text"], case)), None)
    said = []
    if result["exit_action"]:
        speech = result["exit_line"]
        if _mentions_diagnosis(speech, case):
            speech = ("I'm ending this consultation." if result["exit_action"] == "walkout"
                      else "I don't appreciate being spoken to like that.")
    elif closing:
        speech = "Thanks for speaking with me, doctor. Goodbye."
    elif data.get("visit") == "results":
        speech = _results_reply(text, data, case)
    elif first:
        speech = first["text"]
        said.append(first["id"])
        if result["state"]["said"].get(first["id"]) != "true":
            result["state"]["said"][first["id"]] = first["variant"]
    else:
        speech = validate.fallback([], earlier)
    return {"speech": speech, "state": result["state"], "fact_ids": said,
            "exit_action": result["exit_action"],
            "ms": round((time.perf_counter() - started) * 1000),
            "avatar": avatar.build_avatar_state(case_id, persona_id, state={
                "trust": result["state"]["trust"], "phase": "speaking", "turn": result["state"]["turn"],
            }, question=text, fact_ids=said, bluffing=bool(said and first["variant"] == "minimised"),
                emotion="frustrated" if result["exit_action"] else "auto")}


def _results_reply(text: str, data: dict, case: dict) -> str:
    words = bad_news.result_for(case["id"]).get("words", [])
    given = any(word in text.lower() for word in words)
    earlier = any(word in h["text"].lower() for h in data["transcript"] if h["role"] == "doctor" for word in words)
    if given and not earlier:
        return "... What? I thought I'd be all right."
    if earlier:
        if re.search(r"\b(plan|next|follow.up)\b", text, re.I):
            return "Can we go over what I need to do first?"
        return "What will this mean for me day to day?"
    if re.search(r"\b(know|expect|understand)\b", text, re.I):
        return "I thought it would turn out to be nothing serious."
    if re.search(r"\b(afraid|unfortunately|sorry)\b", text, re.I):
        return "... Right. Go on, then."
    return "I'd like to hear what you found."


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def _mentions_diagnosis(text: str, case: dict) -> bool:
    _, condition, aliases = _case_metadata(case)
    words = f" {_words(text)} "
    return any(term and f" {term} " in words for term in map(_words, (condition, *aliases)))


def _student_chart(case: dict) -> dict:
    record = case.get("medical_record") or {}
    hidden = [_words(fact["value"]) for fact in case["facts"] if fact["tier"] > 1]

    def allowed(value: object) -> bool:
        return bool(isinstance(value, str) and value.strip() and not _mentions_diagnosis(value, case)
                    and not any(text and text in _words(value) for text in hidden))

    chart = {key: record[key] for key in ("triage_note", "allergies") if allowed(record.get(key))}
    vitals = {key: value for key, value in (record.get("vitals") or {}).items()
              if allowed(key) and allowed(value)}
    if vitals:
        chart["vitals"] = vitals
    for key in ("prior_diagnoses", "medications_on_file", "past_labs", "previous_visits"):
        entries = [value for value in record.get(key, []) if allowed(value)]
        if entries:
            chart[key] = entries
    return chart


@router.post("/student/sessions/{session_id}/turn")
async def turn(request: Request, session_id: str, question: Turn) -> dict:
    require_same_origin(request)
    owner = _owner(request)
    text = question.text.strip()
    if not text:
        raise HTTPException(422, "Enter a question first.")
    with _db() as db:
        data = _load(db, session_id, owner)
    if question.turn_id in data["turn_ids"]:
        if data["turn_ids"][question.turn_id] != text:
            raise HTTPException(409, "This turn has already been used for a different question.")
        return _projection(session_id, data)
    if data["status"] != "active":
        raise HTTPException(409, "Start a consultation before asking a question.")
    if len(data["transcript"]) >= 121:
        raise HTTPException(409, "The consultation has reached its turn limit. End the consultation to review it.")
    doctor = _message("doctor", text)
    case = _session_case(data)
    persona = _session_persona(data)
    closing = bool(_CLOSING.search(text))
    if llm.text_fake() or closing:
        reply = _case_turn(text, data, case, persona, closing=closing, reply_gap_ms=question.reply_gap_ms)
    else:
        try:
            reply = await engine_api.patient_text_turn(engine_api.TextTurn(
                case=data["case_id"], patient=data["persona_id"], history=[*data["transcript"], doctor],
                state=data["engine_state"], visit=data.get("visit", "history"),
                reply_gap_ms=question.reply_gap_ms,
            ), case, persona)
        except httpx.HTTPError as error:
            raise HTTPException(502, "The patient could not reply. Try your question again.") from error
        if _mentions_diagnosis(reply["speech"], case) or (
            data.get("visit") == "results" and bad_news.leaked_news(case, reply["speech"], [*data["transcript"], doctor])
        ):
            reply = _case_turn(text, data, case, persona, reply_gap_ms=question.reply_gap_ms)
    patient = _message("patient", reply["speech"])
    state = reply["avatar"]
    with _db(write=True) as db:
        latest = _load(db, session_id, owner)
        if question.turn_id in latest["turn_ids"] and latest["turn_ids"][question.turn_id] == text:
            return _projection(session_id, latest)
        if latest["status"] != "active" or len(latest["transcript"]) != len(data["transcript"]):
            raise HTTPException(409, "The consultation changed. Refresh before sending your next question.")
        latest["transcript"].extend((doctor, patient))
        latest["engine_state"] = reply["state"]
        latest["avatar"]["state"] = _visual_state(state)
        latest["observations"].append({
            "message_id": patient["id"], "emotion": state.get("emotion"), "trust": state.get("trust"),
            "disclosed_fact_ids": reply["fact_ids"], "response_time_ms": reply.get("ms"),
        })
        if question.turn_id:
            latest["turn_ids"][question.turn_id] = text
        if reply.get("exit_action") == "walkout":
            _complete(latest, "walkout")
        elif closing:
            _complete(latest, "goodbye")
        if latest["status"] == "completed" and question.notes is not None:
            _notes(latest, question.notes)
        _save(db, session_id, latest)
    return _projection(session_id, latest)


@router.patch("/student/sessions/{session_id}/notes")
def update_notes(request: Request, session_id: str, notes: Notes) -> dict:
    require_same_origin(request)
    with _db(write=True) as db:
        data = _load(db, session_id, _owner(request))
        _notes(data, notes)
        _save(db, session_id, data)
    return _projection(session_id, data)


@router.post("/student/sessions/{session_id}/finish")
def finish(request: Request, session_id: str, notes: Notes | None = None) -> dict:
    require_same_origin(request)
    with _db(write=True) as db:
        data = _load(db, session_id, _owner(request))
        if data["status"] != "completed":
            if notes is not None:
                _notes(data, notes)
            _complete(data, "finished")
            _save(db, session_id, data)
    return _projection(session_id, data)


def _elicited(data: dict, case: dict) -> dict:
    said = data["engine_state"].get("said", {})
    patient_lines = [f" {_words(h['text'])} " for h in data["transcript"][1:] if h["role"] == "patient"]
    facts = {}
    for fact in case["facts"]:
        variant = said.get(fact["id"])
        # The engine may have allowed an unspoken fact. Export only when the transcript supports it.
        true_text = _words(fact["value"])
        minimised_text = _words(fact.get("minimised", ""))
        if variant == "true" and true_text and any(f" {true_text} " in line for line in patient_lines):
            facts[fact["id"]] = "true"
        elif variant in {"true", "minimised"} and minimised_text and any(f" {minimised_text} " in line for line in patient_lines):
            facts[fact["id"]] = "minimised"
    return facts


async def _debrief(data: dict) -> dict:
    case = _session_case(data)
    history = data["transcript"]
    state = data["engine_state"]
    if data.get("visit") == "results":
        return {"spikes": await bad_news.score(case, history)}
    outcome = post_visit.simulate_post_visit(
        case_id=data["case_id"], patient_id=data["persona_id"],
        facts_disclosed=[fid for fid, variant in _elicited(data, case).items() if variant == "true"],
        history=history, trust_start=data.get("trust_start"), trust_end=state.get("trust"),
        walked_out=data.get("completion_reason") == "walkout", student_diagnosis=data["impression"],
        case=case, persona=_session_persona(data),
    )
    return {"post_visit": outcome}


@router.get("/student/sessions/{session_id}/debrief")
async def debrief(request: Request, session_id: str) -> dict:
    data = _review_data(request, session_id)
    if not _can_reveal(data):
        raise HTTPException(403, "Your educator has not released this debrief.")
    return await _debrief(data)


@router.get("/teacher/sessions/{session_id}/debrief")
async def educator_debrief(request: Request, session_id: str) -> dict:
    return await _debrief(_review_data(request, session_id, teacher=True))


def _export_case(data: dict) -> tuple[dict, dict]:
    case = _session_case(data)
    said = _elicited(data, case)
    record = _student_chart(case)
    return {**case, "title": "Patient consultation", "medical_record": record,
            "facts": [f for f in case["facts"] if f["id"] in said]}, said


@router.get("/student/sessions/{session_id}/clinical-note")
def clinical_note(request: Request, session_id: str, format: Literal["sbar", "soap"] = "sbar") -> dict:
    data = _review_data(request, session_id)
    case, said = _export_case(data)
    case["facts"] = [{**fact, "value": fact["minimised"]} if said[fact["id"]] == "minimised" else fact
                     for fact in case["facts"]]
    return post_visit.build_clinical_note(
        case_id=data["case_id"], patient_id=data["persona_id"], facts_disclosed=list(said),
        history=data["transcript"], note_format=format, student_diagnosis=data["impression"],
        walked_out=data.get("completion_reason") == "walkout", case=case, persona=_session_persona(data),
    )


@router.get("/student/sessions/{session_id}/fhir")
def fhir_export(request: Request, session_id: str) -> dict:
    data = _review_data(request, session_id)
    case, said = _export_case(data)
    return fhir.bundle(case, list(said), said, data["impression"], now=datetime.fromisoformat(data["ended_at"]))


@router.get("/student/sessions/{session_id}/audio/{message_id}")
async def audio(request: Request, session_id: str, message_id: str) -> Response:
    with _db() as db:
        data = _load(db, session_id, _owner(request))
        cached = db.execute("SELECT data FROM patient_audio WHERE session_id = ? AND message_id = ?",
                            (session_id, message_id)).fetchone()
    utterance = next((message for message in data["transcript"]
                      if message["role"] == "patient" and message["id"] == message_id), None)
    if utterance is None:
        raise HTTPException(404, "Patient speech not found.")
    headers = {"Cache-Control": "private, max-age=600", "Vary": "Cookie"}
    if cached:
        return Response(cached["data"], media_type="audio/mpeg", headers=headers)
    if llm.fake():
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    persona = _session_persona(data)
    try:
        spoken = await llm.tts(utterance["text"], persona["voice"], persona["tts_instructions"])
    except httpx.HTTPError:
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    if not spoken:
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
    with _db(write=True) as db:
        db.execute("INSERT OR IGNORE INTO patient_audio VALUES (?, ?, ?)", (session_id, message_id, spoken))
    return Response(spoken, media_type="audio/mpeg", headers=headers)


@router.get("/teacher/sessions")
def teacher_sessions(request: Request) -> dict:
    require_educator(request)
    with _db() as db:
        rows = db.execute("SELECT id, data FROM consultations ORDER BY created_at DESC")
        return {"sessions": [_projection(row["id"], json.loads(row["data"]), teacher=True, summary=True)
                             for row in rows]}


@router.get("/teacher/sessions/{session_id}")
def teacher_session(request: Request, session_id: str) -> dict:
    require_educator(request)
    with _db() as db:
        data = _load(db, session_id, teacher=True)
    return _projection(session_id, data, teacher=True)


@router.patch("/teacher/sessions/{session_id}/feedback")
def teacher_feedback(request: Request, session_id: str, feedback: Feedback) -> dict:
    require_same_origin(request)
    require_educator(request)
    with _db(write=True) as db:
        data = _load(db, session_id, teacher=True)
        if data["status"] != "completed":
            raise HTTPException(409, "Wait for the consultation to finish before leaving feedback.")
        data["feedback"] = feedback.feedback.strip()
        _save(db, session_id, data)
    return _projection(session_id, data, teacher=True)
