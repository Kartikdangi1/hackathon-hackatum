"""HTTP routes for the patient engine (mounted by vip/server.py). Kept separate from server.py so the
engine can evolve without touching the main app file.

  POST /api/engine/turn          live voice: gate one doctor turn -> note + delivery plan (~1 ms of work)
  POST /api/engine/check         validate a spoken/written patient reply (deterministic)
  POST /api/engine/patient_turn  text mode: full loop (gate -> LLM -> validate -> retry/fallback -> ledger)
  GET  /api/engine/lint          case problems
"""

from __future__ import annotations

import re
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from vip import avatar, casting, delivery, engine, inner_life, llm, prompts, validate

router = APIRouter()


class EngineTurn(BaseModel):
    case: str = "chest_pain"
    patient: str = "downplayer"
    question: str = ""
    interrupted: bool = False
    fresh: str | None = None  # only the words added since the last applied turn (mood counts these, not `question`)
    state: dict = {}        # engine.EngineState echoed by the client
    voice: dict = {}        # delivery.State echoed by the client (openers so far)


def _case(case_id: str, patient: str = "") -> dict:
    """The case as this patient persona lives it (vip/casting.py): own name, age, family, pronouns."""
    try:
        return casting.case_for(case_id, patient) if patient else prompts.load_case(case_id)
    except FileNotFoundError as e:
        raise HTTPException(404, f"no case {case_id}") from e


def _plan(patient: str, question: str, trust: float, voice: dict, jargon,
          traits: delivery.Traits | None = None, feats: dict | None = None, free: bool = False) -> dict:
    """Delivery plan using the ENGINE's trust (empathy/jargon already counted there: no double count)."""
    t = traits if traits is not None else delivery.persona_traits(patient)
    f = feats if feats is not None else delivery.features(question, jargon)
    vs = delivery.State.from_dict(voice)
    vs.trust = trust
    return delivery.plan_turn(t, vs, feats={"sensitive": f["sensitive"], "empathy": False, "jargon": False}, free=free)


@router.post("/api/engine/turn")
async def engine_turn(r: EngineTurn) -> dict:
    case = _case(r.case, r.patient)
    out = engine.turn(case, r.patient, r.state, r.question, r.interrupted, fresh=r.fresh)
    if out["left"]:                         # server-decided walk-out: the client cancels, plays the exit clip, stops
        return out
    # Voice has no reply to inspect yet: count what he is allowed to say as said (over-counts), so that
    # an admission is never walked back. Text mode records only what the reply discloses.
    for a in out["allowed"]:
        if out["state"]["said"].get(a["id"]) != "true":
            out["state"]["said"][a["id"]] = a["variant"]
    jargon = tuple(case["vocabulary"]["does_not_understand"])
    traits = delivery.persona_traits(r.patient)
    feats = delivery.features(r.question, jargon)
    out["plan"] = _plan(r.patient, r.question, out["state"]["trust"], r.voice, jargon, traits=traits, feats=feats,
                        free=engine.free_length(out))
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


_NORM_RE = re.compile(r"[a-z']+")
_SENT = re.compile(r"[^.!?]+[.!?]*")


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
    try:
        persona = prompts.persona("patients", t.patient)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    if not t.history:
        return {"speech": case["opening_line"], "fact_ids": [], "state": t.state, "problems": [], "ms": 0}
    question = next((h["text"] for h in reversed(t.history) if h["role"] == "doctor"), "")
    g = engine.turn(case, t.patient, t.state, question)
    if g["left"]:                           # walked out: the scripted exit line, no model call
        return {"speech": "" if t.state.get("left") else g["mood"]["exit_line"],    # the exit line once; silence after
                "fact_ids": [], "state": g["state"], "problems": [], "left": True,
                "mood": g["mood"], "allowed": [], "withheld": [], "proximity": "left", "trust": g["state"]["trust"],
                "ms": 0}
    # Same ingredients as live voice, so text tests carry over: inner life + per-reply delivery plan.
    plan = _plan(t.patient, question, g["state"]["trust"], t.state.get("voice", {}),
                 case["vocabulary"]["does_not_understand"], free=engine.free_length(g))
    system = (engine.instructions(case, persona) + inner_life.block(t.case, t.patient) + "\n\n"
              + g["note"] + "\n\n" + plan["directive"] + "\n\n" + prompts.TEXT_TURN_FORMAT)
    t0 = time.perf_counter()
    earlier = {_core(h["text"]) for h in t.history if h["role"] == "patient"}
    # Sentence-level too: round 11 heard "probably just too much screen time and stress, right?" come
    # back inside a longer reply, which the whole-line check could not see.
    earlier_sents = {s for h in t.history if h["role"] == "patient" for s in map(_core, _SENT.findall(h["text"]))
                     if len(s.split()) >= 4}

    def issues(o: dict) -> list[str]:
        """Validator + two failure modes the stress test found: empty replies and word-for-word repeats."""
        sp = (o.get("speech") or "").strip()
        probs = validate.validate(sp, case, g["allowed"], g["state"]["said"], question, g["zone"], g["kind"])
        if not sp:
            probs.append("empty reply")
        elif g["zone"] == "medical" and len(sp.split()) > (cap := max(14 if any(a["variant"] == "true" for a in g["allowed"]) else 8,
                                                                       2 * plan.get("words", 99))):
            # Length is style, but a medical answer far over its sampled target is the bot tell the PriMock57 comparison measures.
            # Enforced here (text path); live voice only gets the directive.
            probs.append(f"too long: that was {len(sp.split())} words. Give the SAME answer in at most {cap - 2} words, nothing extra")
        elif _core(sp) in earlier:
            probs.append(f'repeats an earlier line word for word ("{sp}"); say it differently')
        else:
            again = [s.strip() for s in _SENT.findall(sp) if _core(s) in earlier_sents]
            if again:
                probs.append(f'repeats a sentence you already said ("{again[0]}"); say something new or less')
        return probs

    out = await llm.chat_json(system, _messages(t.history))
    problems, repaired = issues(out), False
    if problems and not llm.text_fake():
        retry = system + "\n\nYour previous draft broke these rules, fix them: " + "; ".join(problems)
        out = await llm.chat_json(retry, _messages(t.history))
        problems = [x for x in issues(out) if not x.startswith("too long")]     # length is soft: after one retry, keep the answer
        if problems and g["zone"] in engine.FREE_ZONES:
            # A free-zone answer failed twice (empty, repeated, cover line): one more, hotter attempt before repairing or canning.
            out = await llm.chat_json(retry, _messages(t.history), temperature=1.0)
            problems = issues(out)
        if problems:
            # Repair before canning: drop only the sentences that break zone 1 or repeat an earlier one, keep the rest.
            fixed = validate.repair(out.get("speech") or "", case, g["allowed"], g["state"]["said"], question, g["zone"], g["kind"])
            fixed = " ".join(x.strip() for x in _SENT.findall(fixed) if x.strip() and _core(x) not in earlier_sents)
            if len(fixed.split()) >= 2 and _core(fixed) not in earlier and not issues({"speech": fixed}):
                out, problems, repaired = {**out, "speech": fixed}, [], True
            else:
                out = {"speech": validate.fallback(g["allowed"], earlier), "fact_ids": [a["id"] for a in g["allowed"]]}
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
    return {"speech": out.get("speech", ""), "fact_ids": said_now, "state": st, "problems": problems,
            "allowed": g["allowed"], "withheld": g["withheld"], "proximity": g["proximity"],
            "trust": st["trust"], "avatar": av, "mood": g["mood"], "kind": g["kind"], "zone": g["zone"], "repaired": repaired, "left": False, "ms": round((time.perf_counter() - t0) * 1000)}
