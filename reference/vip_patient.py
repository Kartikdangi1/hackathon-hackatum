"""
VIP - Virtual Interview Patient (hackaTUM / Avelios)
Pipeline per turn:
  student text -> [OpenAI classifier: which case facts were asked?] -> fact graph unlock + trust update
              -> [OpenAI LLM: patient reply, streamed, sees ONLY unlocked facts]
              -> [Qwen3-TTS instruct realtime, WebSocket: voice steered by persona + trust]
Logs latency for every stage.

Run:
  export OPENAI_API_KEY=...        # the capped key from Avelios works
  export DASHSCOPE_API_KEY=...     # Alibaba Model Studio, Singapore/international region
  pip install openai websockets sounddevice numpy
  python vip_patient.py downplayer          # or: anxious
  python vip_patient.py anxious --text      # text-only fallback (no TTS)
"""
import asyncio
import base64
import json
import os
import queue
import sys
import threading
import time
import uuid
import wave

import websockets
from openai import AsyncOpenAI

try:
    import sounddevice as sd
except Exception:  # no audio device / not installed -> just save wav files
    sd = None

# ---------------------------------------------------------------- config
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")         # patient voice/brain
CLASSIFIER_MODEL = os.getenv("CLASSIFIER_MODEL", OPENAI_MODEL)    # fact router
QWEN_MODEL = os.getenv("QWEN_TTS_MODEL", "qwen3-tts-instruct-flash-realtime")
QWEN_URL = os.getenv("QWEN_TTS_URL", "wss://dashscope-intl.aliyuncs.com/api-ws/v1/realtime")
QWEN_VOICE = os.getenv("QWEN_VOICE", "Ethan")  # check the Qwen-TTS voice list; pick a male English voice
SAMPLE_RATE = 24000

# ---------------------------------------------------------------- case: fact graph
# levels: what the patient says on 1st ask, on follow-up, on further follow-up.
# requires: fact ids that must be unlocked first.  sensitive: last level needs trust.
FACTS = {
    "reason_for_visit": {"topic": "why they came in today",
        "levels": ["Honestly, it's probably nothing. My wife made me come."]},
    "chest_tightness": {"topic": "chest symptoms, pain, tightness, what 'nothing' feels like",
        "levels": ["A bit of tightness in my chest.",
                   "Mostly when I climb the stairs at the depot. Started Tuesday."]},
    "episode_pattern": {"topic": "how long episodes last, what makes it better or worse",
        "requires": ["chest_tightness"],
        "levels": ["Couple of minutes. Goes away if I stand still."]},
    "arm_radiation": {"topic": "pain spreading anywhere, arm, jaw, back",
        "requires": ["chest_tightness"],
        "levels": ["Sometimes into my left arm. I blame the steering wheel."]},
    "breathless": {"topic": "shortness of breath",
        "levels": ["A bit puffed on the stairs, but I'm not twenty any more."]},
    "smoking": {"topic": "smoking, tobacco, cigarettes, nicotine",
        "levels": ["Now and then.", "Twenty a day, for thirty years. I'm very good at it."]},
    "medication": {"topic": "medication, tablets, pills, prescriptions",
        "sensitive": True,
        "levels": ["Nothing special.", "Blood-pressure tablets.",
                   "...I forget them half the time, if I'm honest."]},
    "job": {"topic": "work, occupation, daily routine",
        "levels": ["I drive lorries. Long shifts, lots of sitting."]},
    "family_history": {"topic": "family illnesses, parents, heart problems in family",
        "levels": ["My dad had a heart attack at sixty."]},
    "alcohol": {"topic": "alcohol, drinking", "sensitive": True,
        "levels": ["Socially.", "A few beers most evenings."]},
    "negatives": {"topic": "fever, cough, allergies, other illnesses",
        "levels": ["No fever, no cough. No allergies that I know of."]},
}

PERSONAS = {
    "downplayer": {
        "style": ("You are Frank, 58, lorry driver. Dry humour, downplays everything, short answers, "
                  "never admits worry directly. Lay language only."),
        "first_ask_levels": 1,      # gives the minimal version first
        "start_trust": 0.3, "trust_to_confide": 0.5,
        "voice": {"low": "Middle-aged man, gruff and flat, understated, slightly dismissive, unhurried.",
                  "high": "Middle-aged man, gruff but warmer, a little more open, slower and quieter."},
    },
    "anxious": {
        "style": ("You are Frank, 58, lorry driver. Anxious and chatty, worries out loud, asks the doctor "
                  "if it's serious, over-explains. Lay language only."),
        "first_ask_levels": 2,      # volunteers more on first ask
        "start_trust": 0.4, "trust_to_confide": 0.6,
        "voice": {"low": "Nervous middle-aged man, speaks fast with hesitations and small pauses, voice slightly shaky.",
                  "high": "Middle-aged man, still a bit worried but calmer, steadier pace, relieved tone."},
    },
}


class State:
    def __init__(self, persona):
        self.level = {fid: -1 for fid in FACTS}
        self.level["reason_for_visit"] = 0          # spontaneous fact
        self.trust = persona["start_trust"]
        self.history = []                            # chat messages


# ---------------------------------------------------------------- persona engine
async def classify(oai, student, history):
    topics = "\n".join(f"- {fid}: {f['topic']}" for fid, f in FACTS.items())
    recent = "\n".join(f"{m['role']}: {m['content']}" for m in history[-4:])
    resp = await oai.chat.completions.create(
        model=CLASSIFIER_MODEL,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content":
            "You route a medical student's question to case topics. Return JSON "
            '{"asked": [topic ids], "rapport": -1|0|1}. '
            "'asked' = topics the student is asking about now; vague follow-ups like 'tell me more' "
            "refer to the topic of the previous exchange. rapport: 1 if empathic/acknowledging, "
            "-1 if dismissive/rude/interrupting, else 0.\nTopics:\n" + topics},
            {"role": "user", "content": f"Recent conversation:\n{recent}\n\nStudent now: {student}"}],
    )
    data = json.loads(resp.choices[0].message.content)
    return [a for a in data.get("asked", []) if a in FACTS], int(data.get("rapport", 0))


def unlock(state, persona, asked):
    newly, withheld = [], []
    for fid in asked:
        f = FACTS[fid]
        if any(state.level[r] < 0 for r in f.get("requires", [])):
            continue
        cur, top = state.level[fid], len(f["levels"]) - 1
        target = min(cur + (persona["first_ask_levels"] if cur < 0 else 1), top)
        if f.get("sensitive") and target == top and state.trust < persona["trust_to_confide"]:
            target = max(cur, top - 1)
            withheld.append(fid)
        if target > cur:
            state.level[fid] = target
            newly.append(fid)
    return newly, withheld


def build_system_prompt(persona, state, newly, withheld):
    known = [" ".join(FACTS[fid]["levels"][: lvl + 1]) for fid, lvl in state.level.items() if lvl >= 0]
    p = [persona["style"],
         "You are the patient in a consultation. Reply in 1-3 short spoken sentences. No stage directions.",
         "FACTS YOU HAVE ALREADY SHARED OR MAY SHARE (stay consistent with these, reuse the wording loosely):",
         *[f"- {k}" for k in known]]
    if newly:
        p.append("THE DOCTOR JUST ASKED ABOUT THIS. Reveal exactly this now, in your own words: "
                 + " | ".join(FACTS[f]["levels"][state.level[f]] for f in newly))
    if withheld:
        p.append("You were asked about something you are embarrassed about ("
                 + ", ".join(FACTS[f]["topic"] for f in withheld)
                 + "). Do NOT give more detail yet; deflect in character.")
    p.append("RULES: Never invent symptoms, diagnoses or history beyond the facts above. "
             "Never use medical jargon. If asked about something not listed, be vague "
             "('not that I've noticed... why?') instead of a firm yes or no.")
    return "\n".join(p)


def voice_instruction(persona, state):
    return persona["voice"]["high" if state.trust >= persona["trust_to_confide"] else "low"]


# ---------------------------------------------------------------- audio out
class Player:
    """Plays PCM16 mono chunks in a background thread so the event loop never blocks."""
    def __init__(self):
        self.q = queue.Queue()
        self.stream = None
        if sd:
            self.stream = sd.RawOutputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16")
            self.stream.start()
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            self.stream.write(self.q.get())

    def play(self, pcm):
        if self.stream:
            self.q.put(pcm)


async def send(ws, event):
    await ws.send(json.dumps({"event_id": f"event_{uuid.uuid4().hex}", **event}))


async def open_tts():
    ws = await websockets.connect(
        f"{QWEN_URL}?model={QWEN_MODEL}",
        additional_headers={"Authorization": f"Bearer {os.environ['DASHSCOPE_API_KEY']}"},
        max_size=None,
    )
    first = json.loads(await ws.recv())
    if first.get("type") != "session.created":
        raise RuntimeError(f"TTS handshake failed: {first}")
    return ws


async def receive_audio(ws, player, frames, t0, timings):
    async for raw in ws:
        ev = json.loads(raw)
        t = ev.get("type")
        if t == "response.audio.delta":
            pcm = base64.b64decode(ev["delta"])
            timings.setdefault("first_audio", time.perf_counter() - t0)
            player.play(pcm)
            frames.append(pcm)
        elif t == "error":
            print("\n[TTS error]", ev.get("error"))
        elif t == "session.finished":
            break


# ---------------------------------------------------------------- one turn
async def turn(oai, persona, state, student, player, turn_no, use_tts):
    t0 = time.perf_counter()
    timings = {}
    # open the TTS socket while the classifier runs, to hide the handshake
    tts_task = asyncio.create_task(open_tts()) if use_tts else None

    asked, rapport = await classify(oai, student, state.history)
    timings["classify"] = time.perf_counter() - t0
    state.trust = max(0.0, min(1.0, state.trust + 0.15 * rapport))
    newly, withheld = unlock(state, persona, asked)

    ws = receiver = None
    frames = []
    if use_tts:
        ws = await tts_task
        await send(ws, {"type": "session.update", "session": {
            "mode": "server_commit", "voice": QWEN_VOICE, "language_type": "English",
            "response_format": "pcm", "sample_rate": SAMPLE_RATE,
            "instructions": voice_instruction(persona, state),   # instruct model only
            "optimize_instructions": False}})
        receiver = asyncio.create_task(receive_audio(ws, player, frames, t0, timings))

    messages = [{"role": "system", "content": build_system_prompt(persona, state, newly, withheld)},
                *state.history[-10:], {"role": "user", "content": student}]
    stream = await oai.chat.completions.create(
        model=OPENAI_MODEL, messages=messages, stream=True, max_completion_tokens=120)

    reply, buf = "", ""
    print("Patient: ", end="", flush=True)
    async for chunk in stream:
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta.content or ""
        if not delta:
            continue
        timings.setdefault("first_token", time.perf_counter() - t0)
        print(delta, end="", flush=True)
        reply += delta
        buf += delta
        # forward to TTS in phrase-sized pieces
        if ws and (buf.rstrip().endswith((".", "!", "?", ",", "...")) or len(buf) > 40):
            await send(ws, {"type": "input_text_buffer.append", "text": buf})
            buf = ""
    print()

    if ws:
        if buf:
            await send(ws, {"type": "input_text_buffer.append", "text": buf})
        await send(ws, {"type": "input_text_buffer.commit"})
        await send(ws, {"type": "session.finish"})
        await receiver
        await ws.close()
        with wave.open(f"turn_{turn_no:02d}.wav", "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SAMPLE_RATE)
            w.writeframes(b"".join(frames))

    timings["total_text"] = time.perf_counter() - t0
    state.history += [{"role": "user", "content": student}, {"role": "assistant", "content": reply}]

    # state panel (show this on screen during the demo)
    unlocked = {f: l for f, l in state.level.items() if l >= 0}
    print(f"  [asked={asked} newly={newly} withheld={withheld} rapport={rapport:+d} trust={state.trust:.2f}]")
    print(f"  [unlocked={unlocked}]")
    print("  [latency s] " + "  ".join(f"{k}={v:.2f}" for k, v in timings.items()))


async def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    persona = PERSONAS[args[0] if args else "downplayer"]
    use_tts = "--text" not in sys.argv
    oai = AsyncOpenAI()
    state = State(persona)
    player = Player()
    print("Type the doctor's lines. Ctrl+C to quit.\n")
    n = 0
    while True:
        student = await asyncio.to_thread(input, "Doctor: ")
        if student.strip():
            n += 1
            await turn(oai, persona, state, student.strip(), player, n, use_tts)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
