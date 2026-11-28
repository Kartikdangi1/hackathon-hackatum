import json
import re

import pytest

from vip import memory, prompts

PERSONAS = ("downplayer", "anxious")


def mem(pid):
    return memory.PatientMemory(*memory.load("chest_pain", pid))


def test_variants_come_only_from_the_case():
    for pid in PERSONAS:
        case, _, init = memory.load("chest_pain", pid)
        facts = {f["id"]: f for f in case["facts"]}
        for fid, v in init["variants"].items():
            assert v["truthful"] == facts[fid]["value"]
            if "downplayed" in v:
                assert v["downplayed"] == facts[fid]["minimised"]
            if "fuzzy" in v:  # fuzzy may blur, never add numbers
                assert set(re.findall(r"\d+", v["fuzzy"])) <= set(re.findall(r"\d+", v["truthful"]))


def test_instructions_hold_no_case_facts():
    for pid in PERSONAS:
        case, spec, init = memory.load("chest_pain", pid)
        text = prompts.persona_realtime_instructions(spec, init).lower()
        for word in ("ramipril", "cigarette", "cholesterol", "licence", "pulled", "tuesday", "father", "tight"):
            assert word not in text


def test_downplayer_minimises_then_tells_the_truth():
    m = mem("downplayer")
    assert m.ask("Do you smoke?")["say"][0]["variant"] == "downplayed"
    assert m.ask("Do you smoke?")["say"][0]["variant"] == "truthful"


def test_hidden_fear_is_gated_by_rapport():
    m = mem("downplayer")
    assert m.ask("Any family history of heart problems?")["withheld"] == ["family_hx"]
    m.ask("Take your time, that sounds difficult.")
    assert m.ask("Any family history of heart problems?")["say"][0]["id"] == "family_hx"
    assert mem("anxious").ask("Any family history of heart problems?")["say"][0]["id"] == "family_hx"


def test_rushed_doctor_lowers_rapport_and_jargon_gets_no_facts():
    m = mem("downplayer")
    assert m.ask("Okay. Next question. Medication?")["manner"] == "rushed" and m.rapport == -1
    r = m.ask("Any history of myocardial ischaemia in the family?")
    assert r["jargon"] and not r["say"]


def test_unknown_is_vague_not_a_firm_no():
    r = mem("anxious").ask("Do you play the piano?")
    assert r["unknown"] and "never a firm" in r["guidance"].lower()


def test_memory_endpoint():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from vip.server import app
    c = TestClient(app)
    s = c.post("/api/realtime/session", json={"patient": "anxious"}).json()
    out = c.post("/api/patient/memory", json={"session_id": s["session_id"], "question": "Do you smoke?"}).json()
    assert json.loads(out["output"])["say"][0]["id"] == "smoking"
    assert c.post("/api/patient/memory", json={"session_id": "x", "question": "hi"}).status_code == 404


def test_pwp_levels_agree_with_trait_vector_and_behaviour():
    """PWP: for H and C a higher level = lower trait. Low H -> lifestyle downplayed; low C -> details fuzzy."""
    for pid in PERSONAS:
        _, _, init = memory.load("chest_pain", pid)
        for axis in ("H", "C"):
            assert (init["hexaco"][axis] >= 2) == (init["hexaco_unit"][axis] < 0.5), (pid, axis)
    a, b = mem("downplayer"), mem("anxious")
    assert a.ask("Do you smoke?")["say"][0]["variant"] == "downplayed"    # low H
    assert b.ask("Do you smoke?")["say"][0]["variant"] == "truthful"      # high H
    assert a.ask("When did it start?")["say"][0]["variant"] == "truthful"  # high C: exact recall
    assert b.ask("When did it start?")["say"][0]["variant"] == "fuzzy"     # low C
    assert memory.load("chest_pain", "downplayer")[2]["hexaco_unit"]["H"] < memory.load("chest_pain", "anxious")[2]["hexaco_unit"]["H"]


def test_case_is_name_free():
    case_text = json.dumps(memory.load("chest_pain", "anxious")[0]).lower()
    names = {"thomas", "berger", "anna", "walter", "brandt", "gisela"}   # every persona's name and partner
    for pid in PERSONAS:
        ident = memory.load("chest_pain", pid)[1]["identity"]
        assert any(n in (ident["name"] + ident["family"]).lower() for n in names)  # the list stays in sync
    assert not [n for n in names if re.search(rf"\b{n}\b", case_text)]
