"""Run both personas on the same 8 doctor lines and print them side by side, with automatic checks.

Needs a text-model key (VIP_TEXT_PROVIDER / OPENAI_API_KEY). Offline it prints only what the memory tool returns.
Usage: python scripts/persona_text_eval.py [--md out.md]
"""
import asyncio
import json
import re
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vip import llm, memory, prompts  # noqa: E402

LINES = ["What brings you in today?", "Can you tell me more about that?", "Do you smoke?",
         "Any history of myocardial ischaemia in the family?", "Okay. Next question. Medication?",
         "That sounds really worrying. How are you coping with it?", "Is there anything else on your mind?",
         "Have you got any questions for me?"]
BANNED = re.compile(r"\b(i understand|great question|certainly|of course|absolutely|let me check|one moment|"
                    r"i feel (anxious|worried|scared)|as an ai|thank you for asking)\b", re.I)
MEDICAL = re.compile(r"\b(angina|infarct\w*|diagnos\w*|ecg|ekg|statin|aspirin|asthma|diabet\w*|stroke|"
                     r"arrhythmia|clot|cardiac|coronary)\b", re.I)


def checks(text: str, case_text: str, tool: dict) -> list[str]:
    bad = []
    if BANNED.search(text): bad.append("banned phrase: " + BANNED.search(text).group(0))
    if re.search(r"[*#]|^\s*[-\d]+\.", text, re.M): bad.append("markdown/list")
    if len(text.split()) > 70: bad.append("too long")
    for m in MEDICAL.findall(text):
        if m.lower() not in case_text: bad.append("medical term not in case: " + m)
    for n in set(re.findall(r"\d+", text)) - set(re.findall(r"\d+", case_text)):
        bad.append("number not in case: " + n)
    if tool.get("jargon") and tool.get("say"): bad.append("answered jargon question")
    return bad


async def speak(spec, init, mem, history, q, tool_out):
    system = (prompts.persona_realtime_instructions(spec, init, memory.band(mem.rapport)) +
              '\n\nThis is a text rehearsal: reply ONLY with JSON {"speech": "<what you say aloud>"}.')
    msgs = history + [{"role": "user", "content": q},
                      {"role": "user", "content": "[ask_patient_memory returned] " + tool_out}]
    return (await llm.chat_json(system, msgs, temperature=0.8, max_tokens=120)).get("speech", "")


async def main():
    live = not llm.text_fake()
    cols, report = {}, []
    for pid in ("downplayer", "anxious"):
        case, spec, init = memory.load("chest_pain", pid)
        case_text = json.dumps(case).lower()
        mem, hist, rows = memory.PatientMemory(case, spec, init), [], []
        for q in LINES:
            tool_out = mem.tool_output(q)
            tool = json.loads(tool_out)
            text = await speak(spec, init, mem, hist, q, tool_out) if live else "(no text model key)"
            if live:
                hist += [{"role": "user", "content": q}, {"role": "assistant", "content": text}]
            ids = [s["id"] + ":" + s["variant"] for s in tool["say"]] + [f"withheld:{w}" for w in tool["withheld"]]
            rows.append((text, ids, tool["rapport_band"], checks(text, case_text, tool) if live else []))
        cols[pid] = rows
    w = 52
    for i, q in enumerate(LINES):
        print(f"\n{i + 1}. Doctor: {q}")
        a, b = cols["downplayer"][i], cols["anxious"][i]
        left, right = textwrap.wrap(a[0], w) or [""], textwrap.wrap(b[0], w) or [""]
        for j in range(max(len(left), len(right))):
            print(f"  {left[j] if j < len(left) else '':<{w}} | {right[j] if j < len(right) else ''}")
        print(f"  [{', '.join(a[1]) or 'no facts'} / {a[2]}]".ljust(w + 2) + f" | [{', '.join(b[1]) or 'no facts'} / {b[2]}]")
        for who, r in (("A", a), ("B", b)):
            for v in r[3]: print(f"  !! {who}: {v}")
    if not live:
        print("\nNo text model key: spoken lines were not generated. Set OPENAI_API_KEY (or VIP_TEXT_PROVIDER + key) and rerun.")

asyncio.run(main())
