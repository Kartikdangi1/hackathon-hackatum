import os

os.environ["VIP_FAKE"] = "1"





def test_teacher_routes_and_presets(educator_client):
    assert educator_client.get("/teacher").status_code == 200
    assert educator_client.get("/avatar-studio").status_code == 200
    presets = educator_client.get("/api/personas/presets").json()
    diffs = {d["id"] for d in presets["difficulties"]}
    assert diffs == {"easy", "standard", "challenging", "hard"}
    assert len(presets["archetypes"]) >= 4


def test_random_patient_calibrates_by_difficulty(educator_client):
    easy = educator_client.post("/api/personas/random", json={"difficulty": "easy", "seed": 42}).json()
    hard = educator_client.post("/api/personas/random", json={"difficulty": "hard", "seed": 42}).json()
    assert easy["difficulty"] == "easy"
    assert hard["difficulty"] == "hard"
    assert easy["vector"]["trust_start"] > hard["vector"]["trust_start"]
    assert easy["vector"]["bluff"] < hard["vector"]["bluff"]
    assert "avatar" in easy and "identity" in easy["avatar"]
    for field in ("who_they_are", "a_normal_day", "health_literacy", "exit", "delivery_bands", "hexaco", "cefr", "what_drives_them", "sample_lines", "how_they_react"):
        assert easy.get(field), f"missing PWP field {field} on random patient"
    assert set(easy["hexaco"]["levels"].keys()) == {"H", "E", "X", "A", "C", "O"}


def test_create_call_and_delete_custom_teacher_persona(educator_client):
    created = educator_client.post("/api/personas", json={
        "name": "Elena Rostova",
        "age": 44,
        "gender": "female",
        "job": "architect",
        "case": "chest_pain",
        "difficulty": "standard",
        "archetype": "anxious",
        "skin_tone": "fair",
        "vector": {"trust_start": 0.52, "bluff": 0.35, "anxiety": 0.72, "openness": 0.65},
    })
    assert created.status_code == 200
    body = created.json()
    pid = body["persona"]["id"]
    assert body["persona"]["custom"] is True
    assert body["avatar"]["identity"]["name"] == "Elena Rostova"
    assert body["avatar"]["identity"]["age"] == 44
    assert body["voice"]

    try:
        cfg = educator_client.get("/api/config").json()
        match = [p for p in cfg["patients"] if p["id"] == pid]
        assert len(match) == 1
        assert match[0]["custom"] is True

        # Student can immediately call / chat with this teacher-created patient
        turn = educator_client.post("/api/engine/patient_turn", json={
            "case": "chest_pain",
            "patient": pid,
            "history": [{"role": "doctor", "text": "What brings you in today?"}],
        })
        assert turn.status_code == 200
        assert "speech" in turn.json()

        sess = educator_client.post("/api/realtime/session", json={"case": "chest_pain", "patient": pid, "engine": True})
        assert sess.status_code == 200
    finally:
        deleted = educator_client.delete(f"/api/personas/{pid}")
        assert deleted.status_code == 200
        cfg_after = educator_client.get("/api/config").json()
        assert all(p["id"] != pid for p in cfg_after["patients"])


def test_builtin_cases_expose_spoiler_free_medical_records(educator_client):
    cfg = educator_client.get("/api/config").json()
    for cid in ("chest_pain", "heart_failure"):
        mr = cfg["cases"][cid]["medical_record"]
        assert mr["triage_note"]
        assert "BP" in mr["vitals"] and "HR" in mr["vitals"]
        assert mr["medications_on_file"]
        assert mr["allergies"]
        blob = str(mr).lower()
        assert "angina" not in blob
        assert "20 cigarettes" not in blob
        assert "father died" not in blob


def test_auto_generate_save_call_and_delete_case_ledger(educator_client):
    for topic in ("Asthma exacerbation", "Migraine with visual aura", "Acute appendicitis", "New-onset Type 2 Diabetes", "Chronic insomnia"):
        gen = educator_client.post("/api/cases/generate", json={"condition": topic, "age": 36, "gender": "female", "scrape_web": False})
        assert gen.status_code == 200
        body = gen.json()
        assert body["lint"] == [], f"unexpected lint problems for {topic}: {body['lint']}"
        assert len(body["case"]["facts"]) >= 5
        assert body["case"]["medical_record"]["vitals"]

    # Save a custom teacher-designed ledger and run an engine turn on it
    draft = educator_client.post("/api/cases/generate", json={"condition": "Asthma exacerbation", "scrape_web": False}).json()["case"]
    draft["id"] = "test_asthma_custom"
    saved = educator_client.post("/api/cases", json=draft)
    assert saved.status_code == 200
    assert saved.json()["lint"] == []

    try:
        cases = educator_client.get("/api/cases").json()["cases"]
        assert any(c["id"] == "test_asthma_custom" for c in cases)

        turn = educator_client.post("/api/engine/patient_turn", json={
            "case": "test_asthma_custom",
            "patient": "overwhelmed",
            "history": [{"role": "doctor", "text": "What brings you in today?"}],
        })
        assert turn.status_code == 200
        assert "speech" in turn.json()
    finally:
        assert educator_client.delete("/api/cases/test_asthma_custom").status_code == 200

