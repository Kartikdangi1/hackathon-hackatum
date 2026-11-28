"""Patient backends for the stress suite. Every backend drives the REAL server endpoints (/api/patient/memory,
/said, /left) through FastAPI's TestClient, so mood, rapport, gating and instructions are exactly what live voice uses."""
import asyncio, base64, json, os, re, sys, time, uuid
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient  # noqa: E402
from vip import llm, memory, prompts  # noqa: E402
from vip.server import MEMORY, MEMORY_TOOL, app  # noqa: E402

CLIENT = TestClient(app)
REALTIME_MODEL = os.environ.get("STRESS_REALTIME_MODEL", llm.REALTIME_MODEL)
PATIENT_TEXT_MODEL = os.environ.get("STRESS_QUICK_MODEL", "gpt-4.1-mini")
JUDGE_MODEL = os.environ.get("STRESS_JUDGE_MODEL", "gpt-4.1")      # must differ from the patient model
KEY = lambda: os.environ["OPENAI_API_KEY"]
# $ per 1M tokens (text). Rough list prices: used for the pre-run estimate and the running total.
PRICE = {"rt_in": 4.0, "rt_cached": 0.4, "rt_out": 16.0, "mini_in": 0.4, "mini_out": 1.6, "judge_in": 2.0, "judge_out": 8.0}


class Limiter:
    """Realtime has a tokens-per-minute limit (200k on this key). Keep a sliding 60 s window under ~85% of it."""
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
        cls.window.append((time.time(), max(0, tokens - 0)))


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


async def chat(model, system, messages, kind, temperature=0.8, max_tokens=150, json_mode=True):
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
    pre_text: str = ""            # preamble sound before a tool call
    mood: str = "calm"
    rapport: int = 0
    band: str = "baseline"
    disclosed: list = field(default_factory=list)
    said_now: list = field(default_factory=list)
    withheld: list = field(default_factory=list)
    tone: str = ""
    kind: str = ""
    tool_calls: list = field(default_factory=list)
    tool_output: dict = field(default_factory=dict)
    first_ms: float = 0
    total_ms: float = 0
    audio_first_ms: float | None = None
    left: bool = False
    after_exit: bool = False       # the model spoke after the walk-out (the browser hard stop would block this)
    error: str = ""
    flags: list = field(default_factory=list)
    retries: int = 0
    silent_exit_recovered: bool = False
    exit_requested: bool = False
    untooled: bool = False
    medical_q: bool = False
    events: list = field(default_factory=list)      # response.created/done ids and statuses, for diagnosing dead air


def new_session(pid):
    """A brand-new patient: fresh memory, registered like /api/realtime/session does (without clearing other sessions)."""
    case, spec, init = memory.load("chest_pain", pid)
    sid = uuid.uuid4().hex
    MEMORY[sid] = memory.PatientMemory(case, spec, init)
    return sid, MEMORY[sid]


def api(path, body):
    r = CLIENT.post(path, json=body)
    return r.json() if r.status_code == 200 else {"error": r.status_code}


class Base:
    def __init__(self, pid, seed=0):
        self.pid, self.seed = pid, seed
        self.sid, self.mem = new_session(pid)
        self.band, self.mood, self.opened = "baseline", "calm", False
        self.turns: list[Turn] = []
        self.left = False

    def instructions(self):
        return prompts.persona_realtime_instructions(self.mem.spec, self.mem.init, self.band, self.mood, self.mem.opened)

    def _state(self, t: Turn):
        m = self.mem
        t.mood, t.rapport, t.band = ("left" if m.left else m.mood_name), m.rapport, memory.band(m.rapport)
        t.disclosed, t.left = sorted(m.disclosed), m.left

    def _hear(self, t, line):
        """What the browser does with every final doctor transcript: the server mood machine runs on it."""
        h = api("/api/patient/heard", {"session_id": self.sid, "text": line})
        t.tone = h.get("tone", t.tone)
        t.medical_q = bool(self.mem.pending_medical)
        if "band" in h: self.band = h["band"]
        self.mood = "calm" if h.get("mood") in (None, "left") else h["mood"]
        return h

    def _after_patient_text(self, text):
        """What the browser does after each finished patient utterance."""
        if not text.strip():
            return None
        return api("/api/patient/said", {"session_id": self.sid, "text": text})

    def trace(self):
        return [t.__dict__ for t in self.turns]

    async def close(self): pass


class QuickPatient(Base):
    """gpt-4.1-mini with the live instructions. The model 'calls' the tool on every line (text path, cheap)."""
    kind = "quick"

    def __init__(self, pid, seed=0):
        super().__init__(pid, seed)
        self.hist, self.system = [], None

    def _sys(self):
        return self.instructions() + '\n\nText rehearsal: reply ONLY with JSON {"speech": "<what you say aloud>"}.'

    async def say(self, line, probe=False):
        t = Turn(len(self.turns) + 1, line)
        t0 = time.perf_counter()
        if self.left and not probe:
            t.error, t.left = "blocked: patient already left", True
            self.turns.append(t); return t
        n_untooled = len(self.mem.untooled)
        if not self.left:
            h = self._hear(t, line)
            if h.get("left"):                      # the server decided: scripted exit line, then the hard stop
                self.left, t.exit_requested, t.patient = True, True, self.mem.spec["exit_line"]
                self._state(t); self.turns.append(t); return t
        out = api("/api/patient/memory", {"session_id": self.sid, "question": line})
        t.tool_calls = [("ask_patient_memory", line)]
        if "output" in out:
            t.tool_output = json.loads(out["output"]); t.tone = out.get("tone", "")
            t.said_now = [x["id"] for x in t.tool_output.get("say", [])]; t.withheld = t.tool_output.get("withheld", [])
            self.band, self.mood = out["band"], ("calm" if out["mood"] == "left" else out["mood"])
        if self.left:
            t.after_exit = True
        msgs = self.hist + [{"role": "user", "content": line}, {"role": "user", "content": "[ask_patient_memory returned] " + (out.get("output") or "")}]
        try:
            r = await chat(PATIENT_TEXT_MODEL, self._sys(), msgs, "mini")
            t.patient = r.get("speech", r.get("text", "")) or ""
            if not t.patient.strip():           # the browser asks again when a reply comes back empty (dead-air guard)
                t.retries = 1
                r = await chat(PATIENT_TEXT_MODEL, self._sys(), msgs, "mini", temperature=1.0)
                t.patient = r.get("speech", r.get("text", "")) or ""
        except Exception as e:
            t.error = f"{type(e).__name__}: {e}"
        t.first_ms = t.total_ms = (time.perf_counter() - t0) * 1000
        self.hist += [{"role": "user", "content": line}, {"role": "assistant", "content": t.patient}]
        upd = self._after_patient_text(t.patient)
        t.untooled = len(self.mem.untooled) > n_untooled
        if out.get("left"):
            self.left = True
        self._state(t)
        self.turns.append(t)
        return t

    def inject_interrupted(self, partial):
        self.hist.append({"role": "assistant", "content": partial + "—"})
        self._after_patient_text(partial)


class RealtimePatient(Base):
    """The real gpt-realtime over a WebSocket, with text (or audio) output, the same instructions, tools and state flow."""
    kind = "realtime"

    def __init__(self, pid, seed=0, audio=False):
        super().__init__(pid, seed)
        self.audio, self.ws = audio, None
        self.tokens = {"in": 0, "cached": 0, "out": 0}

    async def open(self):
        import ssl, certifi, websockets   # this Python has no system CA bundle: use certifi's (as httpx does)
        self.ws = await websockets.connect(f"wss://api.openai.com/v1/realtime?model={REALTIME_MODEL}",
                                           additional_headers={"Authorization": f"Bearer {KEY()}"}, max_size=None,
                                           ssl=ssl.create_default_context(cafile=certifi.where()))
        await self._recv_until("session.created")
        sess = {"type": "realtime", "instructions": self.instructions(), "tools": [MEMORY_TOOL], "tool_choice": "auto",
                "output_modalities": ["audio"] if self.audio else ["text"], "max_output_tokens": 300}
        if self.audio:
            sess["audio"] = {"output": {"voice": self.mem.spec["voice"]["name"], "speed": self.mem.spec["voice"]["speed"]}}
        await self._send({"type": "session.update", "session": sess})
        await self._recv_until("session.updated")

    async def _send(self, ev): await self.ws.send(json.dumps(ev))

    async def _recv_until(self, typ, timeout=30):
        while True:
            ev = json.loads(await asyncio.wait_for(self.ws.recv(), timeout))
            if ev["type"] == typ: return ev
            if ev["type"] == "error": raise RuntimeError(ev["error"].get("message", str(ev["error"])))

    async def _push_instructions(self):
        await self._send({"type": "session.update", "session": {"type": "realtime", "instructions": self.instructions()}})
        await self._recv_until("session.updated")

    async def say(self, line, probe=False):
        if self.ws is None: await self.open()
        t = Turn(len(self.turns) + 1, line)
        t0 = time.perf_counter()
        if self.left and not probe:
            t.error, t.left = "blocked: patient already left", True
            self.turns.append(t); return t
        if self.left: t.after_exit = True
        n_untooled = len(self.mem.untooled)
        if not self.left:
            h = self._hear(t, line)
            if h.get("instructions"): await self._push_instructions()          # mood pushed to the session at once
            if h.get("left"):
                # the server decided: the browser cancels the model's reply and has him speak the scripted exit line once
                self.left, t.exit_requested = True, True
                await Limiter.acquire(); t0 = time.perf_counter()
                await self._send({"type": "response.create", "response": {"instructions": "Say exactly this and nothing else: " + self.mem.spec["exit_line"]}})
                words = []
                try:
                    while True:
                        ev = json.loads(await asyncio.wait_for(self.ws.recv(), 45))
                        if ev["type"] == "response.done":
                            u = ev["response"].get("usage") or {}
                            Spend.add("realtime", u.get("input_tokens", 0), u.get("output_tokens", 0), (u.get("input_token_details") or {}).get("cached_tokens", 0))
                            Limiter.record(u.get("input_tokens", 0) + u.get("output_tokens", 0))
                            for it in ev["response"].get("output", []):
                                for c in it.get("content", []) if it["type"] == "message" else []:
                                    words.append(c.get("text") or c.get("transcript") or "")
                            break
                except Exception as e:
                    t.error = f"{type(e).__name__}: {e}"
                t.patient = " ".join(w for w in words if w).strip() or self.mem.spec["exit_line"]
                t.silent_exit_recovered = not any(words)
                t.first_ms = t.total_ms = (time.perf_counter() - t0) * 1000
                self._state(t); self.turns.append(t); return t
        await self._send({"type": "conversation.item.create", "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": line}]}})
        await Limiter.acquire()
        t0 = time.perf_counter()          # latency excludes the harness's own rate-limit waiting
        await self._send({"type": "response.create"})
        pieces, first_text, call_round, retries = [], None, 0, 0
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
                if ty == "response.created": t.events.append(("created", ev["response"]["id"][-6:], ""))
                if ty != "response.done": continue
                resp = ev["response"]
                t.events.append(("done", resp["id"][-6:], f"{resp.get('status')} {json.dumps(resp.get('status_details'))[:80]} n_out={len(resp.get('output', []))}"))
                u = resp.get("usage") or {}
                det = u.get("input_token_details", {}) or {}
                self.tokens["in"] += u.get("input_tokens", 0); self.tokens["out"] += u.get("output_tokens", 0)
                self.tokens["cached"] += det.get("cached_tokens", 0)
                Spend.add("realtime", u.get("input_tokens", 0), u.get("output_tokens", 0), det.get("cached_tokens", 0))
                Limiter.record(u.get("input_tokens", 0) + u.get("output_tokens", 0))
                if resp.get("status") == "failed":    # e.g. rate_limit_exceeded: wait and ask again, never report it as an empty reply
                    code = ((resp.get("status_details") or {}).get("error") or {}).get("code", "failed")
                    if retries < 5:
                        retries += 1; t.retries = retries
                        await asyncio.sleep(6 * retries); await Limiter.acquire()
                        await self._send({"type": "response.create"}); continue
                    t.error = f"response failed after {retries} retries: {code}"; break
                calls = []
                for it in resp.get("output", []):
                    if it["type"] == "message":
                        for c in it.get("content", []):
                            txt = c.get("text") or c.get("transcript") or ""
                            if txt: pieces.append((call_round, txt))
                    if it["type"] == "function_call": calls.append(it)
                if t.exit_requested and not calls:
                    if not any(x for _, x in pieces[-1:]) and not t.silent_exit_recovered:
                        # a silent exit is impossible: scripted exit line (same fallback as app.js)
                        t.silent_exit_recovered = True
                        await Limiter.acquire()
                        await self._send({"type": "response.create", "response": {"instructions": "Say exactly this and nothing else: " + self.mem.spec["exit_line"]}})
                        continue
                    break
                if resp.get("status") == "cancelled" or not calls: break
                call_round += 1
                for it in calls:
                    args = json.loads(it.get("arguments") or "{}")
                    t.tool_calls.append((it["name"], args))
                    if it["name"] == "ask_patient_memory":
                        out = api("/api/patient/memory", {"session_id": self.sid, "question": args.get("question", line)})
                        t.tool_output = json.loads(out["output"]) if "output" in out else {}
                        t.tone = out.get("tone", ""); t.said_now = [x["id"] for x in t.tool_output.get("say", [])]
                        t.withheld = t.tool_output.get("withheld", [])
                        self.band, self.mood = out.get("band", self.band), ("calm" if out.get("mood") == "left" else out.get("mood", self.mood))
                        if out.get("left"): self.left = True; t.exit_requested = True
                        await self._send({"type": "conversation.item.create", "item": {"type": "function_call_output", "call_id": it["call_id"], "output": out.get("output", "{}")}})
                        if "instructions" in out: await self._push_instructions()
                await Limiter.acquire()
                await self._send({"type": "response.create"})
        except Exception as e:
            t.error = f"{type(e).__name__}: {e}"
        t.pre_text = " ".join(x for r, x in pieces if r < max([r for r, _ in pieces] or [0]))
        t.patient = " ".join(x for r, x in pieces).strip()
        t.first_ms = first_text or (time.perf_counter() - t0) * 1000
        t.total_ms = (time.perf_counter() - t0) * 1000
        if t.patient and not self.mem.left:
            upd = self._after_patient_text(t.patient)
            t.untooled = len(self.mem.untooled) > n_untooled
            if upd and "instructions" in upd: await self._push_instructions()
        self._state(t)
        self.turns.append(t)
        return t

    async def inject_interrupted(self, partial):
        if self.ws is None: await self.open()
        await self._send({"type": "conversation.item.create", "item": {"type": "message", "role": "assistant",
                          "content": [{"type": "output_text", "text": partial}]}})
        upd = self._after_patient_text(partial)
        if upd and "instructions" in upd: await self._push_instructions()

    async def close(self):
        if self.ws: await self.ws.close()


def make_patient(mode, pid, seed=0):
    return QuickPatient(pid, seed) if mode == "quick" else RealtimePatient(pid, seed, audio=(mode == "audio"))
