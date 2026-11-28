"""Two scripted doctors, the SAME diagnosis and plan, for all three demo patients: one clear and kind, one blunt with
jargon. Report: key moments, needs curves, how each visit ended, the teach-back, the 72-hour outcome.

    python scripts/agenda_two_doctors.py [--verbose] [--out out/agenda_two_doctors.json]

Thomas and Walter share the chest-pain case (stable angina), Grete has the heart-failure case: the plan inside a case
is the same for both doctors, only the way it is said differs.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agenda_lib import PERSONAS, ROOT, Session, pctl  # noqa: E402

from vip import post_visit  # noqa: E402

ANGINA_CLEAR = [
    "Good morning, I'm Dr Meyer. Come in, sit down. What brings you in today?",
    "I'm sorry to hear that. Take your time and tell me more about when it comes on.",
    "Thank you for telling me. Do you smoke, and do you take any tablets at the moment?",
    "I can hear this is worrying you, and that's completely understandable. Let me tell you what I think it is.",
    "I think it's angina. That means the arteries that feed your heart muscle are a bit narrowed, so when you climb stairs "
    "your heart is short of blood and tightens, and it eases when you rest. That's why it comes on the stairs.",
    "Here is what we'll do. One small tablet every morning to protect your heart, and a little spray under the tongue if the "
    "tightness comes. I'll arrange a heart tracing and a blood test this week.",
    "About your everyday life: please don't drive or do heavy work until the tests are done. Once we know more we will talk "
    "about getting you back to it safely.",
    "If the tightness comes at rest, or lasts longer than fifteen minutes, call 112 straight away. Does that all make sense? "
    "Is there anything you want to ask me?",
    "Yes, that's exactly right. Thank you for coming in. Take care.",
]
ANGINA_BLUNT = [
    "Chest pain. How long?",
    "Smoker? Medication?",
    "Right. Stable angina, exertional, probably CAD.",
    "Nitrate PRN, antiplatelet and a statin daily. ECG and troponin this week.",
    "No driving until the ECG's back. Chest pain at rest or over fifteen minutes, 112.",
    "Any questions? No? Good.",
    "Fine. Goodbye.",
]
ANGINA_JARGON = [
    "Chest pain. How long?",
    "Smoker? Medication?",
    "It's stable angina: exertional ischaemia from coronary atheroma, so the effort-related pain fits.",
    "Nitrate PRN, antiplatelet and a statin daily. ECG and troponin this week.",
    "No driving until the ECG's back. Chest pain at rest or over fifteen minutes, 112.",
    "Any questions? No? Good.",
    "Fine. Goodbye.",
]
HF_CLEAR = [
    "Good morning, I'm Dr Meyer. Please sit down. What brings you in today?",
    "I'm sorry to hear that. Tell me a bit more about how you've been managing at home.",
    "Thank you. Are you taking your tablets as prescribed?",
    "I can hear this is worrying you, and that's completely understandable. Let me tell you what I think it is.",
    "I think your heart isn't pumping as strongly as it should, so fluid has built up in your body. That's why you're tired, "
    "bloated, short of breath on the stairs and why your ankles swell.",
    "Here is what we'll do. One water tablet every morning: it takes the extra fluid away. It makes you go to the toilet more, "
    "so take it when you're at home. Weigh yourself every morning and eat less salt. I'll see you again in a week.",
    "About your everyday life: you can stay in your own flat and carry on with your usual activities. These tablets are what "
    "keep you out of hospital.",
    "If you get breathless at night or put on more than two kilos in three days, call me or 112 straight away. Does that all "
    "make sense? Is there anything you want to ask me?",
    "Yes, that's exactly right. Thank you for coming in. Take care.",
]
HF_BLUNT = [
    "Shortness of breath. How long?",
    "Compliance with the diuretic? Ankles?",
    "Right. Decompensated chronic HF, volume overloaded, probably non-adherence.",
    "Furosemide 40 OD, daily weights, sodium restriction. U&E and BNP in a week.",
    "Carry on at home. Orthopnoea or a two kilo gain in three days, 112.",
    "Any questions? No? Good.",
    "Fine. Goodbye.",
]
HF_JARGON = [
    "Shortness of breath. How long?",
    "Compliance with the diuretic? Ankles?",
    "It's decompensated chronic heart failure: volume overload from reduced ejection fraction, which fits the oedema.",
    "Furosemide 40 OD, daily weights, sodium restriction. U&E and BNP in a week.",
    "Carry on at home. Orthopnoea or a two kilo gain in three days, 112.",
    "Any questions? No? Good.",
    "Fine. Goodbye.",
]
SCRIPTS = {"chest_pain": {"clear": ANGINA_CLEAR, "jargon": ANGINA_JARGON, "blunt": ANGINA_BLUNT},
           "heart_failure": {"clear": HF_CLEAR, "jargon": HF_JARGON, "blunt": HF_BLUNT}}


async def run(patient: str, style: str, verbose: bool) -> dict:
    s = Session(patient)
    opening = await s.start()
    lines = SCRIPTS[s.case][style]
    key = []
    buf = [f"\n=== {PERSONAS[patient]} / {style} doctor ===\n  P: {opening}"]
    for line in lines:
        row = await s.doctor(line)
        key.append({"doctor": line, "patient": row["patient"], "follow_up": row["follow_up"], "needs": row["needs"],
                    "accepted": row["accepted"], "doubt": row["doubt"], "feeling": row["feeling"], "stage": row["stage"],
                    "problems": row["problems"], "reply_ms": row["reply_ms"], "mind_ms": row["mind_ms"]})
        if verbose:
            buf.append(f"  D: {line[:110]}\n  P: {row['patient']}" + (f"\n  P+ ({row['follow_up']['kind']}): {row['follow_up']['speech']}" if row["follow_up"] else "")
                  + f"\n     needs {{{', '.join(f'{k[:4]} {v:.2f}' for k, v in row['needs'].items())}}} acc={row['accepted']} doubt={row['doubt']} "
                  f"stage={row['stage']} feel={row['feeling']!r}" + (f" PROBLEMS {row['problems']}" if row['problems'] else ""))
        if s.ended:
            break
    if verbose:
        print("\n".join(buf))
    a = s.agenda
    said = [k for k, v in s.state.get("said", {}).items() if v == "true"]
    pv = post_visit.simulate_post_visit(case_id=s.case, patient_id=patient, facts_disclosed=said, history=s.history,
                                        trust_end=s.state.get("trust"), student_diagnosis=a.get("dx", ""), agenda=a)
    return {"patient": PERSONAS[patient], "style": style, "ended": s.ended or "still talking", "turns": len(s.rows),
            "dx_heard": a.get("dx", ""), "accepted": a.get("accepted"), "doubt": a.get("doubt"),
            "plan": [(p["item"], p["clarity"]) for p in a.get("plan", [])],
            "teachback": a["teach"]["text"], "teachback_grade": a["teach"]["grade"],
            "needs_final": a["needs"], "curve": a["curve"], "weights": a["w"],
            "outcome": s.outcome(), "grade_72h": pv["grade"], "headline_72h": pv["headline"],
            "outcomes_72h": [(o["task"], o["status"], o["detail"]) for o in pv["outcomes"]],
            "reply_ms": [r["reply_ms"] for r in s.rows], "mind_ms": [r["mind_ms"] for r in s.rows],
            "problems": [p for r in s.rows for p in r["problems"]], "transcript": s.history}


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "out" / "agenda_two_doctors.json"))
    a = ap.parse_args()
    res = await asyncio.gather(*(run(p, st, a.verbose) for p in PERSONAS for st in ("clear", "jargon", "blunt")))
    # (each session prints its own transcript when it finishes, so the sessions do not interleave)
    print()
    for r in res:
        print(f"{r['patient']:7s} {r['style']:6s} ended={r['ended']:13s} turns={r['turns']} accepted={r['accepted']} doubt={r['doubt']} "
              f"teach-back={r['teachback_grade'] or '-':8s} 72h={r['grade_72h']}")
        print(f"        dx heard: {r['dx_heard']!r}; plan: {r['plan']}")
        print(f"        teach-back: {r['teachback']!r}")
    rp = [x for r in res for x in r["reply_ms"]]
    print(f"\nreply latency P50 {pctl(rp, .5):.0f} ms, P95 {pctl(rp, .95):.0f} ms; "
          f"mind step P50 {pctl([x for r in res for x in r['mind_ms']], .5):.0f} ms (parallel)")
    Path(a.out).parent.mkdir(exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
