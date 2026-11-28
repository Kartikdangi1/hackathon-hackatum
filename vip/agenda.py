"""The patient's own agenda: he runs his side of the consultation like a real person.

Principle: CODE HOLDS THE TRUTH (what he may reveal, what he cannot know, what was said, his current state).
THE MODEL HOLDS THE PERSON (how he reads the doctor, what he feels, how he words it). No keyword-triggered
behaviour and no exits by keyword: the model reads the doctor, the code keeps the books.

State (``state["agenda"]``, JSON, echoed by the client like the rest of the engine state):
  needs      five universal needs, each 0..1 satisfied: understand (what is wrong) / accept (the doctor's
             explanation against his own theory) / plan (what happens next) / life (driving, work, family, home)
             / safe (safe to go home). Weights per persona come from his own fields (derive_weights).
  dx         what the doctor said he thinks it is (the doctor's own words), reason / accepted / doubt
  plan       what the doctor actually told him to do (doctor's words, verified) and how clearly it came across
  feeling    plain words, never numbers
  done       "not yet" | "yes" | "giving up"

After every doctor turn ONE fast structured call (``mind``) runs IN PARALLEL with the reply (it updates the
state for the NEXT reply, so reply latency does not grow). The code turns its categorical answers into numbers.

Phase 2: before closing he says the plan back in his own words (teach-back), built only from what the doctor
said; a clear explanation gives a correct summary, a poor one a wrong or incomplete one.
Phase 3: ``outcome`` feeds vip/post_visit.py.
"""

from __future__ import annotations

import json
import re
from typing import Any

from vip import leakcheck, llm, prompts

NEEDS = ("understand", "accept", "plan", "life", "safe")
LEVEL = {"none": 0.0, "some": 0.5, "fully": 1.0}
GAIN = 0.7                       # a turn that fully answers a need moves it this far
DONE_AT = 0.72                   # weighted coverage at which he has what he came for
MAX_TURNS_OPEN = 30

# ---------------------------------------------------------------- weights from his own fields
# Generic English cue families (not per persona): which need does a line of his own character text speak to?
CUES = {
    "life": r"\bdriv|licen[cs]e|\bwork|\bjob|\bshift|stairs|\bflat\b|\balone\b|independen|manage|famil|daughter|\bson\b|"
            r"\bbaby\b|grand|choir|\bmoney|\brent\b|school|\bchild|\bkids\b|\blift\b|\bhome\b|\bcare\b",
    "safe": r"serious|worse|\bdie|death|honest|\bsafe|hospital|admit|what if|scare|terrif|\bworr|ambulance|emergency|"
            r"won'?t be there",
    "plan": r"what happens|what now|what to do|what do i|\bnext\b|tablet|medicine|treat|\btest|referral|\bscan|"
            r"prescri|a note\b",
    "understand": r"what it is|what'?s wrong|straight|tell (him|her|me)|explain|know what|diagnos|\bis it\b",
}
LIFE_CUE = re.compile(CUES["life"], re.I)


def _cue_hits(text: str, need: str) -> int:
    return len(re.findall(CUES[need], text or "", re.I))


def stakes(persona: dict) -> dict:
    """The persona's own lines, by need: what he wants, what he is afraid of, what he will ask."""
    wd = persona.get("what_drives_them") or {}
    asks = list(wd.get("will_ask") or [])
    return {"wants": wd.get("wants", ""), "afraid": wd.get("afraid_of", ""), "asks": asks,
            "theory": persona.get("own_theory", ""),
            "life_asks": [a for a in asks if LIFE_CUE.search(a)]}


def anxiety(persona: dict) -> float:
    return float((persona.get("vector") or {}).get("anxiety", 0.3))


def derive_weights(persona: dict) -> dict:
    """Need weights (sum 1) from what_drives_them, own_theory and vector.anxiety. No hand-written per-persona
    behaviour: heavier life impact for a man whose licence is at stake, a bottomless safe-to-go-home need for an
    anxious one (anxiety also slows how fast reassurance fills it, see ``apply_mind``)."""
    s = stakes(persona)
    w = {n: 0.5 for n in NEEDS}
    for need in ("life", "safe", "plan", "understand"):
        w[need] += 0.3 * _cue_hits(s["wants"] + " " + " ".join(s["asks"]), need)
        w[need] += 0.15 * _cue_hits(s["afraid"], need)
    w["safe"] += 0.8 * anxiety(persona)
    if s["theory"]:
        w["accept"] += 0.3
    tot = sum(w.values())
    return {n: round(v / tot, 3) for n, v in w.items()}


def explain_weights(persona: dict) -> str:
    w = derive_weights(persona)
    s = stakes(persona)
    return (f"{persona.get('name') or persona['id']}: " + ", ".join(f"{n} {w[n]:.2f}" for n in NEEDS)
            + f"  (anxiety {anxiety(persona):.2f}; wants: {s['wants']!r}; afraid: {s['afraid']!r})")


# ---------------------------------------------------------------- state
def new_state(persona: dict | None = None) -> dict:
    persona = persona or {}
    return {"needs": {n: 0.0 for n in NEEDS}, "w": derive_weights(persona) if persona else {n: 0.2 for n in NEEDS},
            "dx": "", "reason": False, "accepted": False, "doubt": 0, "feeling": "", "plan": [],
            "dismissive": 0, "wrap": 0, "dturns": 0, "done": "not yet", "closing_line": "",
            "stage": "talk", "teach": {"text": "", "grade": "", "attempts": 0, "corrected": False},
            "curve": [], "last_meaning": ""}


def get(state: dict | None, persona: dict | None = None) -> dict:
    a = (state or {}).get("agenda") or {}
    return {**new_state(persona), **a} if a else new_state(persona)


def coverage(a: dict) -> float:
    w, n = a["w"], a["needs"]
    return round(sum(w[k] * n.get(k, 0.0) for k in NEEDS) / max(1e-9, sum(w.values())), 3)


def pressing(a: dict) -> str:
    """The need most pressing now: weight x what is still open, among the needs his stage lets him care about."""
    eligible = ["understand"]
    if a["dx"]:
        eligible.append("accept")
    if a["accepted"]:
        eligible += ["plan", "life", "safe"]
    elif a["dx"]:
        eligible += ["life", "safe"]
    scored = {n: a["w"][n] * (1.0 - a["needs"].get(n, 0.0)) for n in set(eligible)}
    return max(scored, key=scored.get)


def trust_words(trust: float | None) -> str:
    t = 0.4 if trust is None else trust
    return ("you do not trust this doctor" if t < 0.25 else "you are wary of this doctor" if t < 0.45
            else "you are starting to trust this doctor" if t < 0.65 else "you trust this doctor")


# ---------------------------------------------------------------- text helpers
_W = re.compile(r"[a-z0-9']+")
_STOP = leakcheck.STOP


def _norm(s: str) -> list[str]:
    return _W.findall((s or "").lower())


def doctor_lines(history: list[dict]) -> list[str]:
    return [h.get("text") or "" for h in history if h.get("role") == "doctor" and (h.get("text") or "") != "(enters)"]


def patient_lines(history: list[dict]) -> list[str]:
    return [h.get("text") or "" for h in history if h.get("role") == "patient"]


def in_text(quote: str, text: str, need: float = 0.7) -> bool:
    """Is (most of) ``quote`` really in ``text``? Words in order are not required, only that they are there."""
    q = [w for w in _norm(quote) if w not in _STOP]
    if not q:
        return False
    have = set(_norm(text))
    return sum(w in have for w in q) / len(q) >= need


def _plain(s: str) -> str:
    return re.sub(r"\d+(\.\d+)?", "", s or "").strip()           # feelings in words, never numbers


# ---------------------------------------------------------------- the mind step
MIND_SYSTEM = """You are the inner reading of a PATIENT during a doctor's consultation. You do not speak for him. After the
doctor's latest turn you report, as structured data, how this particular person took it. Be honest about what the doctor
actually said: only the doctor's own words count, nothing he might have meant.

THE PATIENT
{who}
Right now {trust}.
What he wants from this visit: {wants}
What he is afraid of: {afraid}
His own theory of what it is: {theory}
How he reacts: {react}

WHAT HAS HAPPENED SO FAR
{state}

Reply ONLY with JSON:
{{"meaning": "what the doctor meant, one short sentence",
  "dx_said": "the doctor's OWN words naming what he thinks it is or might be (a name for the problem, not an instruction or a plan; '' if he has not, or if nothing new)",
  "reason_given": true|false  (did the doctor give any reason or explanation for that, in his own words, so far),
  "accepted": "yes"|"no"|"unsure"  (does this patient now go along with the doctor's explanation, even grudgingly? A patient cannot check a diagnosis: once the doctor has given any reason he accepts in his own way; doubt is a short question or two, not something the doctor must win),
  "feeling": "how he feels right now, a few plain words, from his stakes, his way of coping and how much he trusts the doctor (no numbers)",
  "addressed": {{"understand": "none|some|fully", "accept": "none|some|fully", "plan": "none|some|fully", "life": "none|some|fully", "safe": "none|some|fully"}}  (how much the doctor's LAST turn gave HIM on each: understand = what is wrong; accept = an explanation he can take on board; plan = what happens next: medicine, test, referral; life = what it means for driving, work, family, home; safe = whether it is safe to go home and what to watch for),
  "plan_items": [{{"item": "what he was told to do, in a few lay words", "quote": "the doctor's exact words for it", "clarity": "clear|vague|lost"}}]  (only NEW instructions in the last turn; clear = plain words he could repeat; vague = abstract, hurried or in jargon; lost = he would not have caught it),
  "dismissive": true|false  (did the doctor brush him off, ignore him or talk over his concern),
  "wrapping_up": true|false  (is the doctor ending the visit),
  "teach_reaction": "none|confirmed|corrected"  (only if he just said the plan back: did the doctor confirm it or correct it),
  "done": "yes"|"not yet"|"giving up"  (yes = he has what he came for and would leave: he understands, accepts, knows what happens next, his own question is answered and he feels safe enough to go home; giving up = the doctor never explains or is dismissive and he will leave unconvinced),
  "closing_line": "if done is not 'not yet': ONE short line in his own voice to end the visit ('Right. Thanks, doc.' when satisfied; polite but unconvinced when giving up: 'I'll think about it. Thanks.'), else ''"}}"""

META = re.compile(r"as an ai|language model|i'?m here to help|how (can|may) i (help|assist)|is there anything else (i can|you)|"
                  r"feel free to|let me know if|i hope (this|that) helps|great question|happy to help|i understand your concern|"
                  r"as your (assistant|patient simulator)", re.I)
CLOSERS = ["Right. Thanks, doc.", "Okay. Thanks.", "Alright. Thank you, doctor.", "Right. Well. Thanks."]
GIVE_UPS = ["I'll think about it. Thanks.", "Hm. I'll think about it. Thank you.", "Right. I'll think it over. Thanks."]


def _state_words(a: dict, persona: dict) -> str:
    plan = "; ".join(f"{p['item']} ({p['clarity']})" for p in a["plan"]) or "nothing yet"
    return "\n".join([
        f"The doctor has said what he thinks it is: {a['dx']!r}" if a["dx"] else "The doctor has not yet said what he thinks it is.",
        f"A reason was given: {'yes' if a['reason'] else 'no'}. The patient has accepted it: {'yes' if a['accepted'] else 'not yet'}.",
        f"What the doctor has told him to do so far: {plan}.",
        f"He felt: {a['feeling'] or 'unsettled'}.",
        ("He just said the plan back to the doctor in his own words: " + a["teach"]["text"]) if a["stage"] == "teachback" else ""])


def _mind_prompt(a: dict, persona: dict, trust: float | None) -> str:
    s = stakes(persona)
    who = (f"{persona.get('name') or persona.get('label') or persona['id']}, {persona.get('age', '')}, "
           f"{persona.get('job', '')}. {persona.get('style', '')} Health literacy: {persona.get('health_literacy', '')}")
    return MIND_SYSTEM.format(who=who, trust=trust_words(trust), wants=s["wants"] or "to know what is wrong",
                              afraid=s["afraid"] or "that it is serious", theory=s["theory"] or "none in particular",
                              react=persona.get("how_they_react", ""), state=_state_words(a, persona))


def mind_offline(history: list[dict], a: dict) -> dict:
    """Deterministic stand-in for the model (tests, no key). Crude on purpose: it only exercises the plumbing."""
    docs = doctor_lines(history)
    last = docs[-1] if docs else ""
    low = last.lower()
    dx = re.search(r"(it could be|could be|might be|i think it'?s|it'?s probably|sounds like|looks like|your heart|cancer|angina)[^.?!]*", low)
    reason = bool(re.search(r"because|since |that'?s why|which is why|given that|due to|the reason|based on|fits with", low))
    plan = re.findall(r"[^.?!]*(?:tablet|medicine|spray|prescri|test|ecg|scan|blood|refer|appointment|come back|follow-?up|stop |avoid)[^.?!]*", low)
    life = bool(re.search(r"driv|work|shift|job|licen|stairs|home|school|choir", low))
    safe = bool(re.search(r"emergency|999|ambulance|worse|come straight|call us|safe|nothing to worry", low))
    wrap = bool(re.search(r"goodbye|take care|that'?s all|see you", low))
    dismissive = bool(re.search(r"nothing to worry|just stress|you'?re fine|don'?t worry about|waste", low)) and not reason
    accepted = bool((dx or a["dx"]) and (reason or a["reason"]))
    lv = lambda b: "some" if b else "none"
    out = {"meaning": last[:80], "dx_said": dx.group(0).strip() if dx else "", "reason_given": reason or a["reason"],
           "accepted": "yes" if accepted else "no", "feeling": "uneasy",
           "addressed": {"understand": lv(bool(dx)), "accept": lv(reason), "plan": lv(bool(plan)),
                         "life": lv(life), "safe": lv(safe)},
           "plan_items": [{"item": p.strip()[:60], "quote": p.strip(), "clarity": "clear"} for p in plan][:3],
           "dismissive": dismissive, "wrapping_up": wrap, "teach_reaction": "none", "done": "not yet", "closing_line": ""}
    if a["stage"] == "teachback":
        out["teach_reaction"] = "corrected" if re.search(r"no,|not quite|actually|wrong|that'?s not", low) else "confirmed"
    return out


async def mind(state: dict, persona: dict, history: list[dict], trust: float | None = None) -> dict:
    """One structured call about the doctor's latest turn -> the updated agenda (and a follow-up line, if due)."""
    a = get(state, persona)
    docs = doctor_lines(history)
    if not docs or a["dturns"] >= len(docs):                          # nothing new (or this turn was already read)
        return {"agenda": a, "follow_up": None, "raw": {}}
    if llm.text_fake():
        raw = mind_offline(history, a)
    else:
        tail = [{"role": "user", "content": "\n".join(
            ("PATIENT: " if h.get("role") == "patient" else "DOCTOR: ") + (h.get("text") or "")
            for h in history[-10:]) + "\n\nReport on the doctor's LAST turn now."}]
        try:
            raw = await llm.chat_json(_mind_prompt(a, persona, trust), tail, temperature=0.2, max_tokens=420)
        except Exception:                                     # noqa: BLE001 - a failed mind step must not stop the visit
            raw = mind_offline(history, a)
    before = a["stage"]
    a = apply_mind(a, raw, history, persona)
    follow = None
    if a["stage"] == "teachback" and not a["teach"]["text"]:
        a["teach"]["text"] = await teachback(a, persona, history)
        a["teach"]["attempts"] += 1
        a["teach"]["grade"] = await grade_teachback(a, a["teach"]["text"])
        follow = {"kind": "teachback", "speech": a["teach"]["text"]}
    elif a["stage"] == "closing" and before != "closing":
        # If the doctor was himself saying goodbye, the reply to it already was the patient's goodbye: just end.
        follow = {"kind": "closing" if a["done"] == "yes" else "giving_up",
                  "speech": "" if (raw.get("wrapping_up") and a["done"] == "yes") else a["closing_line"]}
    return {"agenda": a, "follow_up": follow, "raw": raw}


def apply_mind(a: dict, raw: dict, history: list[dict], persona: dict) -> dict:
    """The code keeps the books: the model's categorical answers become numbers, guarded."""
    a = json.loads(json.dumps(a))
    docs = doctor_lines(history)
    last = docs[-1] if docs else ""
    a["dturns"] = len(docs)
    a["last_meaning"] = _plain(str(raw.get("meaning", "")))[:160]
    dx = str(raw.get("dx_said") or "").strip()
    if dx and in_text(dx, last, 0.5):                                # only the doctor's actual words
        if a["dx"] and not in_text(dx, a["dx"], 0.8):
            a["reason"], a["accepted"], a["doubt"] = False, False, 0  # he changed his mind: a new claim to weigh
        a["dx"] = dx[:140]
    if a["dx"]:
        a["reason"] = a["reason"] or bool(raw.get("reason_given"))
        if a["reason"] or str(raw.get("accepted", "")).lower() == "yes":
            a["accepted"] = True
        elif not a["accepted"]:
            a["doubt"] += 1          # each doctor turn since he named it, without a reason, is one more "why?"
    a["feeling"] = _plain(str(raw.get("feeling") or a["feeling"]))[:120]
    a["dismissive"] = a["dismissive"] + 1 if raw.get("dismissive") else 0
    wrap = bool(raw.get("wrapping_up"))
    a["wrap"] = a["wrap"] + 1 if wrap else 0
    adr = raw.get("addressed") or {}
    slow = 1.0 - 0.7 * anxiety(persona)                              # reassurance fills an anxious patient slowly
    for n in NEEDS:
        if n == "accept":
            continue
        lv = LEVEL.get(str(adr.get(n, "none")).lower(), 0.0)
        a["needs"][n] = round(min(1.0, a["needs"][n] + GAIN * lv * (slow if n == "safe" else 1.0)), 3)
    a["needs"]["accept"] = 1.0 if a["accepted"] else min(a["needs"]["accept"], 0.4 if a["dx"] else 0.0)
    for it in raw.get("plan_items") or []:                           # built only from the doctor's actual words
        quote, item = str(it.get("quote", "")), str(it.get("item", "")).strip()
        clarity = str(it.get("clarity", "vague")).lower()
        if item and in_text(quote, last, 0.7) and clarity in ("clear", "vague", "lost") \
                and not any(in_text(item, p["item"], 0.8) for p in a["plan"]):
            a["plan"].append({"item": item[:80], "quote": quote[:160], "clarity": clarity})
    a["curve"] = (a.get("curve") or []) + [dict(a["needs"], t=len(docs))]
    # ---- teach-back reaction (Phase 2)
    if a["stage"] == "teachback":
        a["stage"] = "talk"
        if str(raw.get("teach_reaction", "none")).lower() == "corrected":
            a["teach"]["corrected"] = True
            for p in a["plan"]:                                       # the doctor said it again, plainly
                p["clarity"] = "clear"
            a["teach"]["text"] = ""                                   # he says it back once more
        else:
            a["teach"]["done"] = True
    # ---- done? the model proposes, the code decides
    cov = coverage(a)
    llm_done = str(raw.get("done", "not yet")).lower()
    # An accepting patient whose doctor keeps wrapping up leaves with whatever he understood (the teach-back then shows
    # how much that was); only a patient who never accepted, or was brushed off, leaves unconvinced.
    enough = a["accepted"] and ((cov >= DONE_AT and a["needs"]["plan"] >= 0.5) or (a["wrap"] >= 2 and a["plan"]))
    unconvinced = (a["dismissive"] >= 2 or (a["dx"] and not a["accepted"] and a["doubt"] >= 3)
                   or (a["wrap"] >= 2 and not a["accepted"]) or (llm_done == "giving up" and a["dturns"] >= 4
                                                          and (a["dismissive"] or wrap or a["doubt"] >= 2)))
    if enough and (llm_done == "yes" or wrap or a["dturns"] >= MAX_TURNS_OPEN):
        a["done"] = "yes"
    elif unconvinced and a["dturns"] >= 3:
        a["done"] = "giving up"
    else:
        a["done"] = "not yet"
    line = str(raw.get("closing_line") or "").strip()
    if not line or META.search(line) or len(line.split()) > 14:
        line = ""
    if a["done"] == "yes":
        if (not a["teach"].get("done") and a["stage"] == "talk" and a["plan"] and not a["teach"].get("text")
                and a["teach"]["attempts"] < 2):
            a["stage"] = "teachback"                                  # say it back before leaving
            a["done"] = "not yet"
        elif a["stage"] == "talk":
            a["stage"] = "closing"
            a["closing_line"] = line or CLOSERS[a["dturns"] % len(CLOSERS)]
    elif a["done"] == "giving up" and a["stage"] != "closing":
        a["stage"] = "closing"
        a["closing_line"] = line or GIVE_UPS[a["dturns"] % len(GIVE_UPS)]
    return a


# ---------------------------------------------------------------- what the reply model is told
NEED_WORDS = {
    "understand": "what is actually wrong with you",
    "accept": "whether what the doctor says fits what you thought yourself",
    "plan": "what happens now: a medicine, a test, who you see next",
    "life": "what this means for your own life",
    "safe": "whether it is safe to go home and what could go wrong",
}


def block(a: dict, persona: dict, trust: float | None = None) -> str:
    """Plain words, no numbers: where he is in the visit and what is on his mind. The model decides what to say."""
    s_ = stakes(persona)
    lines = ["WHERE YOU ARE IN THIS VISIT (about you, in plain words; never read it out):"]
    if a["dx"]:
        lines.append(f"- The doctor has told you what he thinks it is: \"{a['dx']}\". You cannot know whether he is right.")
        if a["accepted"]:
            lines.append("- You have taken it on board, in your own way. Do not argue it again; carry on to what it means for you.")
        elif a["doubt"] >= 2:
            lines.append("- You have asked why already and he has not explained. Do not ask again; stay polite and unconvinced.")
        else:
            lines.append("- He has not said why. Ask why in one short question (never say it is or is not what you have).")
    else:
        lines.append("- The doctor has not yet told you what he thinks is wrong.")
    if a["plan"]:
        lines.append("- What the doctor has told you to do (only his words, no more): "
                     + "; ".join(f"\"{p['quote']}\"" for p in a["plan"][-4:]) + ".")
    else:
        lines.append("- The doctor has not told you yet what happens next. You know no medicine, test or dose until he says so.")
    if a["feeling"]:
        lines.append(f"- You feel: {a['feeling']}. {trust_words(trust).capitalize()}.")
    need = pressing(a)
    own = ""
    mine = [x for x in s_["asks"] if need in CUES and re.search(CUES[need], x, re.I)]
    if mine:
        own = f" (in your own words, something like: \"{mine[0]}\")"
    lines.append(f"- Most on your mind now: {NEED_WORDS[need]}{own}.")
    if a["stage"] == "teachback":
        lines.append("- You have just said back, in your own words, what you understood you have to do. The doctor is answering that now: "
                     "if he corrects you, take the correction on board; if he confirms, relax.")
    if a["stage"] == "closing":
        lines.append("- You are done here. Close the visit in your own words, briefly, without new questions.")
    return "\n".join(lines)


# ---------------------------------------------------------------- Phase 2: teach-back
TEACH_SYSTEM = """You are {name}, a patient, about to leave the doctor. Say back, in your own words and in ONE or TWO short spoken
sentences, what you understood you have to do. Use ONLY the notes below: they are what the doctor actually told you, and
how well each thing came across. Say CLEAR things plainly and correctly. For a VAGUE thing you caught only the gist, in
everyday words, and you do not remember the technical words ("some kind of tablet for the heart... every day, I think?"):
never repeat a technical word you were not given plainly. A LOST thing you do not know: leave it out, or get it a little
wrong the way a person would who half-heard it ("So... tablet when it hurts?"). Never add anything the doctor did not say:
no medicine or dose he did not name. Speak as yourself: {style}
{notes}
Reply ONLY with JSON: {{"speech": "..."}}"""


async def teachback(a: dict, persona: dict, history: list[dict]) -> str:
    notes = "\n".join(f"- {p['clarity'].upper()}: the doctor said: \"{p['quote']}\"" for p in a["plan"]) or "- (nothing clear)"
    if llm.text_fake():
        return "So... " + "; ".join(p["item"] for p in a["plan"][:3]).lower() + ", is that right?"
    system = TEACH_SYSTEM.format(name=persona.get("name") or "the patient", style=persona.get("style", ""), notes=notes)
    out = await llm.chat_json(system, [{"role": "user", "content": "(the doctor finishes; you say it back)"}],
                              temperature=0.6, max_tokens=120)
    text = re.sub(r"\s+", " ", str(out.get("speech", ""))).strip()
    return text if text and not META.search(text) else "So... I take what you said, and come back if it gets worse, is that right?"


GRADE_SYSTEM = """Compare a patient's teach-back with what the doctor actually told him. Reply ONLY with JSON:
{"grade": "correct"|"partly"|"wrong", "missing": ["what the doctor said that is absent or wrong"]}.
correct = every instruction the doctor gave is there and right; partly = some right, some missing or hazy; wrong = a
distorted or mostly missing plan."""


async def grade_teachback(a: dict, text: str) -> str:
    items = a["plan"]
    if not items:
        return "wrong"
    if llm.text_fake():
        return "correct" if all(p["clarity"] == "clear" for p in items) else "partly"
    msg = ("The doctor told him:\n" + "\n".join(f"- ({p['clarity']}) {p['quote']}" for p in items)
           + f"\n\nHe said back: \"{text}\"")
    try:
        out = await llm.chat_json(GRADE_SYSTEM, [{"role": "user", "content": msg}], temperature=0, max_tokens=120)
    except Exception:                                                # noqa: BLE001
        return "partly"
    g = str(out.get("grade", "partly")).lower()
    return g if g in ("correct", "partly", "wrong") else "partly"


# ---------------------------------------------------------------- Phase 3: what the visit left him with
def outcome(a: dict | None, trust: float | None = None) -> dict:
    """The final state in the shape post_visit.py needs. ``None`` (no agenda in this session) -> {}."""
    if not a:
        return {}
    plan = a.get("plan") or []
    clear = sum(p["clarity"] == "clear" for p in plan)
    return {"accepted": bool(a.get("accepted")), "dx": a.get("dx", ""),
            "plan_items": len(plan), "plan_understood": round(clear / len(plan), 2) if plan else 0.0,
            "teachback": (a.get("teach") or {}).get("grade", ""),
            "teachback_correct": (a.get("teach") or {}).get("grade") == "correct",
            "life_met": (a.get("needs") or {}).get("life", 0.0) >= 0.5,
            "safe_met": (a.get("needs") or {}).get("safe", 0.0) >= 0.5,
            "coverage": coverage(a) if a.get("w") else 0.0, "done": a.get("done", "not yet"), "trust": trust}


# ---------------------------------------------------------------- invariants (code, no style checks)
# A flat assertion against the doctor's suggestion is the one thing he can never do (he does not know his diagnosis).
# Doubt as a question is fine, so a sentence ending in "?" is never flagged.
_DXN = r"(cancer|tumou?r|heart|angina|attack|stroke|diabet\w*|asthma|infection|clot|blockage|serious)"
FLAT_DENIAL = re.compile(
    r"\b(it'?s|it is|that'?s|that is|this is|this isn'?t) (definitely |certainly |surely |obviously |really |just )?not "
    r"(it|right|true|correct|possible|anything|my heart|the heart|a heart|something serious|" + _DXN + r")\b|"
    r"\bnot (cancer|a tumou?r|angina|a heart attack|diabetes|asthma)\b|"
    r"\bi (do not|don'?t|haven'?t|have not|can'?t possibly|cannot possibly) (have|got) (that|it|" + _DXN + r"|anything)\b|"
    r"\bit (can'?t|cannot|couldn'?t) be\b|\bno,? (it'?s|that'?s|i'?m) not\b|"
    r"\bthere'?s nothing wrong( with me)?\b|\bno way\b", re.I)
# "I just hope it's not serious" is a hope, not a verdict.
HEDGE = re.compile(r"\b(hope|hoping|hopefully|wish|afraid|worried|worry|scared|fear|what if|if it|pray)\b|"
                   r"\b(not sure|don'?t know|can'?t say|couldn'?t say) (if|whether|it)\b", re.I)
INVENTED_VISIT = re.compile(
    r"\b(my (last|previous|other|old) (doctor|gp)|last (time|visit|year|month) (i|they|the doctor)|"
    r"i went to (the )?(hospital|a&e|er|emergency)|(the|my) doctor (said|told|did|gave|checked))\b", re.I)
INVENTED_TEST = re.compile(r"\bi('ve| have)? (had|did|got|been given)( an?| the| some)? (test|scan|x-?ray|ecg|ekg|mri|ct|blood test|"
                           r"blood tests|check-?up)\b|\bthey (did|ran|took|gave me)( an?| the| some)? (test|scan|x-?ray|ecg|bloods?)\b", re.I)
LIKE_I_SAID = re.compile(r"\b(?:like|as) i (?:said|told you|mentioned)\b|\bi already (?:said|told|mentioned)\b|\bi just (?:said|told you)\b", re.I)
YOU_SAID = re.compile(r"\b(?:as )?you (?:said|told me|mentioned|just said|say)\b", re.I)
_DRUG = re.compile(r"\b([a-z]{3,}(?:pril|olol|statin|sartan|formin|cillin|mycin)|aspirin|nitro\w*|gtn|ibuprofen|paracetamol|"
                   r"codeine|ventolin|salbutamol|insulin|warfarin|digoxin|furosemide|amlodipine|nifedipine|clopidogrel|"
                   r"prednisolone|omeprazole|diazepam|tramadol|morphine|diclofenac|naproxen|sumatriptan|beclometasone)\b", re.I)
_NUMWORD = r"(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|forty|fifty|sixty|hundred)"
_DOSE = re.compile(r"\b" + _NUMWORD + r"\s?(?:mg|mcg|milligrams?|ml|units?|puffs?)\b", re.I)
_SENT = re.compile(r"[^.!?]+[.!?]*")
_DRUG_OK: set[str] = set()


def _content(s: str) -> set[str]:
    return {w for w in _norm(s) if w not in _STOP and len(w) >= 4}


def check(reply: str, *, doctor_lines_: list[str], patient_lines_: list[str], case: dict, allowed: list[dict],
          said: dict | None = None) -> list[str]:
    """Invariants for one patient reply. Text path: regenerate on a problem. Live voice: audit, log as critical."""
    out: list[str] = []
    text = reply or ""
    docs = " ".join(doctor_lines_).lower()
    allowed_txt = " ".join(a.get("text", "") for a in allowed).lower()
    for sent in _SENT.findall(text):
        s = sent.strip()
        if not s:
            continue
        if "?" not in s and FLAT_DENIAL.search(s) and not HEDGE.search(s):
            out.append(f'a flat denial of what the doctor suggested ("{s}"): you cannot know your diagnosis; at most ask why')
        mm = LIKE_I_SAID.search(s)
        if mm:
            rest = s[mm.end():]
            words = _content(rest)
            before = " ".join(patient_lines_).lower()
            ok = (words & set(_norm(before))) if words else (len(patient_lines_) >= 2)
            if not ok:
                out.append(f'"{mm.group(0)}" but you did not say that earlier ("{s}")')
        mm = YOU_SAID.search(s)
        if mm:
            rest = s[mm.end():]
            words = _content(rest)
            ok = (words & set(_norm(docs))) if words else (len(doctor_lines_) >= 2)
            if not ok:
                out.append(f'"{mm.group(0)}" but the doctor did not say that ("{s}")')
    if META.search(text):
        out.append("you sound like an assistant, not a patient (no offers of help, no meta talk)")
    known = validate_known(case)
    mr = case.get("medical_record") or {}
    for m in INVENTED_TEST.finditer(text):
        obj = re.search(r"(blood tests?|check-?up|x-?ray|ecg|ekg|mri|scan|ct|test)", m.group(0), re.I)
        o = (obj.group(1) if obj else "test").lower()
        seen_before = o in known or (o in ("test", "blood test", "blood tests", "check-up", "checkup") and mr.get("past_labs"))
        if not seen_before:
            out.append(f"you mention a {o} you never had; that is not in your story")
    if INVENTED_VISIT.search(text) and not any(mr.get(k) for k in ("previous_visits", "prior_diagnoses", "medications_on_file", "past_labs")):
        out.append("you mention a visit or what a doctor told you before; that is not in your story")
    for m in _DRUG.finditer(text):
        w = m.group(1).lower()
        if w in _DRUG_OK or w in docs or w in allowed_txt:
            continue
        out.append(f'you name a medicine ("{w}") the doctor never named: ask about it in lay words')
    for m in _DOSE.finditer(text):
        if m.group(0).lower() not in docs and m.group(0).lower() not in allowed_txt:
            out.append(f'you give a dose ("{m.group(0)}") nobody told you')
    earned = {fid for fid, v in (said or {}).items() if v == "true"} | {a["id"] for a in allowed if a.get("variant") == "true"}
    seen = {a["id"] for a in allowed} | set(said or {})
    hidden_now = {f["id"] for f in case.get("facts", []) if f.get("tier", 1) >= 2 and f["id"] not in seen and f["id"] not in earned}
    for fid, term in leakcheck.leaks(case, text, hidden_now):
        out.append(f'[{fid}] you said "{term}", which the doctor has not earned yet')
    return out


def validate_known(case: dict) -> str:
    mr = case.get("medical_record") or {}
    parts = [" ".join(v) if isinstance(v, list) else str(v) for v in mr.values() if not isinstance(v, dict)]
    return " ".join(parts + [f.get("value", "") for f in case.get("facts", []) if f.get("tier", 1) == 1]).lower()
