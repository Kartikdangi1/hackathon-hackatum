"""Inner life: every feeling is grounded in the case, and it reaches the live voice prompt."""

import json

from fastapi.testclient import TestClient

from vip import inner_life, prompts
from vip.server import app


def test_every_line_cites_real_evidence():
    data = json.loads(inner_life.DATA.read_text(encoding="utf-8"))
    for case_id, life in data.items():
        if case_id.startswith("_"):
            continue
        case = prompts.load_case(case_id)
        facts = {f["id"] for f in case["facts"]}
        for key, _ in inner_life.SECTIONS:
            for item in life.get(key, []):
                assert item["evidence"], item["text"]
                for ev in item["evidence"]:
                    if ev.startswith("identity."):
                        assert ev.split(".", 1)[1] in case["identity"], ev
                    elif ev != "setting":
                        assert ev in facts, f"{ev} is not a case fact"
        personas = {p["id"] for p in prompts.personas()["patients"]}
        assert set(life["carry"]) <= personas


def test_block_is_persona_specific_and_in_character():
    dry, anx = inner_life.block("chest_pain", "downplayer"), inner_life.block("chest_pain", "anxious")
    assert dry != anx and "dry jokes" in dry and "ramble" in anx
    assert "never refer to role-play" in dry
    assert "never add symptoms or facts" in dry.replace("\n", " ")
    assert inner_life.block("no_such_case", "anxious") == ""


def test_inner_life_reaches_the_realtime_prompt(monkeypatch):
    captured = {}

    async def fake_stream(system, messages, **k):
        captured["i"] = system
        yield '{"feeling": "x", "thought": "y", "say": "Hm.", "leaving": "no"}'

    monkeypatch.setattr("vip.llm.chat_json_stream", fake_stream)
    TestClient(app).post("/api/engine/patient_turn", json={"patient": "anxious", "history": [{"role": "doctor", "text": "Hi"}]})
    assert "YOUR INNER LIFE" in captured["i"] and "heart" in captured["i"]
    assert "20 cigarettes" not in captured["i"] and "died of a heart attack" not in captured["i"]  # gate holds
