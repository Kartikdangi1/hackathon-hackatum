"""Patient engine: tagging, trust, gate (have/withhold/minimised), write-once ledger, validator, loop."""

import random

from fastapi.testclient import TestClient

from vip import engine, prompts, validate
from vip.server import app

client = TestClient(app)
CASE = prompts.load_case()


def ids(r):
    return [(a["id"], a["variant"]) for a in r["allowed"]]


def test_case_lints_clean():
    assert [p for p in engine.lint_case(CASE) if not p.startswith("warn")] == []


def test_bounded_tagging():
    assert engine.tag("Nice weather today?", CASE) == []                 # "eat" is not in "weather"
    assert engine.tag("Do you smoke?", CASE)[0][0] == "smoking"
    assert [f for f, _ in engine.tag("Any heart problems in your family?", CASE)] == ["family_hx"]


def test_proximity_kinds():
    assert engine.turn(CASE, "downplayer", None, "Any exertional angina?")["proximity"] == "jargon"
    assert engine.turn(CASE, "downplayer", None, "Any rash?")["proximity"] == "gap"
    assert engine.turn(CASE, "downplayer", None, "How was your weekend?")["proximity"] == "off-case"


def test_gate_trust_and_bluff():
    low = engine.turn(CASE, "downplayer", None, "Do you smoke?", rng=random.Random(0))
    assert ids(low) == [("smoking", "minimised")]                       # trust 0.35 < theta 0.48
    fam = engine.turn(CASE, "downplayer", None, "Any heart problems in your family?")
    assert fam["withheld"] == ["family_hx"]                             # tier 3 needs trust 0.70
    warm = engine.turn(CASE, "downplayer", {"trust": 0.9}, "Any heart problems in your family?")
    assert ids(warm) == [("family_hx", "true")]


def test_followup_earns_truth_and_said_is_write_once():
    st = {"trust": 0.6, "said": {"smoking": "minimised"}}
    r = engine.turn(CASE, "downplayer", st, "How much do you smoke?")
    assert ids(r) == [("smoking", "true")]                              # follow-up after a bluff
    st = {"trust": 0.0, "said": {"smoking": "true"}}
    assert ids(engine.turn(CASE, "downplayer", st, "Do you smoke?")) == [("smoking", "true")]


def test_trust_moves():
    up = engine.turn(CASE, "anxious", None, "I understand, that sounds hard. What worries you?")
    down = engine.turn(CASE, "anxious", None, "You should stop smoking, why didn't you?")
    assert up["trust_delta"] > 0 > down["trust_delta"] and "judgement" in down["why"]


def test_session_prompt_hides_tier_2_and_3():
    text = engine.instructions(CASE, prompts.persona("patients", "downplayer"))
    assert "[cc_tight]" in text and "[smoking]" not in text and "[family_hx]" not in text


def test_validator():
    mini = [{"id": "smoking", "variant": "minimised", "text": "Now and then."}]
    assert validate.validate("Now and then, I suppose.", CASE, mini) == []
    probs = validate.validate("Twenty a day. And migraines. Bit of angina.", CASE, mini)
    assert any("20" in p for p in probs) and any("angina" in p for p in probs)


def test_engine_endpoints():
    r = client.post("/api/engine/turn", json={"patient": "downplayer", "question": "Do you smoke?"}).json()
    assert r["note"].startswith("CASE FACTS FOR THIS REPLY ONLY") and r["plan"]["directive"]
    assert r["plan"]["state"]["trust"] == r["state"]["trust"]           # one trust, no double count
    t = client.post("/api/engine/patient_turn", json={"patient": "anxious", "history": [
        {"role": "doctor", "text": "(enters)"}, {"role": "patient", "text": "Hi."},
        {"role": "doctor", "text": "What brings you in?"}]}).json()
    assert "speech" in t and "state" in t and t["proximity"] == "on-case"
    assert client.get("/api/engine/lint").json()["problems"] is not None
