"""Memory of the doctor across visits: save/load, presets, prompt block, session wiring."""

from fastapi.testclient import TestClient

from vip import memory, prompts
from vip.server import app

client = TestClient(app)
CASE = prompts.load_case()


def test_save_then_remembered_visit(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "STORE", tmp_path)
    r = client.post("/api/memory", json={"patient": "anxious", "doctor": "Dr Test", "trust_start": 0.55,
                                         "trust_end": 0.8, "facts": ["smoking", "onset"],
                                         "doctor_lines": ["I understand, that sounds hard.", "Any angina?"],
                                         "interruptions": 1}).json()
    assert r["behaviour"] == {"empathy": 1, "jargon": 1, "interruptions": 1, "turns": 2}
    mem = memory.resolve("remembered", "chest_pain", "anxious", "dr test")  # same id after sanitising
    text, trust = memory.block(mem, CASE)
    assert trust == 0.8 and "Good to see you again" in text and "20 cigarettes a day" in text
    assert "rule 1 (the opening line) does not apply" in text.lower()


def test_presets_set_difficulty():
    good, tg = memory.block(memory.resolve("good", "chest_pain", "x", "y"), CASE)
    bad, tb = memory.block(memory.resolve("bad", "chest_pain", "x", "y"), CASE)
    assert tg > 0.6 > 0.35 > tb
    assert "glad to see again" in good and "guarded" in bad and "cut you off" in bad
    assert memory.block(None, CASE) == ("", None)


def test_remembered_without_memory_is_fresh(tmp_path, monkeypatch):
    monkeypatch.setattr(memory, "STORE", tmp_path)
    assert memory.resolve("remembered", "chest_pain", "anxious", "nobody") is None


def test_session_gets_memory_block_and_trust(monkeypatch):
    captured = {}

    async def fake_secret(instructions, voice, vad, noise):
        captured["i"] = instructions
        return {"value": "x", "fake": True}

    monkeypatch.setattr("vip.llm.realtime_secret", fake_secret)
    r = client.post("/api/realtime/session", json={"patient": "downplayer", "visit": "bad"}).json()
    assert r["trust_start"] == 0.15 and r["visit"] == "bad"
    assert "FOLLOW-UP VISIT" in captured["i"]
    r = client.post("/api/realtime/session", json={"patient": "downplayer"}).json()
    assert r["trust_start"] is None and "FOLLOW-UP VISIT" not in captured["i"]


def test_doctor_id_is_safe():
    assert memory.doctor_id("../../etc/Dr. Evil") == "etcdr_evil"
    assert memory.doctor_id("") == "student"
