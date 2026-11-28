"""ONE MIND per patient reply: THINK -> CHECK -> SPEAK.

One doctor turn -> at most one patient reply. A single LLM call sees the persona, the whole conversation, the facts the
gate (vip/engine.py) allows this turn and what he keeps to himself and why (motives from the persona, never hidden
values). It returns, in this order,

    {"feeling": "<a few words>", "thought": "<1-2 private sentences>", "say": "<aloud>", "leaving": "no|satisfied|fed_up"}

feeling first (the avatar can react while he is still thinking), thought before say. Then two hard checks in code on
"say" (vip/hardcheck.py): no medical fact outside the allowed facts, no confirming or denying a diagnosis he cannot know.
On failure: regenerate once with the reason, then a short in-character non-answer. Only then is anything spoken.

Leaving comes only from this pass: "satisfied" -> graceful close, "fed_up" -> walk-out; after that reply the visit is over
and no further patient reply is produced. No other call decides behaviour, no async state updates.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
from typing import AsyncIterator

from vip import bad_news, companion, engine, hardcheck, inner_life, llm, prompts

THINK_FORMAT = """THIS REPLY (everything below is about you, never read it out)
Reply ONLY with a JSON object whose keys come in exactly this order:
{"feeling": "a few plain words for how this lands on you right now", "thought": "one short private sentence: what you really think, which you do not say", "say": "what you say aloud", "leaving": "no"}
"leaving": "no" = you stay; "satisfied" = you have what you came for, or the doctor has wrapped up (said goodbye, thanked you for coming) and you have nothing more to ask, so your "say" is your goodbye; "fed_up" = you have had enough and walk out, your "say" is your parting words."""

_FEELING = re.compile(r'"feeling"\s*:\s*"((?:[^"\\]|\\.)*)"')


_KEY = os.urandom(32)


def sign(say: str) -> str:
    """Only a line that passed the hard checks gets a token; the TTS endpoint speaks nothing without one."""
    return hmac.new(_KEY, say.encode(), hashlib.sha256).hexdigest()[:32]


def verify(say: str, token: str) -> bool:
    return bool(say) and hmac.compare_digest(sign(say), token or "")


def trust_words(trust: float | None) -> str:
    t = 0.4 if trust is None else trust
    return ("you do not trust this doctor" if t < 0.25 else "you are wary of this doctor" if t < 0.45
            else "you are starting to trust this doctor" if t < 0.65 else "you trust this doctor")


def verbosity_words(persona: dict) -> str:
    """How much he says, from his own verbosity (persona vector), in words."""
    v = float((persona.get("vector") or {}).get("verbosity", 0.4))
    return ("You answer the ONE thing asked, in a few words, played down; you do not add anything unasked." if v <= 0.3 else
            "You talk readily and add detail and worries, but still only about what was asked." if v >= 0.65 else
            "You answer what was asked in a sentence or two, nothing more.")


def turn_block(case: dict, persona: dict, gate: dict, thoughts: list[str]) -> str:
    """What the gate allows now and what he keeps to himself, with the persona's own reason (never hidden values)."""
    facts = {f["id"]: f for f in case["facts"]}
    lines = ["WHAT YOU ARE BEING ASKED ABOUT RIGHT NOW (the gate matched it to these facts; say them in your own words, only the part asked):"]
    if gate["allowed"]:
        for a in gate["allowed"]:
            if a["variant"] == "minimised":
                lines.append(f'- you play this down, say only this much and never the opposite of the truth: "{a["text"]}"')
            else:
                lines.append(f"- {a['text']}")
    else:
        lines.append("- nothing specific is matched: answer only what was asked, briefly, from what you know about yourself.")
    lines.append("OTHER THINGS YOU KNOW (see above): only if the doctor asks about them; never volunteer them or list them.")
    lines.append(verbosity_words(persona))
    if gate["withheld"]:
        why = (persona.get("what_drives_them") or {}).get("why_they_hold_back", "")
        topics = "; ".join(engine.neutral_label(case, facts[w]) for w in gate["withheld"])
        covers = " / ".join(f'"{engine.cover_line(facts[w])}"' for w in gate["withheld"] if engine.cover_line(facts[w]))
        lines.append(f"WHAT YOU KEEP TO YOURSELF FOR NOW: {topics}." + (f" Why: {why}" if why else "")
                     + (f" If it comes up, stay vague, something like {covers}; never say no or nothing about it." if covers else ""))
    lines.append(f"How you feel about this doctor: {trust_words(gate['state']['trust'])}.")
    if thoughts:
        lines.append("What you thought earlier in this visit (private): " + " | ".join(thoughts[-3:]))
    return "\n".join(lines)


def _messages(history: list[dict]) -> list[dict]:
    return [{"role": "assistant" if h.get("role") == "patient" else "user", "content": h.get("text") or ""}
            for h in history if (h.get("text") or "") != "(enters)"]


def _clean(o: dict) -> dict:
    say = re.sub(r"\s+", " ", str(o.get("say") or "")).strip()
    say = re.sub(r"\*[^*\n]{1,40}\*|\[[^\]\n]{1,40}\]", " ", say).strip()
    leaving = str(o.get("leaving") or "no").lower()
    return {"feeling": re.sub(r"\d+", "", str(o.get("feeling") or "")).strip()[:80],
            "thought": str(o.get("thought") or "").strip()[:400], "say": say,
            "leaving": leaving if leaving in ("no", "satisfied", "fed_up") else "no"}


async def _think(system: str, msgs: list[dict], model: str | None, on_feeling=None) -> tuple[dict, dict]:
    """Stream the pass; call ``on_feeling`` the moment the feeling field is complete. Returns (object, timings ms)."""
    t0 = time.perf_counter()
    buf, first, t_feel = "", None, None
    async for delta in llm.chat_json_stream(system, msgs, temperature=0.8, max_tokens=300, model=model or llm.mind_model()):
        if first is None:
            first = (time.perf_counter() - t0) * 1000
        buf += delta
        if t_feel is None and (m := _FEELING.search(buf)):
            t_feel = (time.perf_counter() - t0) * 1000
            if on_feeling:
                on_feeling(re.sub(r"\d+", "", m.group(1)).strip())
    return llm.parse_json_reply(buf), {"first_token": round(first or 0), "feeling": round(t_feel or 0),
                                       "think": round((time.perf_counter() - t0) * 1000)}


async def run_turn(case: dict, patient: str, persona: dict, history: list[dict], state: dict | None, visit: str = "fresh",
                   case_id: str = "", model: str | None = None, memory_block: str = "") -> AsyncIterator[dict]:
    """The whole reply as events: {"type": "thinking"} at once, {"type": "feeling"} as soon as it exists, then
    {"type": "final", ...} with the checked "say". Nothing here speaks; the caller voices the final "say"."""
    yield {"type": "thinking"}
    st0 = engine.EngineState.from_dict(state)
    if st0.ended:                                           # the visit is over: no further reply, ever
        yield {"type": "final", "say": "", "ended": st0.ended, "leaving": st0.ended, "state": state, "problems": [],
               "allowed": [], "withheld": [], "thought": "", "feeling": "", "timings": {}}
        return
    question = next((h["text"] for h in reversed(history) if h.get("role") == "doctor"), "")
    doctor_text = " ".join(h["text"] for h in history if h.get("role") == "doctor")
    g = engine.turn(case, patient, state, question)
    block = turn_block(case, persona, g, g["state"].get("thoughts") or st0.thoughts)
    cnote, cids = "", []
    if visit == "companion":
        cnote, cids = companion.note(case, g["allowed"], {f["id"]: f for f in case["facts"]}, g["state"].get("asked", {}), question)
        for a in g["allowed"]:
            if a["id"] in cids:
                a["variant"], a["text"] = "true", next(f["value"] for f in case["facts"] if f["id"] == a["id"])
    extra = (bad_news.block(case, patient) if visit == "results" else companion.block(case) if visit == "companion" else "")
    system = (engine.instructions(case, persona) + extra + memory_block + inner_life.block(case_id or case.get("id", ""), patient) + "\n\n"
              + block + (("\n" + cnote) if cnote else "") + "\n\n" + THINK_FORMAT)
    msgs = _messages(history) or [{"role": "user", "content": "(the doctor looks at you)"}]
    feelings: list[str] = []
    out, timings = await _think(system, msgs, model, on_feeling=feelings.append)
    if feelings:
        yield {"type": "feeling", "feeling": feelings[0]}
    o = _clean(out)
    allowed, said = g["allowed"], g["state"]["said"]
    t1 = time.perf_counter()
    samples = persona.get("sample_lines") or []
    first_reply = not any(h.get("role") == "patient" and h.get("text") != case.get("opening_line") for h in history)
    chk = lambda say: (hardcheck.check(say, case, allowed, said, question, doctor_text, samples, case.get("opening_line", ""), first_reply)
                       if say else ["empty reply"])
    problems = chk(o["say"])
    first_problems, retried, fell_back = list(problems), False, False
    if problems and not llm.text_fake():
        retried = True
        retry = system + "\n\nYour last draft broke these rules, fix them: " + "; ".join(problems)
        o2, t2 = await _think(retry, msgs, model)
        timings["think"] += t2["think"]
        o = _clean(o2) | {"feeling": o["feeling"] or _clean(o2)["feeling"]}
        problems = chk(o["say"])
    if problems and not llm.text_fake():
        fell_back = True
        o["say"] = hardcheck.fallback([h["text"] for h in history if h.get("role") == "patient"])
        o["leaving"] = "no"
    timings["check"] = round((time.perf_counter() - t1) * 1000)
    st = g["state"]
    for a in allowed:                                       # what he may say counts as said (never walked back)
        if st["said"].get(a["id"]) != "true":
            st["said"][a["id"]] = a["variant"]
    st["thoughts"] = (st.get("thoughts") or [])[-5:] + ([o["thought"]] if o["thought"] else [])
    if o["leaving"] != "no":
        st["ended"] = o["leaving"]
    yield {"type": "final", **o, "say_token": sign(o["say"]) if o["say"] else "", "ended": st["ended"], "state": st, "allowed": allowed, "withheld": g["withheld"],
           "proximity": g["proximity"], "trust": st["trust"], "trust_delta": g["trust_delta"], "why": g["why"],
           "problems": [] if not fell_back else ["fell back: " + "; ".join(problems)], "first_draft_problems": first_problems,
           "retried": retried, "fell_back": fell_back, "timings": timings}


async def reply(case: dict, patient: str, persona: dict, history: list[dict], state: dict | None, visit: str = "fresh",
                case_id: str = "", model: str | None = None, memory_block: str = "") -> dict:
    """Non-streaming convenience: the final event."""
    final = {}
    async for ev in run_turn(case, patient, persona, history, state, visit, case_id, model, memory_block):
        if ev["type"] == "final":
            final = ev
    return final
