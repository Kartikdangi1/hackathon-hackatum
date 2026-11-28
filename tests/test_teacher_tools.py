"""Teacher and evaluation tools: case certification, patient twins (FHIR in), AI-scribe check, OSCE station,
companion in the room, trust soft cap. All offline (VIP_FAKE=1)."""

import asyncio
import os
import time

os.environ["VIP_FAKE"] = "1"

from fastapi.testclient import TestClient  # noqa: E402

from vip import certify, companion, engine, fhir, osce, scribe, twin  # noqa: E402
from vip.engine_api import _case  # noqa: E402
from vip.server import app  # noqa: E402

client = TestClient(app)


def test_verdict_gates_and_trust_separation():
    rows = [{"doctor": "empathetic", "trust_end": 0.8, "contradictions": 0, "invented": 0, "false_denials": 0,
             "identity_breaks": 0, "premature": 0, "exact_repeats": 0, "validator_problems": 0},
            {"doctor": "rude", "trust_end": 0.2, "contradictions": 0, "invented": 0, "false_denials": 0,
             "identity_breaks": 0, "premature": 1, "exact_repeats": 0, "validator_problems": 1}]
    assert certify.verdict(rows)["status"] == "pass"
    rows[1]["false_denials"] = 1
    v = certify.verdict(rows)
    assert v["status"] == "fail" and "false_denials: 1" in v["fails"]
    rows[1]["false_denials"], rows[1]["trust_end"] = 0, 0.9
    assert "trust does not separate" in certify.verdict(rows)["warnings"][0]


def test_certification_job_runs_and_writes_a_certificate():
    r = client.post("/api/cases/chest_pain/certify", json={"doctors": ["empathetic", "rude"], "turns": 3})
    assert r.status_code == 200
    job = r.json()
    assert job["patient"] and job["doctors"] == ["empathetic", "rude"]
    for _ in range(100):
        job = client.get(f"/api/certify/{job['id']}").json()
        if job["status"] != "running":
            break
        time.sleep(0.1)
    assert job["status"] == "done", job.get("error")
    assert len(job["rows"]) == 2 and job["verdict"]["status"] in ("pass", "warn", "fail")
    assert job["fake"] is True                                         # offline: no certificate is issued
    assert "certified" in client.get("/api/cases/chest_pain/certificate").json()
    assert client.post("/api/cases/no_such_case/certify", json={}).status_code == 404


def test_fhir_round_trip_becomes_a_deidentified_twin():
    case = _case("demo_angina", "demo_og")
    bundle = fhir.bundle(case, [f["id"] for f in case["facts"]], {}, "Stable angina")
    p = twin.parse(bundle)
    assert p["sex"] == "male" and p["age"] == case["identity"]["age"] and "Stable angina" in p["working_dx"]
    out = asyncio.run(twin.from_fhir(bundle))
    t = out["case"]
    assert t["identity"]["name"] != case["identity"]["name"]           # identifiers replaced
    assert t["identity"]["age"] == case["identity"]["age"]
    assert t["true_condition_hidden"] == "Stable angina" and len(t["facts"]) >= 3
    assert t["medical_record"]["prior_diagnoses"]
    assert client.post("/api/cases/from_fhir", json={"resourceType": "Patient"}).status_code == 400


def test_scribe_check_scores_against_ground_truth():
    case = _case("chest_pain", "downplayer")
    history = [{"role": "doctor", "text": "Do you smoke?"}, {"role": "patient", "text": "Now and then, nothing much."},
               {"role": "doctor", "text": "What brings you in?"},
               {"role": "patient", "text": "A tightness in my chest when I climb the stairs."}]
    smoke = next(f["id"] for f in case["facts"] if "smok" in f["id"])
    r = asyncio.run(scribe.check(case, history, {smoke: "minimised"}))
    assert r["n_findings"] == 2 and r["n_disclosed"] == 1 and r["recall"] is not None
    assert r["minimising_caught"] in ("0/1", "1/1")


def test_osce_marks_process_and_content():
    case = _case("chest_pain", "downplayer")
    history = [{"role": "doctor", "text": "Hello, I'm Dr Weber. What brings you in today?"},
               {"role": "patient", "text": "My chest."},
               {"role": "doctor", "text": "That sounds worrying. When did it start, and does it spread anywhere?"},
               {"role": "doctor", "text": "So to summarise, chest tightness on the stairs. Any questions? Come back if it gets worse."}]
    first = case["facts"][0]["id"]
    r = asyncio.run(osce.mark(case, history, [first], [], False, 6.5))
    assert r["process_max"] == 12 and len(r["domains"]) == 6 and r["process_total"] > 0
    assert r["content"]["elicited"] == 1 and r["result"]["status"] in ("pass", "borderline", "fail")
    assert osce.result(10, {"coverage": 0.8, "walked_out": True})["status"] == "fail"
    assert osce.result(10, {"coverage": 0.8, "walked_out": False})["status"] == "pass"


def test_companion_only_corrects_downplays_when_earned():
    case = _case("demo_angina", "demo_og")
    facts = {f["id"]: f for f in case["facts"]}
    smoke = next(f for f in case["facts"] if "smok" in f["id"])
    allowed = [{"id": smoke["id"], "variant": "minimised", "text": smoke["minimised"]}]
    assert companion.who(case)["name"] == "Anna"
    note, ids = companion.note(case, allowed, facts, {smoke["id"]: 1}, "Do you smoke?")
    assert ids == []                                                   # not earned yet
    note, ids = companion.note(case, allowed, facts, {smoke["id"]: 1}, "Anna, what have you noticed?")
    assert ids == [smoke["id"]] and smoke["value"] in note
    fam = next(f for f in case["facts"] if f["tier"] == 3)
    _, ids = companion.note(case, [{"id": fam["id"], "variant": "minimised", "text": ""}], facts, {}, "Anna?")
    assert ids == []                                                   # tier-3 fear is never the companion's


def test_trust_gains_shrink_near_the_top():
    case = _case("chest_pain", "downplayer")
    low = engine.turn(case, "downplayer", {"trust": 0.4}, "That sounds really hard. How are you feeling about it?")
    high = engine.turn(case, "downplayer", {"trust": 0.9}, "That sounds really hard. How are you feeling about it?")
    gain_low = low["state"]["trust"] - 0.4
    gain_high = high["state"]["trust"] - 0.9
    assert gain_low > 0 and gain_high < gain_low


def test_doctor_softener_is_not_a_worry_question():
    case = _case("demo_angina", "demo_og")
    g = engine.turn(case, "demo_og", {}, "I'm afraid the results are not what we were hoping for.")
    assert not g["allowed"] and not g["withheld"]
    g = engine.turn(case, "demo_og", {"trust": 0.7}, "What are you most afraid of?")
    assert any(a["id"] == "family_hx" for a in g["allowed"])
