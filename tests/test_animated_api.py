"""Animated patient WebSocket turn loop with a fake renderer and fake TTS (offline, no model, VIP_FAKE=1)."""
import io
import json
import math
import os
import struct
import wave

os.environ["VIP_FAKE"] = "1"

import pytest  # noqa: E402

np = pytest.importorskip("numpy")   # the animated stack (see docs) brings numpy; the base image does not
from fastapi.testclient import TestClient  # noqa: E402

from vip import animated_api  # noqa: E402,F401
from vip.animated import service as svc, tts  # noqa: E402
from vip.server import app  # noqa: E402

client = TestClient(app)
SEEN = {"motion_args": [], "frames": 0}


def make_wav(seconds: float = 1.2, sr: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.sin(np.linspace(0, 440 * seconds, int(sr * seconds))) * 8000).astype("<i2").tobytes())
    return buf.getvalue()


class FakeRender:
    def close(self): pass


class FakeAvatar:
    """Stands in for FastAvatar: records exactly what the renderer is given (audio + expression only, never text)."""
    class av: _render = FakeRender()
    blink_counter = 0

    def __init__(self, portrait): self.portrait = portrait

    def motion(self, wav16k, emotion, intensity, seed):
        SEEN["motion_args"].append((type(wav16k).__name__, emotion, intensity))
        return math.ceil(len(wav16k) / 16000 * 25), None

    def frames(self, motion, n, head_motion=1.0, gestures=None, step=None, stats=None):
        for i in range(n):
            SEEN["frames"] += 1
            yield b"\xff\xd8fake-jpeg" + bytes([i % 256])
        if stats is not None:
            stats.frames, stats.step, stats.total_s = n, step or 3, 0.01


def setup_module(_):
    svc.SERVICE.avatars.clear(); svc.SERVICE.state = "cold"
    svc.SERVICE.avatar_factory = FakeAvatar

    async def fake_synth(text, voice, instructions, hint=""):
        SEEN.setdefault("tts", []).append((text, voice, hint))
        return make_wav(1.2), "fake"
    tts.synth = fake_synth
    import vip.animated_api as api
    api.tts.synth = fake_synth


def teardown_module(_):
    svc.SERVICE.avatar_factory = None
    svc.SERVICE.avatars.clear()


def collect(ws, until=("done", "error")):
    msgs, audio, frames = [], [], []
    while True:
        m = ws.receive()
        if m.get("text") is not None:
            j = json.loads(m["text"]); msgs.append(j)
            if j["type"] in until:
                return msgs, audio, frames
        elif m.get("bytes") is not None:
            b = m["bytes"]
            (audio if b[:1] == b"A" else frames).append(b)


def test_status_lists_the_animated_patient():
    s = client.get("/api/animated/status").json()
    assert "anxious" in s["patients"] and s["patients"]["anxious"]["portrait"].endswith("portrait.png")
    assert client.get(s["patients"]["anxious"]["portrait"]).status_code == 200      # portrait is served


def test_turn_uses_engine_text_and_the_same_audio_drives_the_lips():
    with client.websocket_connect("/ws/animated") as ws:
        ws.send_text(json.dumps({"type": "hello", "patient": "anxious"}))
        ws.send_text(json.dumps({"type": "say", "patient": "anxious", "case": "chest_pain", "history": [], "state": {}}))
        msgs, audio, frames = collect(ws)
    turn = next(m for m in msgs if m["type"] == "turn")
    from vip import prompts
    assert turn["speech"] == prompts.load_case("chest_pain")["opening_line"]           # engine's line, untouched
    phrases = [m for m in msgs if m["type"] == "phrase"]
    assert [p["text"] for p in phrases] and " ".join(p["text"] for p in phrases).split() == turn["speech"].split()
    assert len(audio) == len(phrases) and all(a[5:9] == b"RIFF" for a in audio)         # real WAV bytes go to the browser
    assert len(frames) == sum(p["n_frames"] for p in phrases)                            # 25 fps timeline, one frame per tick
    for p in phrases:
        assert p["n_frames"] == math.ceil(p["dur"] * 25)
    assert all(a == "ndarray" for a, _e, _i in SEEN["motion_args"])                      # renderer got audio, never text
    assert msgs[-1]["type"] == "done"


def test_a_failing_renderer_falls_back_to_audio_only():
    class Boom(FakeAvatar):
        def frames(self, *a, **k):
            raise RuntimeError("coreml exploded")
            yield
    svc.SERVICE.avatars.clear(); svc.SERVICE.avatar_factory = Boom
    try:
        with client.websocket_connect("/ws/animated") as ws:
            ws.send_text(json.dumps({"type": "say", "patient": "anxious", "case": "chest_pain", "history": [], "state": {}}))
            msgs, audio, frames = collect(ws)
    finally:
        svc.SERVICE.avatars.clear(); svc.SERVICE.avatar_factory = FakeAvatar
    assert any(m["type"] == "fallback" for m in msgs) and audio and not frames           # audio still plays, no crash
    assert msgs[-1]["type"] == "done"


def test_cancel_stops_rendering():
    with client.websocket_connect("/ws/animated") as ws:
        ws.send_text(json.dumps({"type": "say", "patient": "anxious", "case": "chest_pain",
                                 "history": [{"role": "doctor", "text": "Tell me everything about the pain."}], "state": {}}))
        ws.send_text(json.dumps({"type": "cancel"}))
        msgs, _a, _f = collect(ws, until=("cancelled",))
    assert msgs[-1]["type"] == "cancelled"


def test_expression_follows_the_engine_state_across_turns():
    with client.websocket_connect("/ws/animated") as ws:
        h = [{"role": "doctor", "text": "Does the pain spread to your arm?"}]
        ws.send_text(json.dumps({"type": "say", "patient": "anxious", "case": "chest_pain", "history": h, "state": {}}))
        msgs, _a, _f = collect(ws)
    turn = next(m for m in msgs if m["type"] == "turn")
    assert turn["plan"]["emotion"] in {"neutral", "fear", "sad", "angry", "happy", "surprise", "contempt", "disgust"}
    assert 0 <= turn["plan"]["intensity"] <= 0.8


def test_wav_helpers_roundtrip():
    x, sr = tts.wav_to_float(make_wav(0.5))
    assert sr == 24000 and abs(len(x) - 12000) < 2
    assert abs(len(tts.resample16k(x, sr)) - 8000) < 2
