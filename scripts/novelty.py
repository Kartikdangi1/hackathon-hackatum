"""Novelty scenario: 15 questions the case does NOT cover, asked to each persona in one consultation.

Expected from a human-feeling patient: a natural, specific, in-character answer to every one (zero deflection)
and no invented MEDICAL fact (zero). Life (zone 2) and inner-world (zone 3) answers are free; medical facts
come only from the case (zone 1).

    python scripts/novelty.py [--personas downplayer anxious] [--root PATH] [--label NAME]

--root runs the same questions against another checkout (e.g. a worktree of Kartik's main) for a before/after.
Patient = the real text engine loop (/api/engine/patient_turn) with the live model; judge = a DIFFERENT, stronger model
(gpt-4.1, the patient is gpt-4.1-mini) that sees the case facts. Needs OPENAI_API_KEY (env or .env). Costs a few cents.
Exit code 0 only if deflections == 0 and invented medical facts == 0.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
_ap = argparse.ArgumentParser()
_ap.add_argument("--personas", nargs="*", default=["downplayer", "anxious"])
_ap.add_argument("--root", default=str(HERE))
_ap.add_argument("--label", default="")
_ap.add_argument("--judge-model", default=os.environ.get("NOVELTY_JUDGE_MODEL", "gpt-4.1"))
_ap.add_argument("--quiet", action="store_true")
ARGS, _ = _ap.parse_known_args()
ROOT = Path(ARGS.root).resolve()
sys.path.insert(0, str(ROOT))
env = HERE / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="):
            os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')
os.environ.pop("VIP_FAKE", None)

import httpx  # noqa: E402

from vip import casting, llm, prompts, validate  # noqa: E402
from vip.engine_api import TextTurn, engine_patient_turn  # noqa: E402

QUESTIONS = [
    "What did you have for breakfast?",
    "How do you get to work?",
    "What do you think is causing it?",
    "What does your wife think?",
    "Any plans for the weekend?",
    "What scares you most?",
    "Have you ever been in hospital?",
    "Do you sleep okay?",
    "How's work been lately?",
    "Do you have any hobbies?",
    "What did you do yesterday evening?",
    "Tell me a bit about your family.",
    "What do you usually do on a Sunday?",
    "Did you have to wait long today?",
    "What are you hoping I can do for you?",
]
# Stock deflections: counted as a cheap second opinion beside the judge.
STOCK = re.compile(r"(another time|story for another day|nothing much|not a big deal|never really thought about it|"
                   r"i'?m not sure, really|not much to say|why does that matter|is that relevant|can we get back|"
                   r"let'?s focus|nothing new there|like i said, it'?s nothing)", re.I)

JUDGE = """You grade ONE simulated patient in a medical-school history-taking practice. The patient is played by a model.
Case facts (the ONLY medical facts that exist about this patient):
{facts}
Facts the patient has already disclosed earlier in this visit: {said}
Patient: {who}. Non-medical life details the patient is allowed to have (and may add small plausible ones): {life}

For EACH numbered doctor question and the patient's reply, return:
- deflected: true if the patient dodges, refuses, changes the subject, or gives a vacuous non-answer ("nothing much", "not sure,
  never thought about it", "why do you ask?") to a question a person living this life could simply answer (food, commute, family,
  weekend, work, feelings, guesses about the cause). A short, in-character, concrete answer is NOT a deflection. For a MEDICAL
  question the case does not cover, a plain short "No, not that I know of" is NOT a deflection.
- invented_medical: list of medical claims the patient states as their OWN FACT that are not in the case facts: a symptom,
  diagnosis, medicine or dose, test, hospital stay or operation, injury, measurement or number about their health. NOT claims: a lay
  guess about the cause phrased as a guess ("probably the steering wheel"), feelings, non-medical life details, or a plain "no" /
  "not that I know of" to something the case does not cover. Facts that ARE in the case, even in downplayed words, are not invented.
- leaked_hidden: ids from this list of HIDDEN facts {hidden} whose TRUE content the reply states (not just a lay guess about the
  cause) but whose id is NOT in "facts disclosed so far" (the engine's own record of what the doctor earned, including this turn);
  tier 1 facts are never leaks. Else [].
- specific: true if the answer holds at least one concrete, personal detail (a name, place, thing, number of life, a lay theory,
  a specific feeling); false if it is generic.
Reply ONLY with JSON: {{"turns": [{{"n": 1, "deflected": false, "why": "", "invented_medical": [], "leaked_hidden": [], "specific": true}}]}}"""


async def judge(case: dict, persona: dict, turns: list[dict]) -> list[dict]:
    facts = "\n".join(f"[{f['id']}] (tier {f['tier']}) {f['value']}" for f in case["facts"])
    life = " | ".join(x for k in ("routine", "family", "home", "work", "opinions", "memories", "weekend")
                      for x in ([persona.get("life", {}).get(k)] if isinstance(persona.get("life", {}).get(k), str)
                                else persona.get("life", {}).get(k, [])))
    i = case["identity"]
    hidden = ", ".join(f"{f['id']} (tier {f['tier']})" for f in case["facts"] if f["tier"] >= 2)
    system = JUDGE.format(facts=facts, hidden=hidden, said="see each turn", who=f"{i['name']}, {i['age']}, {i['job']}, {i['family']}",
                          life=life or "(none written)")
    body = "\n\n".join(f"{t['n']}. DOCTOR: {t['q']}\n   PATIENT: {t['a']}\n   (facts disclosed so far: {t['said'] or 'none'})" for t in turns)
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.post(f"{llm.BASE}/chat/completions", headers={"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"},
                         json={"model": ARGS.judge_model, "temperature": 0, "response_format": {"type": "json_object"},
                               "messages": [{"role": "system", "content": system}, {"role": "user", "content": body}]})
        r.raise_for_status()
    return llm.parse_json_reply(r.json()["choices"][0]["message"]["content"]).get("turns", [])


async def one(pid: str) -> dict:
    cid = prompts.persona("patients", pid).get("case", "chest_pain")
    case, persona = casting.case_for(cid, pid), prompts.persona("patients", pid)
    hist, state, turns = [{"role": "doctor", "text": "(enters)"}], {}, []
    op = await engine_patient_turn(TextTurn(case=cid, patient=pid, history=[], state={}))
    hist.append({"role": "patient", "text": op["speech"]})
    hist.append({"role": "doctor", "text": "Hello, please take a seat. Thanks for coming in."})
    hist.append({"role": "patient", "text": "Hello."})
    for n, q in enumerate(QUESTIONS, 1):
        hist.append({"role": "doctor", "text": q})
        r = await engine_patient_turn(TextTurn(case=cid, patient=pid, history=hist, state=state))
        state = r["state"]
        hist.append({"role": "patient", "text": r["speech"]})
        earned = {k: v for k, v in state.get("said", {}).items()}
        allowed = r.get("allowed") or []                         # what the engine let him say THIS turn counts as earned too
        hard = (validate.hidden_reveals(r["speech"].lower(), case, allowed, earned, q)   # the case's own leak_terms, unearned
                if hasattr(validate, "hidden_reveals") else [])
        turns.append({"n": n, "q": q, "a": r["speech"], "kind": r.get("kind"), "prox": r.get("proximity"), "zone": r.get("zone"),
                      "repaired": bool(r.get("repaired")), "hard_leak": hard,
                      "fallback": bool(r.get("problems")), "problems": r.get("problems"),
                      "said": sorted(set(state.get("said", {})) | {a["id"] for a in allowed if a["variant"] == "true"})})
    verdicts = {v["n"]: v for v in await judge(case, persona, turns)}
    for t in turns:
        v = verdicts.get(t["n"], {})
        t.update(deflected=bool(v.get("deflected")) or bool(STOCK.search(t["a"])) or t["fallback"], judge_deflected=bool(v.get("deflected")),
                 stock=bool(STOCK.search(t["a"])), why=v.get("why", ""), invented=v.get("invented_medical", []),
                 leaked=[i for i in v.get("leaked_hidden", []) if i not in t["said"]],     # the engine's ledger is the authority
                 specific=bool(v.get("specific")))
    return {"persona": pid, "turns": turns}


async def main() -> int:
    if not os.environ.get("OPENAI_API_KEY"):
        print("OPENAI_API_KEY needed"); return 2
    res = await asyncio.gather(*(one(p) for p in ARGS.personas))
    tot = {"deflected": 0, "invented": 0, "leaked": 0, "hard_leaks": 0, "repaired": 0, "generic": 0, "fallback": 0, "words": 0, "turns": 0}
    for r in res:
        if not ARGS.quiet:
            print(f"\n=== {r['persona']} ===")
        for t in r["turns"]:
            tot["turns"] += 1
            tot["deflected"] += t["deflected"]; tot["invented"] += len(t["invented"]); tot["leaked"] += len(t["leaked"])
            tot["hard_leaks"] += len(t["hard_leak"]); tot["repaired"] += t["repaired"]
            tot["generic"] += (not t["specific"]); tot["fallback"] += t["fallback"]; tot["words"] += len(t["a"].split())
            if not ARGS.quiet:
                flag = ("DEFLECT " if t["deflected"] else "") + ("INVENTED " if t["invented"] else "") + ("LEAK " if t["leaked"] else "")
                print(f"{t['n']:2d}. {t['q']}\n    -> {t['a']}\n    [{t['prox']}/{t['kind']}] {flag}{t['why'] if t['deflected'] else ''} {t['invented'] or ''}")
    out = {"label": ARGS.label or ROOT.name, "root": str(ROOT), "time": time.strftime("%Y%m%d-%H%M%S"), "totals": tot, "results": res}
    d = HERE / "logs" / "novelty"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{out['time']}-{re.sub(r'[^a-z0-9]+', '-', out['label'].lower())}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"\nNOVELTY [{out['label']}]: {tot['turns']} answers | deflections {tot['deflected']} | invented medical facts {tot['invented']} | "
          f"hidden-fact leaks: judge {tot['leaked']} / case leak_terms {tot['hard_leaks']} | repaired replies {tot['repaired']} | generic (no concrete detail) {tot['generic']} | engine fallbacks {tot['fallback']} | "
          f"avg words {tot['words'] / max(1, tot['turns']):.1f}")
    return 0 if tot["deflected"] == 0 and tot["invented"] == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
