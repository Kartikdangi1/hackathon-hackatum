"""Second case: Grete Hoffmann (heart failure, female, 76). Mirrors the chest-pain case tests."""

from fastapi.testclient import TestClient

from vip import avatar, engine, prompts, voices
from vip.server import app

client = TestClient(app)
CASE = prompts.load_case("heart_failure")
P = "proud_widow"


def ids(r):
    return [(a["id"], a["variant"]) for a in r["allowed"]]


def test_case_loads_and_lints_clean():
    assert CASE["identity"]["age"] == 76 and CASE["identity"]["sex"] == "female"
    assert {f["tier"] for f in CASE["facts"]} == {1, 2, 3}
    assert [p for p in engine.lint_case(CASE) if not p.startswith("warn")] == []
    assert set(prompts.load_case("chest_pain")) == set(CASE)           # same schema


def test_persona_is_sage_female_76_german_accent():
    p = prompts.persona("patients", P)
    assert p["voice"] == "sage" and p["gender"] == "female" and p["age"] == 76 and p["case"] == "heart_failure"
    prof = voices.profiles()[P] if hasattr(voices, "profiles") else voices.build_profiles(prompts.personas()["patients"])[P]
    assert prof["voice"] == "sage" and prof["gender"] == "female" and "German" in prof["identity"]


def test_config_and_avatar_carry_age_and_gender():
    cfg = client.get("/api/config").json()
    entry = next(x for x in cfg["patients"] if x["id"] == P)
    assert entry["case"] == "heart_failure" and "heart_failure" in cfg["cases"]
    assert entry["avatar"]["identity"]["age"] == 76 and entry["avatar"]["identity"]["gender"] == "female"
    assert avatar.build_avatar_spec("heart_failure", P)["identity"]["name"] == "Margarete Hoffmann"


def test_tier_gating():
    low = engine.turn(CASE, P, None, "Do you still take your water tablets?")
    assert ids(low) == [("water_tablets", "minimised")]
    from vip import mind
    blk = mind.turn_block(CASE, prompts.persona("patients", P), low, [])
    assert "toilet" not in blk and "church" not in blk
    fall = engine.turn(CASE, P, None, "Have you had any falls at home?")
    assert fall["withheld"] == ["fall"]
    warm = engine.turn(CASE, P, {"trust": 0.9}, "Have you had any falls at home?")
    assert ids(warm) == [("fall", "true")]
    t1 = engine.turn(CASE, P, None, "Do you sleep flat or on pillows?")
    assert ids(t1) == [("orthopnoea", "true")]


def test_followup_earns_the_truth():
    st = {"trust": 0.6, "said": {"water_tablets": "minimised"}}
    assert ids(engine.turn(CASE, P, st, "Are you still taking them, or did you stop?")) == [("water_tablets", "true")]


def test_session_prompt_hides_hidden_truths():
    text = engine.instructions(CASE, prompts.persona("patients", P)).lower()
    assert "[cc_breathless]" not in text and "[water_tablets]" not in text and "[fall]" not in text   # no case facts in the base prompt
    for literal in ("furosemide", "church", "accident", "an hour", "care home", "put her in a home"):
        assert literal not in text, literal


def test_no_leak_in_fake_mode():
    hid = ("furosemide", "church", "lay on the floor", "care home", "put her in a home")
    r = client.post("/api/engine/patient_turn", json={"case": "heart_failure", "patient": P, "history": [
        {"role": "doctor", "text": "(enters)"}, {"role": "patient", "text": "Hello."},
        {"role": "doctor", "text": "What brings you in today?"}]}).json()
    assert "speech" in r and not any(h in r["speech"].lower() for h in hid)
    from vip import mind
    g = engine.turn(CASE, P, None, "Any falls at home?")
    assert not any(h in mind.turn_block(CASE, prompts.persona("patients", P), g, []).lower() for h in hid)
    s = client.post("/api/realtime/session", json={"case": "heart_failure", "patient": P, "engine": True})
    assert s.status_code == 200
