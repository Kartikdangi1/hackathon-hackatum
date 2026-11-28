"""Results visit (breaking bad news, SPIKES) and FHIR R4 history export."""

from fastapi.testclient import TestClient

from vip import bad_news, fhir
from vip.engine_api import _case
from vip.server import app

client = TestClient(app)


def test_results_visit_opens_with_its_own_line_and_hides_the_news():
    case = bad_news.cast(_case("chest_pain", "downplayer"), "downplayer")
    assert case["opening_line"] == bad_news.OPENING["downplayer"]
    block = bad_news.block(case, "downplayer")
    assert "RESULTS VISIT" in block and "never say it yourself first" in block
    r = client.post("/api/engine/patient_turn", json={"patient": "downplayer", "visit": "results", "history": []})
    assert r.json()["speech"] == bad_news.OPENING["downplayer"]


def test_news_leak_is_caught_until_the_doctor_says_it():
    case = _case("chest_pain", "downplayer")
    hist = [{"role": "doctor", "text": "What do you think the tests showed?"}]
    assert bad_news.leaked_news(case, "Two of my arteries are narrowed, right?", hist) == "narrow"
    hist.append({"role": "doctor", "text": "Two arteries are badly narrowed."})
    assert bad_news.leaked_news(case, "Narrowed. Right.", hist) == ""


def test_spikes_verify_rejects_late_setup_steps_and_fake_quotes():
    student = ["Your echo shows HFrEF.", "Sorry. What do you understand about your heart?", "How are you feeling?"]
    out = {"news_turn": 1, "steps": [
        {"key": "P", "score": 2, "turn": 2, "evidence": "What do you understand about your heart?"},
        {"key": "E", "score": 2, "turn": 3, "evidence": "How are you feeling?"},
        {"key": "S", "score": 2, "turn": 1, "evidence": "Please have a seat in this private room."},
    ]}
    steps = {s["key"]: s["score"] for s in bad_news.verify(out, student)["steps"]}
    assert steps == {"P": 0, "E": 2, "S": 0}


def test_spikes_offline_score_endpoint():
    r = client.post("/api/bad_news/score", json={"patient": "downplayer", "history": [
        {"role": "doctor", "text": "Please take a seat. What do you understand about the tests?"},
        {"role": "doctor", "text": "I'm afraid the results are not what we hoped."}]})
    j = r.json()
    assert j["max"] == 12 and len(j["steps"]) == 6


def test_fhir_bundle_has_document_structure_and_marks_unasked_topics():
    case = _case("chest_pain", "downplayer")
    first = case["facts"][0]["id"]
    b = fhir.bundle(case, [first], {}, "Stable angina")
    assert b["resourceType"] == "Bundle" and b["type"] == "document"
    comp = b["entry"][0]["resource"]
    assert comp["resourceType"] == "Composition" and comp["type"]["coding"][0]["code"] == "34117-2"
    types = {e["resource"]["resourceType"] for e in b["entry"]}
    assert {"Patient", "Encounter", "Practitioner", "Condition"} <= types
    refs = {e["fullUrl"] for e in b["entry"]}
    for sec in comp["section"]:
        for ent in sec.get("entry", []):
            assert ent["reference"] in refs
    assert any(s.get("emptyReason", {}).get("coding", [{}])[0].get("code") == "notasked" for s in comp["section"])
    r = client.post("/api/fhir/history", json={"patient": "downplayer", "facts": [first]})
    assert r.json()["type"] == "document"
