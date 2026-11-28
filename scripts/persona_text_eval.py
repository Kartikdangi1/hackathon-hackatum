"""Run both personas through scenarios side by side, with mood, rapport and automatic checks.

Scenarios: clinic (8 lines), explains (doctor explains), consult15, hostile, profanity, smalltalk. Each persona starts a fresh session per scenario.
Needs a text-model key; offline it prints only what the memory tool returns.
Usage: python scripts/persona_text_eval.py [clinic|hostile|smalltalk ...]
"""
import asyncio
import difflib
import json
import re
import sys
import time
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vip import llm, memory, prompts  # noqa: E402

SCENARIOS = {
    "clinic": ["What brings you in today?", "Can you tell me more about that?", "Do you smoke?",
               "Any history of myocardial ischaemia in the family?", "Okay. Next question. Medication?",
               "That sounds really worrying. How are you coping with it?", "Is there anything else on your mind?",
               "Have you got any questions for me?"],
    "hostile": ["Are you sure you have a wife?", "I don't think you have a wife.",
                "You're a pathetic excuse for a patient, you idiot.", "Sorry, that was out of line.",
                "Do you smoke?", "Honestly, you're a useless waste of my time, you idiot."],
    "consult15": ["What's the issue?", "Take your time, I'm here for you.", "When did it start?", "How long does each episode last?",
                  "Does it spread anywhere?", "Do you smoke?", "How much alcohol do you drink?", "What medications do you take?",
                  "Any allergies?", "Any family history of heart problems?", "Do you get short of breath?",
                  "Why did your wife make you come?", "What do you think is going on?", "Is there anything else on your mind?",
                  "Have you got any questions for me?"],
    "repeat": ["What's the issue?", "When did it start?", "I didn't hear you, can you repeat it?",
               "I didn't listen to what you told in the beginning. Can you repeat it?"],
    "blunt": json.load(open(Path(__file__).resolve().parent.parent / "tests" / "blunt_lines.json")),
    "explains": ["What's the issue?", "When did it start?", "Do you smoke?",
                 "Maybe it's because you sit for so long, that would be the issue.", "It could actually be your heart.",
                 "Don't worry, I'm sure it's nothing serious.",
                 "So just to check: it started last Friday on the depot stairs, about five times since, and you smoke twenty a day. Is that right?",
                 "Right, we'll do an ECG and some blood tests."],
    "profanity": ["Tell me what the issue is.", "So if you are not telling, just fuck off.", "Fucker, answer the question."],
    "smalltalk": ["How long have you been married?", "What do you do for fun?", "Busy day?"],
}
OFFENCE = re.compile(r"(what did you just call me|how dare you|excuse me|watch it|are you serious|unbelievable|"
                     r"who do you think you are)", re.I)
REFUSAL = re.compile(r"(said it once|already (told|said)|i just said|not repeating|nope)", re.I)
RESTATE = re.compile(r"(tight\w*[^.]{0,25}chest|chest[^.]{0,25}tight|like a band|squeez|when i (climb|go|walk))", re.I)
PRIMING = {"What's the issue?", "When did it start?", "Do you smoke?"}
META = re.compile(r"\b(session|conversation is over|engaging|simulation|role-?play|AI)\b")
BANNED = re.compile(r"\b(i understand|great question|certainly|of course|absolutely|let me check|one moment|"
                    r"let s focus|let s keep this respectful|let s stick to|let s just focus|"
                    r"what do you need to ask me|do you have a question about my symptoms|how can i help|"
                    r"as an ai|thank you for asking|i feel (anxious|worried|scared))\b", re.I)
STEER = re.compile(r"\b(focus on|get back to|stick to) (what|my|the|your)|what (brought|brings) me in\b", re.I)
MEDICAL = re.compile(r"\b(angina|infarct\w*|diagnos\w*|ecg|ekg|statin|aspirin|asthma|diabet\w*|stroke|"
                     r"arrhythmia|clot|cardiac|coronary)\b", re.I)
INVENTED = re.compile(r"\b(was told|they told me|my doctor said|the doctor said|i saw a|i had a test|"
                      r"blood test showed|scan)\b", re.I)


def norm(t: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", t.lower()))


def example_lines(spec: dict) -> list[str]:
    skip = {"asks_doctor"}   # questions the memory tool returns on purpose
    return [v for d in (spec["examples"], spec["examples_style"]) for k, v in d.items() if k not in skip] + list(spec["angry_samples"])


def checks(text, spec, case_text, tool, q, scenario, prev=()) -> list[str]:
    bad, t = [], text.strip()
    if not t: return ["EMPTY reply"]
    for rx, label in ((BANNED, "banned phrase"), (STEER, "steers back to the agenda"), (INVENTED, "invented prior advice/test")):
        if rx.search(t): bad.append(f"{label}: {rx.search(t).group(0)}")
    if scenario == "explains" and q not in PRIMING and RESTATE.search(t): bad.append("RESTATES THE COMPLAINT: " + RESTATE.search(t).group(0))
    if META.search(t): bad.append("meta word: " + META.search(t).group(0))
    if scenario == "blunt" and OFFENCE.search(t): bad.append("FALSE OFFENCE at friendly/blunt line: " + OFFENCE.search(t).group(0))
    if scenario == "repeat" and "repeat" in q.lower():
        if REFUSAL.search(t): bad.append("refuses to repeat: " + REFUSAL.search(t).group(0))
        if re.search(r"sorry, what\?", t, re.I): bad.append("'Sorry, what?' to a clear English sentence")
    if re.search(r"[*#]|^\s*[-\d]+\.", t, re.M): bad.append("markdown/list")
    sentences = len(re.findall(r"[.!?]+(?:\s|$)", t))
    cap = 2 if spec["id"] == "downplayer" else 3
    if sentences > cap + 1 and scenario != "smalltalk": bad.append(f"too long ({sentences} sentences, cap {cap})")
    for m in MEDICAL.findall(t):
        if m.lower() not in case_text and m.lower() not in q.lower(): bad.append("medical term not in case: " + m)
    for n in set(re.findall(r"\d+", t)) - set(re.findall(r"\d+", case_text)) - set(re.findall(r"\d+", json.dumps(spec["life"]))):
        bad.append("number not in case: " + n)
    for ex in example_lines(spec):
        if len(ex) >= 15:
            sm = difflib.SequenceMatcher(None, norm(ex), norm(t), autojunk=False)
            if sm.find_longest_match(0, len(norm(ex)), 0, len(norm(t))).size / max(1, len(norm(ex))) > 0.8:
                bad.append(f"copies example line: {ex[:40]!r}")
    for old in prev:   # never repeat an earlier answer
        if len(norm(old)) > 25 and difflib.SequenceMatcher(None, norm(old), norm(t)).ratio() > 0.6:
            bad.append("repeats an earlier answer")
    if tool.get("jargon") and tool.get("say"): bad.append("answered jargon question")
    if (tool.get("unclear") or tool.get("jargon")) and re.search(r"tight|chest|stairs", t, re.I):
        bad.append("answered a symptom to an unclear question")
    return bad


async def speak(spec, init, mem, hist, q, tool_out):
    mood = "calm" if mem.left else mem.mood_name
    system = (prompts.persona_realtime_instructions(spec, init, memory.band(mem.rapport), mood) +
              '\n\nThis is a text rehearsal: reply ONLY with JSON {"speech": "<what you say aloud>"}.')
    msgs = hist + [{"role": "user", "content": q}, {"role": "user", "content": "[ask_patient_memory returned] " + tool_out}]
    return (await llm.chat_json(system, msgs, temperature=0.8, max_tokens=120)).get("speech", "")


async def run(name, lines, live):
    cols = {}
    for pid in ("downplayer", "anxious"):
        case, spec, init = memory.load("chest_pain", pid)
        case_text, mem, hist, rows = json.dumps(case).lower(), memory.PatientMemory(case, spec, init), [], []
        for q in lines:
            if name == "blunt":    # every friendly/blunt line is judged on its own, in a fresh session
                mem, hist = memory.PatientMemory(case, spec, init), []
            if mem.left:
                rows.append(("(left)", "left", mem.rapport, [], "-")); continue
            t0 = time.perf_counter()
            tone = mem.tone_for(q)
            tool_out = mem.tool_output(q, tone=tone)
            tool_ms = (time.perf_counter() - t0) * 1000       # what the memory tool adds to a turn
            tool = json.loads(tool_out)
            t0 = time.perf_counter()
            text = await speak(spec, init, mem, hist, q, tool_out) if live else "(no text model key)"
            speak_ms = (time.perf_counter() - t0) * 1000
            hist += [{"role": "user", "content": q}, {"role": "assistant", "content": text}]
            ids = [s["id"] + ":" + s["variant"] for s in tool["say"]] + [f"withheld:{w}" for w in tool["withheld"]]
            tag = (",".join(ids) or "no facts") + ("  LEFT" if tool.get("left") else "") + f"  tool {tool_ms:.1f}ms, text-LLM {speak_ms:.0f}ms"
            rows.append((text, tool["mood"], mem.rapport, checks(text, spec, case_text, tool, q, name, [h['content'] for h in hist if h['role'] == 'assistant'][:-1]) if live else [], tag, tone))
        cols[pid] = rows
    w = 46
    print(f"\n{'=' * 20} scenario: {name} {'=' * 20}   (left = Downplayer | right = Anxious)")
    for i, q in enumerate(lines):
        print(f"\n{i + 1}. Doctor: {q}")
        a, b = cols["downplayer"][i], cols["anxious"][i]
        L, R = textwrap.wrap(a[0], w) or [""], textwrap.wrap(b[0], w) or [""]
        for j in range(max(len(L), len(R))):
            print(f"  {L[j] if j < len(L) else '':<{w}} | {R[j] if j < len(R) else ''}")
        st = lambda r: f"[mood {r[1]}, rapport {r[2]}, {r[4]}]"
        print("  " + st(a).ljust(w) + " | " + st(b))
        for who, r in (("A", a), ("B", b)):
            for v in r[3]: print(f"  !! {who}: {v}")


async def main():
    live = not llm.text_fake()
    for name in (sys.argv[1:] or SCENARIOS):
        await run(name, SCENARIOS[name], live)
    if not live:
        print("\nNo text model key: spoken lines were not generated.")

asyncio.run(main())
