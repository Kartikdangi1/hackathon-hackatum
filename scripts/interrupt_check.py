"""Scripted check: interrupt the patient mid-opening with noise transcripts; he must not restart the opening line.
Simulates what the Realtime model sees (instructions after the first utterance, a truncated opening, then the
mis-transcribed interruptions) with the text model. Needs a text key. Usage: python scripts/interrupt_check.py"""
import asyncio, difflib, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vip import llm, memory, prompts  # noqa: E402

NOISE = ["예.", "Hej.", "ওয়েট, হে", "Yeah.", "Hey, wait.", "Mm."]
norm = lambda t: " ".join(re.findall(r"[a-z0-9]+", t.lower()))


async def main():
    if llm.text_fake():
        sys.exit("needs a text-model key in the environment")
    bad = 0
    for pid in ("downplayer", "anxious"):
        case, spec, init = memory.load("chest_pain", pid)
        mem = memory.PatientMemory(case, spec, init)
        system = (prompts.persona_realtime_instructions(spec, init, "baseline", "calm", opened=True) +
                  '\n\nText rehearsal: reply ONLY with JSON {"speech": "<what you say aloud>"}.')
        hist = [{"role": "user", "content": "Hello."}, {"role": "assistant", "content": spec["opening_line"][:30] + "—"}]
        for line in NOISE:
            tool = mem.tool_output(line, tone=memory.heuristic_tone(line))
            text = (await llm.chat_json(system, hist + [{"role": "user", "content": line},
                    {"role": "user", "content": "[ask_patient_memory returned] " + tool}], temperature=0.8, max_tokens=80)).get("speech", "")
            ratio = difflib.SequenceMatcher(None, norm(spec["opening_line"]), norm(text)).ratio()
            flag = "!! REPEATS OPENING" if ratio > 0.5 or norm(spec["opening_line"])[:25] in norm(text) else ""
            bad += bool(flag)
            print(f"{pid[:3]} | {line:10} -> {text[:90]!r} {flag}")
            hist += [{"role": "user", "content": line}, {"role": "assistant", "content": text}]
    print("repeated openings:", bad)

asyncio.run(main())
