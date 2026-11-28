"""One-shot measurement for the before/after comparison of a persona rewrite (docs/06-prototype/lean-personas.md).
  prompt tokens per persona (session prompt + a typical per-turn note), PriMock57 style numbers and 5 off-script answers per persona.
Usage: python scripts/measure.py --out out/before/measure.json   (needs OPENAI_API_KEY for the answers)"""
import argparse, asyncio, json, os, sys, statistics as st
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
env = ROOT / ".env"
if env.exists() and "OPENAI_API_KEY" not in os.environ:
    for ln in env.read_text().splitlines():
        if ln.startswith("OPENAI_API_KEY="): os.environ["OPENAI_API_KEY"] = ln.split("=", 1)[1].strip().strip('"')
os.environ.pop("VIP_FAKE", None)
from vip import casting, engine, naturalness, prompts  # noqa: E402
from vip.engine_api import TextTurn, engine_patient_turn  # noqa: E402
from vip.server import live_prompt  # noqa: E402

OFF = ["How do you get to work?", "What do you think is causing it?", "What scares you most?", "What does your wife think?", "Any plans for the weekend?"]


def tokens(text):
    try:
        import tiktoken
        return len(tiktoken.get_encoding("o200k_base").encode(text))
    except Exception:
        return round(len(text) / 4)


async def answers(pid, qs):
    cid = prompts.persona("patients", pid).get("case", "chest_pain")
    hist = [{"role": "doctor", "text": "(enters)"}]
    op = await engine_patient_turn(TextTurn(case=cid, patient=pid, history=[], state={}))
    hist += [{"role": "patient", "text": op["speech"]}, {"role": "doctor", "text": "Hello, please take a seat."}, {"role": "patient", "text": "Hello."}]
    st_, out = {}, []
    for q in qs:
        hist.append({"role": "doctor", "text": q})
        r = await engine_patient_turn(TextTurn(case=cid, patient=pid, history=hist, state=st_))
        st_ = r["state"]; hist.append({"role": "patient", "text": r["speech"]}); out.append((q, r["speech"]))
    return out


async def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--personas", nargs="*", default=["downplayer", "anxious", "proud_widow"])
    a = ap.parse_args(); res = {}
    for pid in a.personas:
        p = prompts.persona("patients", pid); cid = p.get("case", "chest_pain"); case = casting.case_for(cid, pid)
        sess = live_prompt(case, p, cid, pid, True)
        note = engine.turn(case, pid, {}, "How do you get to work?")["note"]
        qs = OFF if cid == "chest_pain" else ["How do you get to the shops?", "What do you think is causing it?", "What scares you most?", "What does your daughter think?", "Any plans for the weekend?"]
        res[pid] = {"session_prompt_tokens": tokens(sess), "turn_note_tokens": tokens(note), "answers": await answers(pid, qs)}
        print(pid, "prompt tokens", res[pid]["session_prompt_tokens"], "note", res[pid]["turn_note_tokens"])
    Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False))

asyncio.run(main())
