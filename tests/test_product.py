import copy
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from vip import bad_news, product, prompts, roster

API = "/api/anamnesis"
CARDIOLOGY = {"specialty_id": "cardiology"}
THOMAS = {"case_id": "chest_pain", "persona_id": "downplayer", "avatar_id": "thomas_58"}
GRETE = {"case_id": "heart_failure", "persona_id": "proud_widow", "avatar_id": "female_76"}
SOFIA = {"case_id": "asthma", "persona_id": "wheezy_teacher", "avatar_id": "brunette"}
TEACHER = {"code": "a-local-educator-code"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("ANAMNESIS_DB", str(tmp_path / "product.sqlite3"))
    monkeypatch.setenv("ANAMNESIS_EDUCATOR_CODE", TEACHER["code"])
    monkeypatch.setenv("VIP_FAKE", "1")
    roster.register()
    app = FastAPI()
    app.include_router(product.router)
    return app


@pytest.fixture
def student(app):
    return TestClient(app)


@pytest.fixture
def teacher(app):
    with TestClient(app) as client:
        response = client.post(f"{API}/auth", json=TEACHER)
        assert response.is_success
        yield client


def set_pool(client, entries, *, active=True, reveal_diagnosis=False, results_visit=False):
    return client.put(f"{API}/teacher/pools/cardiology", json={
        "active": active, "reveal_diagnosis": reveal_diagnosis, "results_visit": results_visit, "entries": entries,
    })


def test_protect_educator_controls(student, teacher):
    assert student.get(f"{API}/auth").json() == {"educator": False}
    assert student.get(f"{API}/teacher/catalog").status_code == 403
    assert set_pool(student, [THOMAS]).status_code == 403
    assert student.get(f"{API}/teacher/sessions").status_code == 403
    assert student.post(f"{API}/auth", json={"code": "incorrect"}).status_code == 401
    assert student.post(f"{API}/auth", json=TEACHER, headers={"Origin": "https://example.invalid"}).status_code == 403
    assert teacher.get(f"{API}/auth").json() == {"educator": True}
    assert teacher.get(f"{API}/teacher/catalog").headers["Cache-Control"] == "no-store"
    teacher.delete(f"{API}/auth")
    assert teacher.get(f"{API}/teacher/catalog").status_code == 403


def test_catalog_and_pool_validation(teacher):
    catalog = teacher.get(f"{API}/teacher/catalog").json()
    assert {case["id"] for case in catalog["cases"]} == set(prompts.list_case_ids())
    demo = next(case for case in catalog["cases"] if case["id"] == "demo_angina")
    assert demo["results_available"]
    assert demo["profiles"][0]["default_avatar_id"] == "thomas_58"
    chest_pain = next(case for case in catalog["cases"] if case["id"] == "chest_pain")
    assert next(p for p in chest_pain["profiles"] if p["id"] == "anxious")["default_avatar_id"] == "walter_58"
    assert "value" in catalog["cases"][0]["facts"][0]
    assert set_pool(teacher, []).status_code == 422
    assert set_pool(teacher, [THOMAS, THOMAS]).status_code == 422
    assert set_pool(teacher, [SOFIA]).status_code == 422
    assert set_pool(teacher, [{**GRETE, "avatar_id": "thomas_58"}]).status_code == 422
    assert set_pool(teacher, [{**GRETE, "persona_id": "downplayer"}]).status_code == 422
    assert set_pool(teacher, [GRETE]).is_success
    preview = teacher.post(f"{API}/teacher/preview", json=GRETE).json()
    assert preview["avatar"]["identity"]["avatar_model"] == GRETE["avatar_id"]
    assert preview["opening_line"]
    saved = teacher.get(f"{API}/teacher/catalog").json()["pools"]
    assert next(pool for pool in saved if pool["specialty_id"] == "cardiology")["entries"] == [GRETE]


def test_assignment_is_stable_and_uses_only_matching_pool(app, student, teacher, monkeypatch):
    expected = [THOMAS, GRETE]
    assert set_pool(teacher, expected).is_success
    assert student.get(f"{API}/student/specialties").is_success
    seen = []

    def choose(entries):
        seen.extend(entries)
        return entries[-1]

    monkeypatch.setattr(product.secrets, "choice", choose)
    assigned = student.post(f"{API}/student/sessions", json=CARDIOLOGY).json()
    assert seen == expected
    assert assigned["avatar"]["identity"]["avatar_model"] == GRETE["avatar_id"]
    key = assigned["id"]
    assert assigned["status"] == "assigned"
    assert not {"case_id", "condition", "diagnosis", "persona_id", "opening_line"} & assigned.keys()
    assert not {"unlocks", "flags", "trust_vector"} & assigned["avatar"]["state"].keys()
    assert set_pool(teacher, [], active=False).is_success
    assert "cardiology" not in {item["id"] for item in student.get(f"{API}/student/specialties").json()["specialties"]}
    with TestClient(app) as new_browser:
        assert new_browser.post(f"{API}/student/sessions", json=CARDIOLOGY).status_code == 409
        assert new_browser.get(f"{API}/student/sessions/{key}").status_code == 404
        assert new_browser.post(f"{API}/student/sessions/{key}/start").status_code == 404
    assert student.post(f"{API}/student/sessions", json=CARDIOLOGY).json()["id"] == key
    assert student.get(f"{API}/student/sessions/{key}").json() == assigned
    assert student.post(f"{API}/student/sessions", json={"specialty_id": "neurology"}).status_code == 409


def test_consultation_replay_notes_feedback_and_completion(student, teacher):
    assert set_pool(teacher, [THOMAS], reveal_diagnosis=True).is_success
    key = student.post(f"{API}/student/sessions", json=CARDIOLOGY).json()["id"]
    route = f"{API}/student/sessions/{key}"
    question = {"text": "What brings you here?", "turn_id": "question-1"}
    assert student.post(f"{route}/turn", json=question).status_code == 409
    started = student.post(f"{route}/start").json()
    assert started["status"] == "active"
    assert len(started["transcript"]) == 1
    assert student.post(f"{route}/start").json()["transcript"] == started["transcript"]
    assert student.post(f"{route}/turn", json={**question, "case": "heart_failure"}).status_code == 422
    asked = student.post(f"{route}/turn", json=question).json()
    assert [message["role"] for message in asked["transcript"]] == ["patient", "doctor", "patient"]
    assert asked["transcript"][1]["text"] == question["text"]
    assert "tightness" in asked["transcript"][2]["text"]
    assert "diagnosis" not in asked
    assert "observations" not in asked
    assert student.post(f"{route}/turn", json=question).json()["transcript"] == asked["transcript"]
    assert student.post(f"{route}/turn", json={**question, "text": "Other question?"}).status_code == 409
    patient_message = asked["transcript"][2]["id"]
    doctor_message = asked["transcript"][1]["id"]
    assert student.get(f"{route}/audio/{patient_message}").status_code == 204
    assert student.get(f"{route}/audio/{doctor_message}").status_code == 404
    assert student.patch(f"{route}/notes", json={"notes": "Exertional symptoms"}).is_success
    assert teacher.patch(f"{API}/teacher/sessions/{key}/feedback", json={"feedback": "Follow up."}).status_code == 409
    completed = student.post(f"{route}/finish", json={"impression": "Needs follow-up"}).json()
    assert completed["status"] == "completed"
    assert completed["diagnosis"].startswith("Stable angina")
    assert completed["notes"] == "Exertional symptoms"
    assert completed["impression"] == "Needs follow-up"
    assert student.post(f"{route}/finish", json={"notes": "Ignore notes"}).json()["notes"] == completed["notes"]
    assert student.post(f"{route}/turn", json={"text": "New question?"}).status_code == 409
    record = teacher.get(f"{API}/teacher/sessions/{key}").json()
    assert record["case_id"] == THOMAS["case_id"]
    assert record["observations"][0]["disclosed_fact_ids"] == ["cc_tight"]
    assert teacher.patch(f"{API}/teacher/sessions/{key}/feedback", json={"feedback": "Follow up."}).is_success
    assert student.get(route).json()["feedback"] == "Follow up."
    assert student.post(f"{API}/student/sessions", json=CARDIOLOGY).json()["id"] != key


def test_opt_out_and_zero_turn_completion_keep_diagnosis_hidden(student, teacher):
    assert set_pool(teacher, [THOMAS], reveal_diagnosis=True).is_success
    first = student.post(f"{API}/student/sessions", json=CARDIOLOGY).json()
    route = f"{API}/student/sessions/{first['id']}"
    assert student.post(f"{route}/start").is_success
    assert "diagnosis" not in student.post(f"{route}/finish").json()

    assert set_pool(teacher, [THOMAS]).is_success
    second = student.post(f"{API}/student/sessions", json=CARDIOLOGY).json()
    route = f"{API}/student/sessions/{second['id']}"
    assert student.post(f"{route}/start").is_success
    assert student.post(f"{route}/turn", json={"text": "What brings you here?"}).is_success
    assert "diagnosis" not in student.post(f"{route}/finish").json()


def test_provider_boundary_keeps_turn_state_private_and_caches_audio(student, teacher, monkeypatch):
    assert set_pool(teacher, [THOMAS]).is_success
    assigned = student.post(f"{API}/student/sessions", json=CARDIOLOGY).json()
    route = f"{API}/student/sessions/{assigned['id']}"
    assert student.post(f"{route}/start").is_success
    received = []

    async def provider(payload, case, persona):
        assert payload.case == THOMAS["case_id"]
        assert persona["id"] == payload.patient == THOMAS["persona_id"]
        assert case["id"] == THOMAS["case_id"]
        assert payload.history[-1]["text"] == "What brings you here?"
        assert student.patch(f"{route}/notes", json={"notes": "Keep this concurrent edit."}).is_success
        return {"speech": "I have stable angina."}

    async def tts(text, voice, instructions):
        received.append(text)
        return b"mocked mp3"

    monkeypatch.setattr(product.llm, "text_fake", lambda: False)
    monkeypatch.setattr(product.llm, "fake", lambda: False)
    monkeypatch.setattr(product.engine_api, "patient_text_turn", provider)
    monkeypatch.setattr(product.llm, "tts", tts)
    reply = student.post(f"{route}/turn", json={"text": "What brings you here?"}).json()
    assert reply["notes"] == "Keep this concurrent edit."
    assert not {"state", "allowed", "withheld", "problems", "engine_state"} & reply.keys()
    patient = reply["transcript"][-1]
    assert "stable angina" not in patient["text"].lower()
    assert "tightness" in patient["text"]
    clip = f"{route}/audio/{patient['id']}"
    first = student.get(clip)
    second = student.get(clip)
    assert first.headers["Content-Type"] == "audio/mpeg"
    assert first.content == second.content == b"mocked mp3"
    assert received == [patient["text"]]


def test_results_visit_is_owned_and_released_after_history(app, student, teacher):
    assert set_pool(teacher, [THOMAS], results_visit=True).status_code == 422
    assert set_pool(teacher, [THOMAS], reveal_diagnosis=True, results_visit=True).is_success
    assigned = student.post(f"{API}/student/sessions", json=CARDIOLOGY).json()
    history = f"{API}/student/sessions/{assigned['id']}"
    assert "results_brief" not in assigned
    assert student.post(f"{history}/follow-up").status_code == 409
    assert student.post(f"{history}/start").is_success
    asked = student.post(f"{history}/turn", json={"text": "What brings you here?"}).json()
    assert "diagnosis" not in asked and not asked["can_follow_up"]
    assert student.get(f"{history}/debrief").status_code == 409
    assert set_pool(teacher, [], active=False).is_success
    goodbye = student.post(f"{history}/turn", json={"text": "Thanks, take care.", "turn_id": "closing",
                                                    "notes": {"notes": "Chest tightness when climbing"}}).json()
    assert goodbye["status"] == "completed" and goodbye["completion_reason"] == "goodbye"
    assert goodbye["notes"] == "Chest tightness when climbing" and goodbye["can_follow_up"]
    assert "goodbye" in goodbye["transcript"][-1]["text"].lower()
    assert "post_visit" in student.get(f"{history}/debrief").json()
    follow_up = student.post(f"{history}/follow-up").json()
    assert follow_up["visit"] == "results" and follow_up["patient"] == assigned["patient"]
    assert follow_up["results_brief"]["result"] == bad_news.RESULTS["chest_pain"]["result"]
    assert "fear" not in follow_up["results_brief"]
    assert student.post(f"{history}/follow-up").json()["id"] == follow_up["id"]
    results = f"{API}/student/sessions/{follow_up['id']}"
    with TestClient(app) as other:
        assert other.post(f"{history}/follow-up").status_code == 404
        assert other.get(results).status_code == 404
    entry = student.post(f"{results}/start").json()
    assert entry["transcript"][0]["text"] == bad_news.OPENING["downplayer"]
    assert student.get(f"{results}/debrief").status_code == 409
    assert student.post(f"{results}/turn", json={"text": "What do you understand about the tests?"}).is_success
    assert student.post(f"{results}/finish").is_success
    assert len(student.get(f"{results}/debrief").json()["spikes"]["steps"]) == 6
    assert student.post(f"{results}/follow-up").status_code == 409


def test_walkout_and_documentation_keep_unreleased_case_details_private(student, teacher):
    assert set_pool(teacher, [THOMAS]).is_success
    session = student.post(f"{API}/student/sessions", json=CARDIOLOGY).json()
    route = f"{API}/student/sessions/{session['id']}"
    assert student.post(f"{route}/start").is_success
    assert student.get(f"{route}/clinical-note").status_code == 409
    assert student.post(f"{route}/turn", json={"text": "What brings you here?"}).is_success
    for index in range(3):
        reply = student.post(f"{route}/turn", json={"text": "It's your fault.", "turn_id": f"strike-{index}"}).json()
    assert reply["status"] == "completed" and reply["completion_reason"] == "walkout"
    assert "diagnosis" not in reply and not reply["can_debrief"]
    assert student.get(f"{route}/debrief").status_code == 403
    assert teacher.get(f"{API}/teacher/sessions/{session['id']}/debrief").json()["post_visit"]["true_diagnosis"]
    for format in ("sbar", "soap"):
        note = student.get(f"{route}/clinical-note?format={format}").json()
        assert note["format"] == format and note["elicited_count"] == 1
        assert "walked out" in note["markdown"].lower()
        assert "angina" not in note["markdown"].lower()
    bundle = student.get(f"{route}/fhir").json()
    assert bundle["resourceType"] == "Bundle" and "angina" not in json.dumps(bundle).lower()
    assert "cc_tight" in json.dumps(bundle) and "bp_meds" not in json.dumps(bundle)


def test_catalogued_custom_case_survives_removal_after_assignment(student, teacher, monkeypatch):
    case = copy.deepcopy(prompts.load_case("chest_pain"))
    case.update(id="custom_cardiology", title="Custom chest symptoms", custom=True,
                true_condition_hidden="Secret diagnosis. Never state a diagnosis.")
    case["facts"][0]["value"] = "A tightness that comes on around noon."
    persona = copy.deepcopy(prompts.persona("patients", "downplayer"))
    persona.update(id="custom_patient", case=case["id"], name="Example Patient")
    prompts.register_case(case)
    prompts.register_patient_persona(persona)
    try:
        entries = [{"case_id": case["id"], "persona_id": persona["id"], "avatar_id": "thomas_58"}]
        catalog = teacher.get(f"{API}/teacher/catalog").json()
        custom = next(c for c in catalog["cases"] if c["id"] == case["id"])
        assert [p["id"] for p in custom["profiles"]] == [persona["id"]]
        assert "general_medicine" not in {item["id"] for item in student.get(f"{API}/student/specialties").json()["specialties"]}
        response = teacher.put(f"{API}/teacher/pools/general_medicine", json={"active": True, "entries": entries})
        assert response.is_success
        session = student.post(f"{API}/student/sessions", json={"specialty_id": "general_medicine"}).json()
    finally:
        prompts.remove_case(case["id"])
        prompts.remove_patient_persona(persona["id"])
    route = f"{API}/student/sessions/{session['id']}"
    assert session["patient"]["name"] == "Example Patient"
    assert student.post(f"{route}/start").is_success
    reply = student.post(f"{route}/turn", json={"text": "What brings you here?"}).json()
    assert "around noon" in reply["transcript"][-1]["text"]
    assert student.post(f"{route}/finish").is_success
    assert "around noon" in student.get(f"{route}/clinical-note").json()["markdown"]


def test_integrated_vip_laboratory_requires_educator(monkeypatch):
    from vip.server import app as integrated_app

    monkeypatch.setenv("ANAMNESIS_EDUCATOR_CODE", TEACHER["code"])
    monkeypatch.setenv("VIP_FAKE", "1")
    with TestClient(integrated_app) as browser:
        assert browser.get("/api/config").status_code == 403
        assert browser.get("/api/engine/lint").status_code == 403
        assert browser.post("/api/realtime/session", json={}).status_code == 403
        response = browser.get("/teacher/simulation", follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["Location"].startswith("/teacher?")
        assert browser.post(f"{API}/auth", json=TEACHER).is_success
        assert browser.get("/api/config").json()["patient_cases"]
        assert browser.get("/teacher/simulation").is_success
