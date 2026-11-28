"""HTTP routes for the patient engine (mounted by vip/server.py). Kept separate from server.py so the
engine can evolve without touching the main app file.

  POST /api/engine/turn          live voice: gate one doctor turn -> note + delivery plan (~1 ms of work)
  POST /api/engine/check         validate a spoken/written patient reply (deterministic)
  POST /api/engine/patient_turn  text mode: full loop (gate -> LLM -> validate -> retry/fallback -> ledger)
  GET  /api/engine/lint          case problems
"""

from __future__ import annotations

import logging
import re
import time

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from vip import access, agenda, avatar, bad_news, casting, companion, delivery, engine, fhir, inner_life, llm, prompts, validate

router = APIRouter()
log = logging.getLogger("vip.agenda")


class EngineTurn(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    question: str = ""
    interrupted: bool = False
    reply_gap_ms: int | None = None
    state: dict = {}        # engine.EngineState echoed by the client
    voice: dict = {}        # delivery.State echoed by the client (openers so far)
    visit: str = "fresh"    # "companion" = spouse in the room (vip/companion.py)


def _case(case_id: str, patient: str = "") -> dict:
    """The case as this patient persona lives it (vip/casting.py): own name, age, family, pronouns."""
    try:
        return casting.case_for(case_id, patient) if patient else prompts.load_case(case_id)
    except FileNotFoundError as e:
        raise HTTPException(404, f"no case {case_id}") from e


def _plan(patient: str, question: str, trust: float, voice: dict, jargon,
          traits: delivery.Traits | None = None, feats: dict | None = None) -> dict:
    """Delivery plan using the ENGINE's trust (empathy/jargon already counted there: no double count)."""
    t = traits if traits is not None else delivery.persona_traits(patient)
    f = feats if feats is not None else delivery.features(question, jargon)
    vs = delivery.State.from_dict(voice)
    vs.trust = trust
    return delivery.plan_turn(t, vs, feats={"sensitive": f["sensitive"], "empathy": False, "jargon": False})


@router.post("/api/engine/turn")
async def engine_turn(r: EngineTurn) -> dict:
    case = _case(r.case, r.patient)
    out = engine.turn(case, r.patient, r.state, r.question, r.interrupted, reply_gap_ms=r.reply_gap_ms)
    if r.visit == "companion":
        cnote, cids = companion.note(case, out["allowed"], {f["id"]: f for f in case["facts"]},
                                     out["state"].get("asked", {}), r.question)
        if cnote:
            out["note"] += "\n" + cnote
            for a in out["allowed"]:
                if a["id"] in cids:
                    a["variant"] = "true"
    # Voice has no reply to inspect yet: count what he is allowed to say as said (over-counts), so that
    # an admission is never walked back. Text mode records only what the reply discloses.
    for a in out["allowed"]:
        if out["state"]["said"].get(a["id"]) != "true":
            out["state"]["said"][a["id"]] = a["variant"]
    jargon = tuple(case["vocabulary"]["does_not_understand"])
    traits = delivery.persona_traits(r.patient)
    feats = delivery.features(r.question, jargon)
    out["plan"] = _plan(r.patient, r.question, out["state"]["trust"], r.voice, jargon, traits=traits, feats=feats)
    if r.visit != "results":
        try:
            persona = prompts.persona("patients", r.patient)
        except KeyError:
            persona = None
        if persona:
            ag = agenda.get(r.state, persona)       # from the mind step of the PREVIOUS turn (it runs in parallel)
            out["note"] += "\n\n" + agenda.block(ag, persona, out["state"]["trust"])
            out["state"]["agenda"] = ag
    bluffing = any(a["variant"] == "minimised" for a in out["allowed"])
    out["avatar"] = avatar.build_avatar_state(
        r.case, r.patient,
        state={"trust": out["state"]["trust"], "trust_vector": r.state.get("trust_vector"),
               "phase": "speaking", "turn": out["state"]["turn"]},
        question=r.question,
        opener=out["plan"]["opener"],
        fact_ids=[a["id"] for a in out["allowed"]],
        bluffing=bluffing,
        traits=traits,
        jargon_terms=jargon,
        feats=feats,
    )
    return out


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
    visit: str = "fresh"       # "results" = breaking-bad-news visit (vip/bad_news.py)


# Replies people really do repeat; anything else said twice word for word sounds scripted.
BACKCHANNEL = {"no", "yes", "yeah", "yep", "nope", "no no", "not really", "i dont know", "not sure", "mm hm",
               "mhm", "right", "okay", "ok", "sure", "i guess", "maybe", "sometimes", "no not really"}
_NORM_RE = re.compile(r"[a-z']+")
_SENT = re.compile(r"[^.!?]+[.!?]*")
# Stage directions the model sometimes writes ("*sigh*", "[laughs]", "(pauses)"): read aloud or shown, they break
# the illusion (wave-1 agents saw "*sigh* Uh, I smoke...").
_STAGE = re.compile(r"\*[^*\n]{1,40}\*|\[[^\]\n]{1,40}\]|\((?:sighs?|laughs?|chuckles?|pauses?|coughs?|shrugs?|nods?|smiles?|winces?)[^)]{0,30}\)", re.I)


def sanitize(text: str) -> str:
    t = _STAGE.sub(" ", text or "")
    t = re.sub(r"\s+", " ", t).strip()
    return t.lstrip(",;: ").strip()


_FILLERS = {"uh", "um", "umm", "er", "erm", "hmm", "hm", "well", "oh"}


def _norm(text: str) -> str:
    return " ".join(_NORM_RE.findall((text or "").lower()))


def _core(text: str) -> str:
    """Sentence minus leading fillers, for repeat checks: "Uh, I take the little tablets..." is the same
    line as "I take the little tablets..." (round 12, proud widow)."""
    w = _norm(text).split()
    while w and w[0] in _FILLERS:
        w.pop(0)
    return " ".join(w)


def _messages(history: list[dict]) -> list[dict]:
    return [{"role": "assistant" if h.get("role") == "patient" else "user", "content": h.get("text") or ""}
            for h in history]


@router.post("/api/engine/patient_turn")
async def engine_patient_turn(t: TextTurn) -> dict:
    t.history = [{"role": h.get("role", "doctor"), "text": h.get("text") or ""} for h in t.history]
    """Text-mode turn loop from the engine plan: gate -> one LLM call with ONLY allowed facts ->
    validator -> regenerate once -> fallback phrasing -> said ledger."""
    case = _case(t.case, t.patient)
    if t.visit == "results":
        case = bad_news.cast(case, t.patient)
    try:
        persona = prompts.persona("patients", t.patient)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    if not t.history:
        return {"speech": case["opening_line"], "fact_ids": [], "state": t.state, "problems": [], "ms": 0}
    question = next((h["text"] for h in reversed(t.history) if h["role"] == "doctor"), "")
    g = engine.turn(case, t.patient, t.state, question)
    companion_ids: list[str] = []
    if t.visit == "companion":
        cnote, companion_ids = companion.note(case, g["allowed"], {f["id"]: f for f in case["facts"]},
                                              g["state"].get("asked", {}), question)
        if cnote:
            g["note"] += "\n" + cnote
            for a in g["allowed"]:
                if a["id"] in companion_ids:       # the companion tells the real version: validator allows it
                    a["variant"], a["text"] = "true", next(f["value"] for f in case["facts"] if f["id"] == a["id"])
    if g.get("exit_action") == "walkout":
        av = avatar.build_avatar_state(
            t.case, t.patient,
            state={"trust": g["state"]["trust"], "phase": "speaking", "turn": g["state"]["turn"]},
            question=question, emotion="frustrated",
        )
        return {"speech": g["exit_line"], "fact_ids": [], "state": g["state"], "problems": [],
                "allowed": [], "withheld": [], "proximity": "walkout", "trust": g["state"]["trust"],
                "trust_delta": g["trust_delta"], "why": g["why"], "mood": g["mood"],
                "exit_action": "walkout", "exit_line": g["exit_line"], "avatar": av, "ms": 0}
    # Same ingredients as live voice, so text tests carry over: inner life + per-reply delivery plan.
    plan = _plan(t.patient, question, g["state"]["trust"], t.state.get("voice", {}),
                 case["vocabulary"]["does_not_understand"])
    if t.visit != "results":
        ag = agenda.get(t.state, persona)
        g["note"] += "\n\n" + agenda.block(ag, persona, g["state"]["trust"])
        g["state"]["agenda"] = ag
    said_lines = [h["text"] for h in t.history if h["role"] == "patient"]
    if len(t.history) > 2:            # the opening line may resurface later word for word (wave 2)
        said_lines.append(case.get("opening_line", ""))
    earlier = {_core(x) for x in said_lines}
    # Sentence-level too: round 11 heard "probably just too much screen time and stress, right?" come
    # back inside a longer reply, which the whole-line check could not see.
    earlier_sents = {s for x in said_lines for s in map(_core, _SENT.findall(x)) if len(s.split()) >= 4}
    used = []
    for fid in g["withheld"]:
        f = next((x for x in case["facts"] if x["id"] == fid), None)
        cov = (f or {}).get("cover") or ""
        if cov and any(_core(cov) in e or e in _core(cov) for e in earlier if e):
            used.append(f'- ! You already deflected {f.get("topic", fid)} with "{cov}". Do NOT say it again: deflect '
                        f'differently this time (change the subject, a shrug, "I\'d rather not get into that") or say less.')
    for a in g["allowed"]:
        if a["variant"] == "minimised" and any(_core(a["text"]) == e for e in earlier):
            used.append(f'- ! You already said "{a["text"]}". Say the same downplayed thing in NEW words (a shrug, '
                        f'"Not much, really."). Never repeat it word for word, never "like I said", never a number.')
    if used:
        g["note"] += "\n" + "\n".join(used)
    news = (bad_news.block(case, t.patient) if t.visit == "results"
            else companion.block(case) if t.visit == "companion" else "")
    system = (engine.instructions(case, persona) + news + inner_life.block(t.case, t.patient) + "\n\n"
              + g["note"] + "\n\n" + plan["directive"] + "\n\n" + prompts.TEXT_TURN_FORMAT)
    if companion_ids:                                   # last = most salient: the companion speaks first
        system += "\n\nTHIS REPLY: " + cnote
    priority = [ln[4:] for ln in g["note"].split("\n") if ln.startswith("- ! ")]
    if priority:                                        # rudeness / false premise / bundle / reassurance
        system += "\n\nMOST IMPORTANT FOR THIS REPLY:\n- " + "\n- ".join(priority)
    t0 = time.perf_counter()

    def issues(o: dict) -> list[str]:
        """Validator + two failure modes the stress test found: empty replies and word-for-word repeats."""
        sp = sanitize(o.get("speech") or "")
        o["speech"] = sp
        probs = validate.validate(sp, case, g["allowed"], g["state"]["said"], question)
        probs += validate.guarded_numbers(sp, case, g["allowed"], g["withheld"], g["state"]["said"])
        probs += validate.false_denials(sp, case)
        if t.visit == "results" and (w := bad_news.leaked_news(case, sp, t.history)):
            probs.append(f'you said the test result ("{w}") before the doctor told you; you do not know it yet')
        if t.visit != "results":
            probs += agenda.check(sp, doctor_lines_=agenda.doctor_lines(t.history), patient_lines_=agenda.patient_lines(t.history),
                                  case=case, allowed=g["allowed"], said=g["state"]["said"])
        if not sp:
            probs.append("empty reply")
        elif _core(sp) in earlier and _core(sp) not in BACKCHANNEL:   # "No." / "Not really." may recur
            probs.append(f'repeats an earlier line word for word ("{sp}"); say it differently')
        else:
            again = [s.strip() for s in _SENT.findall(sp) if _core(s) in earlier_sents]
            if again:
                probs.append(f'repeats a sentence you already said ("{again[0]}"); say something new or less')
        return probs

    out = await llm.chat_json(system, _messages(t.history))
    problems = issues(out)
    if problems and not llm.text_fake():
        retry = system + "\n\nYour previous draft broke these rules, fix them: " + "; ".join(problems)
        out = await llm.chat_json(retry, _messages(t.history))
        problems = issues(out)
        if problems:
            # Repair before giving up: keep the sentences that pass on their own (wave 1: canned non-answers like
            # "Hm. Hard to say." replaced whole replies that had one bad number in one sentence).
            kept = []
            for s in (x.strip() for x in _SENT.findall(out.get("speech") or "")):
                if not s:
                    continue
                bad = issues({"speech": s})
                if not bad:
                    kept.append(s)
                    continue
                # A sentence dropped for a hidden number gets the fact's own downplayed wording instead,
                # so the topic is still answered ("Now and then.") rather than silently skipped (wave 3).
                fid = next((m.group(1) for b in bad if (m := re.match(r"\[(\w+)\] no exact number", b))), None)
                f = next((x for x in case["facts"] if x["id"] == fid), None) if fid else None
                earned_f = fid and (g["state"]["said"].get(fid) == "true"
                                    or any(a["id"] == fid and a["variant"] == "true" for a in g["allowed"]))
                alt = "" if earned_f else ((f or {}).get("minimised") or (f or {}).get("cover") or "")
                said_before = _core(alt) in earlier or any(_core(x) in earlier_sents for x in _SENT.findall(alt))
                if alt and not said_before and alt not in kept:
                    kept.append(alt)
            fixed = {"speech": " ".join(kept), "fact_ids": out.get("fact_ids", [])}
            if kept and not issues(fixed):
                out, problems = fixed, problems + ["repaired: dropped the failing sentence(s)"]
            else:
                out = {"speech": validate.fallback(g["allowed"], earlier, key=_core),
                       "fact_ids": [a["id"] for a in g["allowed"]]}
    if g.get("exit_action") == "warn" and g.get("exit_line"):
        # The student must hear the last warning before a walk-out (wave 3: it was silently skipped).
        sp = out.get("speech") or ""
        if _core(g["exit_line"]) not in _core(sp):
            out["speech"] = (sp.rstrip() + " " + g["exit_line"]).strip()
    allowed_ids = {a["id"]: a["variant"] for a in g["allowed"]}
    said_now = [f for f in out.get("fact_ids", []) if f in allowed_ids]
    st = g["state"]
    st["voice"] = plan["state"]                      # delivery state (openers so far) rides along
    for f in said_now:                      # write-once: "true" never goes back to "minimised"
        if st["said"].get(f) != "true":
            st["said"][f] = allowed_ids[f]
    av = avatar.build_avatar_state(
        t.case, t.patient,
        state={"trust": st["trust"], "trust_vector": t.state.get("trust_vector"),
               "phase": "speaking", "turn": st["turn"]},
        question=question,
        fact_ids=said_now,
        bluffing=any(allowed_ids.get(f) == "minimised" for f in said_now),
    )
    closing = t.visit != "results" and (st.get("agenda") or {}).get("stage") == "closing"   # this reply IS his goodbye
    return {"speech": out.get("speech", ""), "closing": closing, "fact_ids": said_now, "state": st, "problems": problems,
            "allowed": g["allowed"], "withheld": g["withheld"], "proximity": g["proximity"],
            "trust": st["trust"], "trust_delta": g["trust_delta"], "why": g["why"],
            "mood": g["mood"], "exit_action": g["exit_action"], "exit_line": g["exit_line"],
            "avatar": av, "ms": round((time.perf_counter() - t0) * 1000)}


class MindReq(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    history: list[dict] = []   # the transcript up to and including the doctor's latest turn
    state: dict = {}           # the engine state (its "agenda" is what this call updates)
    trust: float | None = None


@router.post("/api/engine/mind")
async def engine_mind(r: MindReq) -> dict:
    """The patient's mind step: ONE fast structured call after every doctor turn, run IN PARALLEL with the reply
    (/api/engine/turn or /api/engine/patient_turn). It updates his agenda state for the NEXT reply and says whether he
    has something to add now (teach-back, closing line). vip/agenda.py."""
    try:
        persona = prompts.persona("patients", r.patient)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    hist = [{"role": h.get("role", "doctor"), "text": h.get("text") or ""} for h in r.history]
    t0 = time.perf_counter()
    res = await agenda.mind(r.state, persona, hist, r.trust if r.trust is not None else r.state.get("trust"))
    a = res["agenda"]
    return {"agenda": a, "follow_up": res["follow_up"], "done": a["done"], "stage": a["stage"],
            "needs": a["needs"], "outcome": agenda.outcome(a, r.state.get("trust")),
            "ms": round((time.perf_counter() - t0) * 1000)}


class Audit(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    history: list[dict] = []   # transcript BEFORE this reply
    reply: str = ""
    state: dict = {}


@router.post("/api/engine/audit")
async def engine_audit(c: Audit) -> dict:
    """Live voice cannot regenerate a spoken reply, so it is audited afterwards: invariant violations are
    logged as CRITICAL (the state in the note is what prevents them)."""
    case = _case(c.case, c.patient)
    said = (c.state or {}).get("said", {})
    problems = agenda.check(c.reply, doctor_lines_=agenda.doctor_lines(c.history), patient_lines_=agenda.patient_lines(c.history),
                            case=case, allowed=[], said=said)
    problems += validate.guarded_numbers(c.reply, case, [], [], said) + validate.false_denials(c.reply, case)
    for p in problems:
        log.critical("patient invariant violated (%s/%s): %s | reply=%r", c.case, c.patient, p, c.reply)
    return {"problems": problems, "critical": bool(problems)}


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
