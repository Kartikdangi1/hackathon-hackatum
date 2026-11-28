from vip import prompts


def test_config_lists_personas_and_facts(educator_client):
    cfg = educator_client.get("/api/config").json()
    assert cfg["fake"] is True
    ids = {p["id"] for p in cfg["patients"]}
    assert {"downplayer", "anxious", "proud_widow", "overwhelmed", "stoic_senior", "sceptical"} <= ids
    assert len(cfg["patients"]) >= 6
    assert {d["id"] for d in cfg["doctors"]} == {"thorough", "rushed"}
    assert len(cfg["case"]["facts"]) >= 15


def test_patient_opens_with_the_case_line(educator_client):
    r = educator_client.post("/api/patient_turn", json={"history": []}).json()
    assert r["speech"] == prompts.load_case()["opening_line"]


def test_turns_and_session_work_offline(educator_client):
    h = [{"role": "doctor", "text": "What brings you in?"}]
    assert "speech" in educator_client.post("/api/patient_turn", json={"history": h}).json()
    assert "speech" in educator_client.post("/api/doctor_turn", json={"history": h}).json()
    s = educator_client.post("/api/realtime/session", json={"patient": "anxious"}).json()
    assert s["secret"]["fake"] is True
    assert educator_client.post("/api/tts", json={"text": "hi"}).status_code == 200


def test_unknown_persona_is_404(educator_client):
    assert educator_client.post("/api/patient_turn", json={"patient": "nope", "history": []}).status_code == 404


def test_patient_prompt_carries_every_fact_and_vocab_rule():
    case = prompts.load_case()
    text = prompts.patient_instructions(case, prompts.persona("patients", "downplayer"))
    assert all(f"[{f['id']}]" in text for f in case["facts"])
    assert "angina" in text and "never contradict" in text.lower()


def test_tag_facts_offline_returns_known_ids_only(educator_client):
    r = educator_client.post("/api/tag_facts", json={"text": "Twenty a day, for thirty years."}).json()
    assert r == {"fact_ids": [], "leaks": []}


def test_latency_percentile():
    from vip.bench_latency import percentile
    assert percentile([100, 200, 300, 400], 0.5) == 250
    assert percentile([100, 200, 300, 400], 0.95) == 385


def test_avatar_endpoints_and_studio_page(educator_client):
    cfg = educator_client.get("/api/config").json()
    assert cfg["case"]["identity"]["age"] == 58
    assert all("avatar" in p for p in cfg["patients"])

    # Studio page loads
    st_page = educator_client.get("/avatar-studio")
    assert st_page.status_code == 200 and "patient-avatar" in st_page.text

    # Standalone SDK spec endpoint supports custom age, gender, and adaptive trust vectors
    spec = educator_client.post("/api/avatar/spec", json={
        "patient": "anxious",
        "identity": {"name": "Emma Lindqvist", "age": 42, "gender": "female"},
        "state": {"trust": 0.72, "trust_vector": {"rapport": 0.78, "emotional_safety": 0.70, "clinical_confidence": 0.65}},
        "question": "How are you coping with all of this?",
        "opener": "sigh",
    }).json()
    assert spec["identity"]["age"] == 42 and spec["identity"]["gender"] == "female"
    assert spec["morph"]["primary"].startswith("female_")
    assert spec["state"]["unlocks"]["tier_3"] is True

    # Voice plan variants attach zero-latency avatar FACS states
    vp = educator_client.post("/api/voice/plan", json={"patient": "downplayer", "variants": True}).json()
    assert "avatar" in vp["variants"]["100"]
    assert vp["variants"]["001"]["avatar"]["flags"]["jargon_confused"] is True

