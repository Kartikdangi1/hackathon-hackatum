from vip import authoring_store, prompts


def test_authored_case_and_patient_reload_without_changing_builtin_cases(educator_client):
    case_id = "test_authoring_snapshot"
    patient_id = "test_authoring_persona"
    draft = educator_client.post("/api/cases/generate", json={
        "condition": "Asthma exacerbation", "scrape_web": False,
    }).json()["case"]
    draft.update(id=case_id, specialty_id="respiratory")
    assert educator_client.post("/api/cases", json={**draft, "id": "asthma"}).status_code == 409
    saved = educator_client.post("/api/cases", json=draft)
    assert saved.status_code == 200
    try:
        patient = educator_client.post("/api/personas", json={
            "id": patient_id, "name": "Educational Test Patient", "case": case_id,
        })
        assert patient.status_code == 200
        prompts.remove_patient_persona(patient_id)
        prompts.remove_case(case_id)
        assert authoring_store.hydrate()
        assert prompts.load_case(case_id)["specialty_id"] == "respiratory"
        assert prompts.persona("patients", patient_id)["case"] == case_id
        assert educator_client.delete(f"/api/cases/{case_id}").status_code == 409
    finally:
        educator_client.delete(f"/api/personas/{patient_id}")
        educator_client.delete(f"/api/cases/{case_id}")


def test_health_and_lab_query_handoff_preserve_access_boundary():
    from fastapi.testclient import TestClient
    from vip.server import app

    with TestClient(app) as student:
        assert student.get("/healthz").json() == {"status": "ok"}
        for path in ("/api/cases", "/api/personas/presets", "/api/bad_news/chest_pain"):
            assert student.get(path).status_code == 403
        response = student.get("/?patient=downplayer&visit=results", follow_redirects=False)
        assert response.headers["location"] == "/teacher/simulation?patient=downplayer&visit=results"
        response = student.get(response.headers["location"], follow_redirects=False)
        assert response.status_code == 303
        assert "next=%2Fteacher%2Fsimulation%3Fpatient%3Ddownplayer%26visit%3Dresults" in response.headers["location"]


def test_student_chart_filters_hidden_case_and_disclosure_fields():
    from copy import deepcopy
    from vip.product import _student_chart

    case = deepcopy(prompts.load_case("chest_pain"))
    hidden = next(fact["value"] for fact in case["facts"] if fact["tier"] == 3)
    case["medical_record"] = {
        "triage_note": "Known stable angina",
        "prior_diagnoses": [hidden, "Prior ankle fracture"],
        "vitals": {"BP": "130/80 mmHg", "Diagnosis": "Stable angina"},
        "internal_notes": "Educators only",
    }
    assert _student_chart(case) == {
        "vitals": {"BP": "130/80 mmHg"}, "prior_diagnoses": ["Prior ankle fracture"],
    }
