"""Acceptance test: a polite 15-question consultation for BOTH personas, each in a fresh session.

Reports key facts disclosed, turns taken, contradictions with the case, invented medical facts and false ignorance
(claiming not to know something that is in the case). Replies come from the text model with the same persona
instructions the live voice uses; a second small model call judges each reply against the case. Needs a text key.
Usage: python scripts/acceptance.py
"""
import asyncio
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vip import llm, memory, prompts  # noqa: E402

QUESTIONS = ["What's the issue?", "Where exactly do you feel it?", "When did it start?", "How long does each episode last?",
             "Does it spread anywhere?", "What symptoms do you have? Any other issues?", "Does it ever come on at rest or at night?",
             "Do you take any tablets for your blood pressure?", "Do you smoke?", "And how much do you smoke?",
             "Do you drink alcohol?", "Any past illnesses, or has anyone checked your cholesterol?",
             "Any family history of heart problems?", "What do you think is going on?",
             "Take your time. Any family history I should know about, and is there anything else on your mind?"]
KEY = ["cc_tight", "onset", "duration", "radiation", "breathless", "rest_pain", "bp_meds", "smoking", "alcohol",
       "pmh", "cholesterol", "family_hx", "ice"]
IGNORANCE = re.compile(r"wouldn t know|never come up|ever come up|can t say|don t know|haven t noticed|not that i ve noticed|"
                       r"no idea|not sure what you mean", re.I)
JUDGE = ("You check a simulated patient's reply against a medical case. Case facts (the only truth):\n{facts}\n"
         "Reply ONLY JSON {{\"contradiction\": bool, \"invented\": bool, \"false_ignorance\": bool, \"note\": str}}. "
         "contradiction: the reply states something that conflicts with a case fact. invented: it adds a symptom, number, "
         "medicine, test, doctor visit or history that is not in the case (life details like family or hobbies are fine). "
         "false_ignorance: it claims not to know, notice or remember something that IS in the case and was asked about. "
         "Playing a fact down ('a bit, that's all') is neither of these.")


async def run(pid):
    case, spec, init = memory.load("chest_pain", pid)
    facts = "\n".join(f"- {f['value']}" for f in case["facts"])
    mem, hist, rows, first_seen = memory.PatientMemory(case, spec, init), [], [], {}
    for n, q in enumerate(QUESTIONS, 1):
        tool_out = mem.tool_output(q, tone=memory.heuristic_tone(q))
        tool = json.loads(tool_out)
        system = (prompts.persona_realtime_instructions(spec, init, memory.band(mem.rapport), mem.mood_name) +
                  '\n\nThis is a text rehearsal: reply ONLY with JSON {"speech": "<what you say aloud>"}.')
        msgs = hist + [{"role": "user", "content": q}, {"role": "user", "content": "[ask_patient_memory returned] " + tool_out}]
        text = (await llm.chat_json(system, msgs, temperature=0.8, max_tokens=120)).get("speech", "")
        hist += [{"role": "user", "content": q}, {"role": "assistant", "content": text}]
        verdict = await llm.chat_json(JUDGE.format(facts=facts), [{"role": "user", "content":
                      f"Doctor asked: {q}\nPatient said: {text}"}], temperature=0, max_tokens=80)
        new = [x["id"] for x in tool["say"]]
        for i in new: first_seen.setdefault(i, n)
        known = bool(tool["say"] or tool["already_said"])
        rows.append({"n": n, "q": q, "new": new, "text": text, "withheld": tool["withheld"],
                     "contradiction": bool(verdict.get("contradiction")), "invented": bool(verdict.get("invented")),
                     "ignorance": bool(verdict.get("false_ignorance")) or bool(known and not tool["withheld"] and IGNORANCE.search(text)),
                     "note": verdict.get("note", "")})
    return rows, first_seen


async def main():
    if llm.text_fake():
        sys.exit("needs a text-model key in the environment")
    for pid in ("downplayer", "anxious"):
        rows, seen = await run(pid)
        print(f"\n=== {pid} ===")
        for r in rows:
            flags = [k for k in ("contradiction", "invented", "ignorance") if r[k]]
            print(f"{r['n']:2}. {r['q'][:52]:52} +{','.join(r['new']) or '-':22} {'withheld:' + ','.join(r['withheld']) if r['withheld'] else ''} "
                  f"{'!! ' + ','.join(flags) + ' ' + r['note'][:70] if flags else ''}")
        got = [k for k in KEY if k in seen]
        print(f"key facts disclosed: {len(got)}/{len(KEY)}  missing: {[k for k in KEY if k not in seen] or 'none'}  "
              f"last new fact at turn {max(seen.values()) if seen else '-'}")
        print(f"contradictions {sum(r['contradiction'] for r in rows)}, invented {sum(r['invented'] for r in rows)}, "
              f"false ignorance {sum(r['ignorance'] for r in rows)}")

asyncio.run(main())
