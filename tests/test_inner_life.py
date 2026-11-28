"""Inner life: the lived moment (where he has just come from, what his body feels) is grounded in the case and reaches the live prompt.
Feelings, fears and shame live in the persona's motives now (vip/persona_spec.py)."""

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
        for key in ("now", "body"):
            for item in life.get(key, []):
                assert item["evidence"], item["text"]
                for ev in item["evidence"]:
                    if ev.startswith("identity."):
                        assert ev.split(".", 1)[1] in case["identity"], ev
                    elif ev != "setting":
                        assert ev in facts, f"{ev} is not a case fact"


def test_block_is_the_day_so_far_and_has_no_rules_or_hidden_hints():
    b = inner_life.block("chest_pain", "downplayer")
    assert b.startswith("\n\nRIGHT NOW") and "work jacket" in b and "never" not in b.lower()
    assert inner_life.block("chest_pain", "anxious") == b          # persona-agnostic: the character is in the persona
    assert "afraid" not in b.lower() and "ashamed" not in b.lower() and "Anna" not in b
    assert inner_life.block("no_such_case", "anxious") == ""


def test_inner_life_reaches_the_realtime_prompt(monkeypatch):
    captured = {}

    async def fake_secret(instructions, voice, vad, noise):
        captured["i"] = instructions
        return {"value": "x", "fake": True}

    monkeypatch.setattr("vip.llm.realtime_secret", fake_secret)
    TestClient(app).post("/api/realtime/session", json={"patient": "anxious", "engine": True})
    assert "RIGHT NOW" in captured["i"] and "work jacket" in captured["i"]
    assert "20 cigarettes" not in captured["i"] and "died of a heart attack" not in captured["i"]  # gate holds
