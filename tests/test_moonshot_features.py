import os

os.environ["VIP_FAKE"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

from vip import engine, prompts  # noqa: E402
from vip.server import app  # noqa: E402

client = TestClient(app)


def test_mood_machine_warn_and_walkout_enforcement():
    case = prompts.load_case("chest_pain")
    st = None
    # Strike 1: rude/judgemental -> tense mood, no walkout yet
    r1 = engine.turn(case, "downplayer", st, "That's stupid, why didn't you come sooner?")
    st = r1["state"]
    assert st["strikes"] == 1
    assert r1["mood"] == "tense"
    assert r1["exit_action"] is None

    # Strike 2: second rude turn -> explicit warning line
    r2 = engine.turn(case, "downplayer", st, "Stop dodging and just answer, you're irresponsible.")
    st = r2["state"]
    assert st["strikes"] == 2
    assert r2["exit_action"] == "warn"
    assert "off" in r2["exit_line"].lower()

    # Strike 3: third rude turn -> patient walks out and reveals zero facts
    r3 = engine.turn(case, "downplayer", st, "You're wasting my time, ridiculous.")
    assert r3["state"]["walked_out"] is True
    assert r3["exit_action"] == "walkout"
    assert r3["allowed"] == []
    assert "another doctor" in r3["exit_line"].lower()


def test_doctor_awkward_silence_after_tier3_lowers_trust():
    case = prompts.load_case("chest_pain")
    # Simulate that the previous turn touched Tier-3 family_hx
    st = {"trust": 0.65, "last": ["family_hx"], "warm": 1}
    r = engine.turn(case, "downplayer", st, "Okay, tell me more about your chest.", reply_gap_ms=9500)
    assert "awkward silence" in r["why"]


def test_post_visit_world_outcomes_and_sealed_hash():
    cfg = client.get("/api/config").json()
    h = cfg["cases"]["chest_pain"]["case_hash"]
    assert isinstance(h, str) and len(h) == 64

    good = client.post("/api/post_visit", json={
        "case": "chest_pain",
        "patient": "downplayer",
        "facts": ["cc_tight", "bp_meds", "smoking", "family_hx", "ice"],
        "history": [
            {"role": "doctor", "text": "Let's set a daily alarm for your ramipril tablets, book a cardiology ECG appointment, and call 999 / ambulance immediately if you get chest pain at rest."},
        ],
        "trust_start": 0.35,
        "trust_end": 0.72,
        "walked_out": False,
    }).json()
    assert good["grade"] == "Safe & Empowered"
    assert good["tone"] == "good"
    assert all(o["status"] == "passed" for o in good["outcomes"])

    walkout = client.post("/api/post_visit", json={
        "case": "chest_pain",
        "patient": "downplayer",
        "facts": [],
        "history": [{"role": "doctor", "text": "You're irresponsible."}],
        "walked_out": True,
    }).json()
    assert walkout["grade"] == "Patient Walked Out"
    assert walkout["tone"] == "danger"


def test_demo_og_3min_persona_and_diagnosis_debrief():
    case = prompts.load_case("demo_angina")
    assert engine.lint_case(case) == []
    assert len(case["facts"]) == 6

    cfg = client.get("/api/config").json()
    assert cfg["patients"][0]["id"] == "demo_og"
    assert cfg["patients"][0]["avatar"]["identity"]["avatar_model"] == "thomas_58"

    res = client.post("/api/post_visit", json={
        "case": "demo_angina",
        "patient": "demo_og",
        "facts": ["cc_tight", "red_flags", "radiation", "bp_meds", "smoking", "family_hx"],
        "history": [
            {"role": "doctor", "text": "Let's restart Ramipril daily, book an ECG and cardiology review, and call 999 if chest pain happens at rest."},
        ],
        "trust_start": 0.45,
        "trust_end": 0.72,
        "student_diagnosis": "Stable angina pectoris",
    }).json()
    assert "angina" in res["true_diagnosis"].lower()
    assert res["student_diagnosis"] == "Stable angina pectoris"
    assert res["grade"] == "Safe & Empowered"


def test_clinical_note_sbar_and_soap_are_spoiler_free():
    sbar = client.post("/api/clinical_note", json={
        "case": "demo_angina",
        "patient": "demo_og",
        "facts": ["cc_tight", "red_flags"],
        "history": [{"role": "doctor", "text": "What brings you in today?"}],
        "format": "sbar",
        "student_diagnosis": "Exertional chest tightness, r/o angina",
        "doctor_name": "Dr. Student",
    }).json()
    assert sbar["format"] == "sbar"
    assert [s["key"] for s in sbar["sections"]] == ["S", "B", "A", "R"]
    assert "148/92 mmHg" in sbar["markdown"]
    assert "tightness in the middle of the chest" in sbar["markdown"].lower()
    # Unasked Tier-2/3 secrets must NOT be leaked into the doctor's clinical note!
    assert "20 cigarettes" not in sbar["markdown"].lower()
    assert "father died" not in sbar["markdown"].lower()

    soap = client.post("/api/clinical_note", json={
        "case": "demo_angina",
        "patient": "demo_og",
        "facts": ["cc_tight", "smoking"],
        "history": [{"role": "doctor", "text": "Call 999 if chest pain happens at rest."}],
        "format": "soap",
    }).json()
    assert soap["format"] == "soap"
    assert [s["key"] for s in soap["sections"]] == ["S", "O", "A", "P"]
    assert "20 cigarettes" in soap["markdown"].lower()
    assert soap["filename"].endswith("_soap_note.md")
