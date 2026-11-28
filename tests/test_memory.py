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
            if "fuzzy" in v:  # fuzzy blurs: no digits, number words, drug names or doses
                assert not re.search(r"\d|\b(one|two|three|four|five|six|half|ramipril|ibuprofen|mg)\b", v["fuzzy"], re.I)


def test_instructions_hold_no_case_facts():
    for pid in PERSONAS:
        case, spec, init = memory.load("chest_pain", pid)
        text = prompts.persona_realtime_instructions(spec, init).lower()
        for word in ("ramipril", "cigarette", "cholesterol", "licence", "pulled", "tuesday", "father", "tight", "heart"):
            assert word not in text
        assert "training simulation" in text and "let's keep this respectful" in text   # frame and named bans


def test_downplayer_minimises_then_tells_the_truth():
    m = mem("downplayer")
    assert m.ask("Do you smoke?")["say"][0]["variant"] == "downplayed"
    assert m.ask("Do you smoke?")["say"][0]["variant"] == "truthful"


def test_deepest_facts_need_rapport_and_a_follow_up():
    m = mem("downplayer")
    q = "Any family history of heart problems?"
    assert m.ask(q)["withheld"] == ["family_hx"]                      # first touch: never
    assert m.ask(q)["withheld"] == ["family_hx"]                      # follow-up but rapport 0: still no
    m.ask("Take your time, that sounds difficult.")
    assert m.ask(q)["say"][0]["id"] == "family_hx"                    # rapport and a follow-up
    b = mem("anxious")                                                # threshold 0, but still a follow-up
    assert b.ask(q)["withheld"] == ["family_hx"] and b.ask(q)["say"][0]["id"] == "family_hx"


def test_ice_concern_needs_a_second_touch():
    b = mem("anxious")
    first = b.ask("What do you think is going on?")["say"][0]["text"].lower()
    assert "afraid" not in first and "heart" not in first and "licence" not in first
    assert "afraid" in b.ask("Is there anything else on your mind?")["say"][0]["text"]
    a = mem("downplayer")
    a.ask("What do you think is going on?")
    assert "worried" not in a.ask("Is there anything else on your mind?")["say"][0]["text"]  # rapport 0


def test_rushed_doctor_lowers_rapport_and_jargon_gets_no_facts():
    m = mem("downplayer")
    assert m.ask("Okay. Next question. Medication?")["manner"] == "rushed" and m.rapport == -1
    r = m.ask("Any history of myocardial ischaemia in the family?")
    assert r["jargon"] and not r["say"] and r["topic"] == "family_hx"   # still routed to the right fact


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


def test_insults_escalate_to_walking_out_and_apology_only_partly_helps():
    m = mem("downplayer")
    t = lambda q, tone: m.ask(q, tone=tone)
    assert t("Are you sure you have a wife?", "absurd")["mood"] == "confused"
    assert t("I don't think you have a wife.", "absurd")["mood"] == "irritated"
    assert t("You pathetic idiot.", "insult")["mood"] == "angry"
    assert t("Sorry, that was out of line.", "apology")["mood"] == "irritated"
    r = t("Do you smoke?", "neutral")                                  # still cold: minimal answer only
    assert [x["variant"] for x in r["say"]] == ["downplayed"]
    r = t("You useless idiot.", "insult")
    assert r["left"] and m.left and r["exit_line"] and t("Hello?", "neutral")["left"]


def test_anger_decays_slowly_and_angry_withholds_new_facts():
    m = mem("anxious")
    m.ask("You idiot.", tone="insult")
    r = m.ask("Do you smoke?", tone="neutral")
    assert r["withheld"] == ["smoking"] and not r["say"]               # angry: nothing new
    for _ in range(3):
        m.ask("Hello.", tone="neutral")
    assert m.mood_name == "irritated"                                  # one step per three calm turns


def test_unclear_input_gets_no_symptom():
    for text in ("왜?", "mmmf grrr"):
        tone = memory.heuristic_tone(text)
        if text == "왜?":
            assert tone == "unclear"
    r = mem("downplayer").ask("왜?")
    assert r["unclear"] and not r["say"]
