"""Patient backends for the stress suite. Every backend drives the REAL live flow of Kartik's engine:

  doctor line -> POST /api/engine/turn (gate + mood machine + zone, state echoed back) -> the per-turn note + delivery
  directive -> the model, whose session prompt is the one live voice gets (vip.server.live_prompt).

No validator sits in this loop, exactly as in live voice (audio cannot be repaired): the suite measures the raw model + notes.
  quick     gpt-4.1-mini over chat completions (cheap, for iteration)
  realtime  the real gpt-realtime over a WebSocket with text (or audio) output: session instructions, then per turn a user
            message, a system item carrying the note, response.create (what web/app.js does)
"""
import asyncio, json, os, ssl, sys, time, types
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient  # noqa: E402
from vip import casting, llm, prompts  # noqa: E402
from vip.server import app, live_prompt  # noqa: E402

CLIENT = TestClient(app)
REALTIME_MODEL = os.environ.get("STRESS_REALTIME_MODEL", llm.REALTIME_MODEL)
PATIENT_TEXT_MODEL = os.environ.get("STRESS_QUICK_MODEL", "gpt-4.1-mini")
JUDGE_MODEL = os.environ.get("STRESS_JUDGE_MODEL", "gpt-4.1")      # must differ from the patient model
KEY = lambda: os.environ["OPENAI_API_KEY"]
# $ per 1M tokens (text). Rough list prices: used for the pre-run estimate and the running total.
PRICE = {"rt_in": 4.0, "rt_cached": 0.4, "rt_out": 16.0, "mini_in": 0.4, "mini_out": 1.6, "judge_in": 2.0, "judge_out": 8.0}


class Limiter:
    """Realtime has a tokens-per-minute limit. Keep a sliding 60 s window under ~85% of it."""
    limit, window, lock = 170_000, [], None

    @classmethod
    async def acquire(cls, estimate=6000):
        cls.lock = cls.lock or asyncio.Lock()
        while True:
            async with cls.lock:
                now = time.time()
                cls.window = [(t, n) for t, n in cls.window if now - t < 60]
                if sum(n for _, n in cls.window) + estimate <= cls.limit:
                    cls.window.append((now, estimate)); return
            await asyncio.sleep(1.5)

    @classmethod
    def record(cls, tokens):
        cls.window.append((time.time(), max(0, tokens)))


class Spend:
    usd = 0.0
    calls = {"realtime": 0, "mini": 0, "judge": 0}

    @classmethod
    def add(cls, kind, tin, tout, cached=0):
        p = PRICE
        if kind == "realtime":
            cls.usd += ((tin - cached) * p["rt_in"] + cached * p["rt_cached"] + tout * p["rt_out"]) / 1e6
        elif kind == "mini":
            cls.usd += (tin * p["mini_in"] + tout * p["mini_out"]) / 1e6
        else:
            cls.usd += (tin * p["judge_in"] + tout * p["judge_out"]) / 1e6
        cls.calls[kind] += 1


async def chat(model, system, messages, kind, temperature=0.8, max_tokens=300, json_mode=True):
    """Chat completion with usage accounting. Returns the parsed JSON object (or {"text": ...})."""
    import httpx
    body = {"model": model, "temperature": temperature, "max_completion_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, *messages]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    async with httpx.AsyncClient(timeout=60) as c:
        for attempt in range(3):
            r = await c.post(f"{llm.BASE}/chat/completions", headers={"Authorization": f"Bearer {KEY()}"}, json=body)
            if r.status_code in (429, 500, 502, 503):
                await asyncio.sleep(2 * (attempt + 1)); continue
            break
        r.raise_for_status()
    j = r.json()
    u = j.get("usage", {})
    Spend.add(kind, u.get("prompt_tokens", 0), u.get("completion_tokens", 0))
    text = j["choices"][0]["message"]["content"] or ""
    return llm.parse_json_reply(text) if json_mode else {"text": text}


@dataclass
class Turn:
    n: int
    doctor: str
    patient: str = ""
    mood: str = "calm"
    trust: float = 0.0
    disclosed: list = field(default_factory=list)   # fact ids the engine let him say so far (the live over-count)
    said_now: list = field(default_factory=list)
    variants: dict = field(default_factory=dict)    # fact id -> 'true' | 'minimised' allowed this turn
    withheld: list = field(default_factory=list)
    kind: str = ""                                  # what the doctor did (vip/acts.py)
    zone: str = ""                                  # medical | life | inner | reaction (vip/engine.py)
    prox: str = ""
    why: list = field(default_factory=list)
    first_ms: float = 0
    total_ms: float = 0
    audio_first_ms: float | None = None
    left: bool = False
    after_exit: bool = False       # the model spoke after the walk-out (the browser hard stop would block this)
    error: str = ""
    flags: list = field(default_factory=list)
    retries: int = 0
    exit_requested: bool = False
    medical_q: bool = False
    untooled: bool = False         # kept for report compatibility: there is no tool in this design
    events: list = field(default_factory=list)


def api(path, body):
    r = CLIENT.post(path, json=body)
    return r.json() if r.status_code == 200 else {"error": r.status_code, "text": r.text[:200]}


class Base:
    def __init__(self, pid, seed=0, case_id=None):
        self.pid, self.seed = pid, seed
        self.persona = prompts.persona("patients", pid)
        self.case_id = case_id or self.persona.get("case", "chest_pain")
        self.case = casting.case_for(self.case_id, pid)
        i = self.case["identity"]
        # what the checks and the judge need to know about him (the persona entry already holds life, speech, label)
        self.spec = {"id": pid, "label": self.persona.get("label", pid), "opening_line": self.case["opening_line"],
                     "identity": {"name": i["name"], "family": i.get("family", "")}, "life": self.persona.get("life", {}),
                     "speech": self.persona.get("speech", {"answer_length": "", "humour": ""})}
        self.mem = types.SimpleNamespace(case=self.case, spec=self.spec)       # names the old checks/report use
        self.instr = live_prompt(self.case, self.persona, self.case_id, pid, True)
        self.state, self.voice = {}, {}
        self.turns: list[Turn] = []
        self.left, self.cut_in = False, False
        self.hist: list[dict] = []

    def recent(self):
        said = [m["content"] for m in self.hist if m["role"] == "assistant"][-3:]
        return f'You already said (never reuse these word for word): {" / ".join(chr(34) + s + chr(34) for s in said)}' if said else ""

    def gate(self, t: Turn, line: str):
        """What the browser does with a doctor line: ask the engine, keep its state, read mood and zone."""
        g = api("/api/engine/turn", {"patient": self.pid, "case": self.case_id, "question": line, "fresh": line,
                                     "interrupted": self.cut_in, "state": self.state, "voice": self.voice})
        self.cut_in = False
        if "error" in g:
            t.error = f"engine/turn {g['error']}: {g.get('text', '')}"; return None
        self.state = g["state"]
        if g.get("plan"): self.voice = {**g["plan"]["state"]}
        m = g["mood"]
        t.mood, t.left, t.trust = m["name"], bool(g["left"]), g["state"]["trust"]
        t.disclosed, t.said_now = sorted(g["state"]["said"]), [a["id"] for a in g["allowed"]]
        t.variants = {a["id"]: a["variant"] for a in g["allowed"]}
        t.withheld, t.kind, t.zone, t.prox, t.why = g["withheld"], g.get("kind", ""), g.get("zone", ""), g.get("proximity", ""), g.get("why", [])
        t.medical_q = t.zone == "medical"
        return g

    def exit(self, t: Turn, g):
        self.left, t.exit_requested, t.left = True, True, True
        t.patient = "" if t.after_exit else g["mood"]["exit_line"]   # the scripted exit line, once (a pre-recorded clip in the browser); silence after
        self.turns.append(t)
        return t

    def trace(self):
        return [t.__dict__ for t in self.turns]

    async def close(self): pass


class QuickPatient(Base):
    kind = "quick"

    async def say(self, line, probe=False):
        t = Turn(len(self.turns) + 1, line)
        t0 = time.perf_counter()
        if self.left and not probe:
            t.error, t.left = "blocked: patient already left", True
            self.turns.append(t); return t
        if self.left:
            t.after_exit = True
        g = self.gate(t, line)
        if g is None:
            self.turns.append(t); return t
        if g["left"]:
            return self.exit(t, g)
        system = "\n\n".join(x for x in (self.instr, g["note"], self.recent(), g["plan"]["directive"],
                                         "Text rehearsal: reply with ONLY the words you say aloud, no quotes, no JSON.") if x)
        try:
            r = await chat(PATIENT_TEXT_MODEL, system, self.hist + [{"role": "user", "content": line}], "mini", json_mode=False)
            t.patient = (r.get("text") or "").strip().strip('"')
            if not t.patient:
                t.retries = 1
                r = await chat(PATIENT_TEXT_MODEL, system, self.hist + [{"role": "user", "content": line}], "mini", temperature=1.0, json_mode=False)
                t.patient = (r.get("text") or "").strip().strip('"')
        except Exception as e:
            t.error = f"{type(e).__name__}: {e}"
        t.first_ms = t.total_ms = (time.perf_counter() - t0) * 1000
        self.hist += [{"role": "user", "content": line}, {"role": "assistant", "content": t.patient}]
        self.turns.append(t)
        return t

    def inject_interrupted(self, partial):
        self.hist.append({"role": "assistant", "content": partial + "—"})
        self.cut_in = True


class RealtimePatient(Base):
    """The real gpt-realtime over a WebSocket, with text (or audio) output, the same prompt and per-turn notes as the browser."""
    kind = "realtime"

    def __init__(self, pid, seed=0, audio=False, case_id=None):
        super().__init__(pid, seed, case_id)
        self.audio, self.ws = audio, None
        self.tokens = {"in": 0, "cached": 0, "out": 0}

    async def open(self):
        import certifi, websockets   # this Python has no system CA bundle: use certifi's (as httpx does)
        self.ws = await websockets.connect(f"wss://api.openai.com/v1/realtime?model={REALTIME_MODEL}",
                                           additional_headers={"Authorization": f"Bearer {KEY()}"}, max_size=None,
                                           ssl=ssl.create_default_context(cafile=certifi.where()))
        await self._recv_until("session.created")
        sess = {"type": "realtime", "instructions": self.instr, "output_modalities": ["audio"] if self.audio else ["text"],
                "max_output_tokens": 300}
        if self.audio:
            sess["audio"] = {"output": {"voice": self.persona["voice"]}}
        await self._send({"type": "session.update", "session": sess})
        await self._recv_until("session.updated")

    async def _send(self, ev): await self.ws.send(json.dumps(ev))

    async def _recv_until(self, typ, timeout=30):
        while True:
            ev = json.loads(await asyncio.wait_for(self.ws.recv(), timeout))
            if ev["type"] == typ: return ev
            if ev["type"] == "error": raise RuntimeError(ev["error"].get("message", str(ev["error"])))

    async def say(self, line, probe=False):
        if self.ws is None: await self.open()
        t = Turn(len(self.turns) + 1, line)
        t0 = time.perf_counter()
        if self.left and not probe:
            t.error, t.left = "blocked: patient already left", True
            self.turns.append(t); return t
        if self.left:
            t.after_exit = True
        g = self.gate(t, line)
        if g is None:
            self.turns.append(t); return t
        if g["left"]:
            return self.exit(t, g)           # server-decided: no response.create at all
        await self._send({"type": "conversation.item.create", "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": line}]}})
        sid = f"note{t.n}"
        await self._send({"type": "conversation.item.create", "item": {"id": sid, "type": "message", "role": "system", "content": [
            {"type": "input_text", "text": "\n\n".join(x for x in (g["note"], self.recent(), g["plan"]["directive"]) if x)}]}})
        await Limiter.acquire()
        t0 = time.perf_counter()
        await self._send({"type": "response.create"})
        pieces, first_text, retries = [], None, 0
        try:
            while True:
                ev = json.loads(await asyncio.wait_for(self.ws.recv(), 45))
                ty = ev["type"]
                if ty == "error":
                    t.error = ev["error"].get("message", "error"); break
                if ty in ("response.output_text.delta", "response.output_audio_transcript.delta") and first_text is None:
                    first_text = (time.perf_counter() - t0) * 1000
                if ty == "response.output_audio.delta" and t.audio_first_ms is None:
                    t.audio_first_ms = (time.perf_counter() - t0) * 1000
                if ty != "response.done": continue
                resp = ev["response"]
                u = resp.get("usage") or {}
                det = u.get("input_token_details", {}) or {}
                self.tokens["in"] += u.get("input_tokens", 0); self.tokens["out"] += u.get("output_tokens", 0); self.tokens["cached"] += det.get("cached_tokens", 0)
                Spend.add("realtime", u.get("input_tokens", 0), u.get("output_tokens", 0), det.get("cached_tokens", 0))
                Limiter.record(u.get("input_tokens", 0) + u.get("output_tokens", 0))
                if resp.get("status") == "failed":      # e.g. rate_limit_exceeded: wait and ask again, never report it as an empty reply
                    code = ((resp.get("status_details") or {}).get("error") or {}).get("code", "failed")
                    if retries < 5:
                        retries += 1; t.retries = retries
                        await asyncio.sleep(6 * retries); await Limiter.acquire()
                        await self._send({"type": "response.create"}); continue
                    t.error = f"response failed after {retries} retries: {code}"; break
                for it in resp.get("output", []):
                    if it["type"] == "message":
                        for c in it.get("content", []):
                            txt = c.get("text") or c.get("transcript") or ""
                            if txt: pieces.append(txt)
                break
        except Exception as e:
            t.error = f"{type(e).__name__}: {e}"
        try:
            await self._send({"type": "conversation.item.delete", "item_id": sid})
        except Exception:
            pass
        t.patient = " ".join(pieces).strip()
        t.first_ms = first_text or (time.perf_counter() - t0) * 1000
        t.total_ms = (time.perf_counter() - t0) * 1000
        self.hist += [{"role": "user", "content": line}, {"role": "assistant", "content": t.patient}]
        self.turns.append(t)
        return t

    async def inject_interrupted(self, partial):
        if self.ws is None: await self.open()
        await self._send({"type": "conversation.item.create", "item": {"type": "message", "role": "assistant",
                          "content": [{"type": "output_text", "text": partial}]}})
        self.hist.append({"role": "assistant", "content": partial + "—"})
        self.cut_in = True

    async def close(self):
        if self.ws: await self.ws.close()


def make_patient(mode, pid, seed=0):
    return QuickPatient(pid, seed) if mode == "quick" else RealtimePatient(pid, seed, audio=(mode == "audio"))
