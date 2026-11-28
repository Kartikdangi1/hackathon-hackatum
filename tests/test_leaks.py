"""Leak test (agenda Phase 0.1): no hidden (tier 2/3) value reaches the model or a student's browser early."""

import os

os.environ["VIP_FAKE"] = "1"

import pytest
from fastapi.testclient import TestClient

from vip import casting, engine, leakcheck, prompts, roster
from vip.server import app

client = TestClient(app)
roster.register()
PERSONAS = prompts.personas()["patients"]


def _cased(p):
    return casting.case_for(p.get("case", "chest_pain"), p["id"])


@pytest.mark.parametrize("p", PERSONAS, ids=lambda p: p["id"])
def test_session_prompt_holds_no_hidden_value(p):
    case = _cased(p)
    assert leakcheck.leaks(case, engine.instructions(case, p)) == []


@pytest.mark.parametrize("p", PERSONAS, ids=lambda p: p["id"])
def test_topic_and_private_labels_are_neutral(p):
    case = _cased(p)
    for f in case["facts"]:
        if f["tier"] >= 2:
            for field in ("topic", "private"):
                found = leakcheck.tokens_in(f.get(field, ""), leakcheck.terms(case, f, strict=True))
                assert found == [], (f["id"], field, found)


@pytest.mark.parametrize("p", PERSONAS, ids=lambda p: p["id"])
def test_withheld_note_holds_no_hidden_value(p):
    case = _cased(p)
    for f in case["facts"]:
        if f["tier"] < 2:
            continue
        q = "Tell me about " + " ".join(c for c in f["concepts"] if not c.startswith("~"))[:60] + "?"
        r = engine.turn(case, p["id"], None, q)
        note = "\n".join(ln for ln in r["note"].split("\n") if not ln.startswith("- Vocal mood"))  # persona prose
        assert leakcheck.leaks(case, note, set(r["withheld"]), strict=True) == [], (f["id"], note)


def test_student_config_has_no_hidden_value():
    cfg = client.get("/api/config").json()
    for cid in prompts.list_case_ids():
        case = prompts.load_case(cid)
        topics = " ".join(f["topic"] for f in cfg["cases"][cid]["facts"] if f["tier"] >= 2)
        assert leakcheck.leaks(case, topics, strict=True) == [], cid
    for pid, view in cfg["patient_cases"].items():
        assert "true_condition_hidden" not in view and all("value" not in f for f in view["facts"])


def test_full_case_is_teacher_only(monkeypatch):
    assert client.get("/api/cases/demo_angina").status_code == 200          # local machine = teacher
    monkeypatch.setenv("VIP_TEACHER_KEY", "s3cret")
    assert client.get("/api/cases/demo_angina").status_code == 403
    assert client.get("/api/engine/ground_truth?case=demo_angina").status_code == 403
    ok = client.get("/api/cases/demo_angina", headers={"X-Teacher-Key": "s3cret"})
    assert ok.status_code == 200 and ok.json()["case"]["facts"]


def test_lint_flags_a_topic_that_names_its_value():
    case = prompts.load_case("demo_angina")
    bad = {**case, "facts": [dict(f, topic="smoking (20/day for 30 years)") if f["id"] == "smoking" else f
                             for f in case["facts"]]}
    assert any("names its own hidden value" in p for p in engine.lint_case(bad))
