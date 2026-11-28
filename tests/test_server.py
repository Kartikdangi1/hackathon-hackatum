import os

os.environ["VIP_FAKE"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

from vip import prompts  # noqa: E402
from vip.server import app  # noqa: E402

client = TestClient(app)


def test_config_lists_personas_and_facts():
    cfg = client.get("/api/config").json()
    assert cfg["fake"] is True
    assert {p["id"] for p in cfg["patients"]} == {"downplayer", "anxious"}
    assert {d["id"] for d in cfg["doctors"]} == {"thorough", "rushed"}
    assert len(cfg["case"]["facts"]) >= 15


def test_patient_opens_with_the_case_line():
    r = client.post("/api/patient_turn", json={"history": []}).json()
    assert r["speech"] == prompts.load_case()["opening_line"]


def test_turns_and_session_work_offline():
    h = [{"role": "doctor", "text": "What brings you in?"}]
    assert "speech" in client.post("/api/patient_turn", json={"history": h}).json()
    assert "speech" in client.post("/api/doctor_turn", json={"history": h}).json()
    s = client.post("/api/realtime/session", json={"patient": "anxious"}).json()
    assert s["secret"]["fake"] is True
    assert client.post("/api/tts", json={"text": "hi"}).status_code == 200


def test_unknown_persona_is_404():
    assert client.post("/api/patient_turn", json={"patient": "nope", "history": []}).status_code == 404


def test_patient_prompt_carries_every_fact_and_vocab_rule():
    case = prompts.load_case()
    text = prompts.patient_instructions(case, prompts.persona("patients", "downplayer"))
    assert all(f"[{f['id']}]" in text for f in case["facts"])
    assert "angina" in text and "never contradict" in text.lower()


def test_tag_facts_offline_returns_known_ids_only():
    r = client.post("/api/tag_facts", json={"text": "Twenty a day, for thirty years."}).json()
    assert r == {"fact_ids": [], "leaks": []}


def test_latency_percentile():
    from vip.bench_latency import percentile
    assert percentile([100, 200, 300, 400], 0.5) == 250
    assert percentile([100, 200, 300, 400], 0.95) == 385
