import json
import os
from pathlib import Path

os.environ["VIP_FAKE"] = "1"

import pytest  # noqa: E402

from vip import casting, engine, persona_spec, prompts  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEMO = [("downplayer", "chest_pain"), ("anxious", "chest_pain"), ("proud_widow", "heart_failure")]


def _p(pid):
    return prompts.persona("patients", pid)


@pytest.mark.parametrize("pid,case_id", DEMO)
def test_demo_personas_are_lean_and_leak_no_case_value(pid, case_id):
    """The lean format (characters, not rulebooks) and the leak test: no case medical value in persona text."""
    assert persona_spec.check_lean(_p(pid), casting.case_for(case_id, pid)) == []


def test_old_rulebook_keys_are_gone_from_the_personas():
    for p in prompts.personas()["patients"]:
        if p["id"] in {x for x, _ in DEMO}:
            assert not ({"reactions", "states", "speech", "life", "closing", "ice", "lay_theories", "tangents", "worries",
                         "behavioral_role"} & set(p)), p["id"]


def test_at_most_four_shared_rules_and_they_say_the_important_things():
    rules = persona_spec.shared_rules()
    assert 1 <= len(rules) <= 4
    text = " ".join(rules).lower()
    assert "case-facts" in text and "not an assistant" in text and "make up freely" in text and "word for word" in text


@pytest.mark.parametrize("pid,case_id", DEMO)
def test_session_prompt_is_the_character_plus_four_rules_and_no_hidden_fact(pid, case_id):
    c = casting.case_for(case_id, pid)
    text = engine.instructions(c, _p(pid))
    for head in ("WHO YOU ARE", "STORIES YOU TELL", "WHAT DRIVES YOU", "HOW YOU SOUND", "RULES", "PRIVATE TOPICS"):
        assert head in text, head
    low = text.lower()
    for literal in ("heart attack at 58", "20 cigarettes", "furosemide", "tinned soup", "lay on the floor"):
        assert literal not in low, literal
    for f in c["facts"]:
        if f["tier"] >= 2:
            assert f["value"].lower() not in low
    assert "tier" not in text.split("PRIVATE TOPICS")[0].lower()          # no tier language outside the legacy no-engine prompt


def test_walter_is_his_own_man():
    c = casting.case_for("chest_pain", "anxious")
    assert c["identity"]["name"] == "Walter Brandt" and "Gisela" in c["identity"]["family"]
    assert "Anna" not in json.dumps(c["identity"])
    t = engine.instructions(c, _p("anxious"))
    assert "Walter Brandt" in t and "Gisela" in t and "Anna" not in t


@pytest.mark.parametrize("pid", ("downplayer", "anxious"))
def test_hexaco_levels_map_onto_the_engine_vector(pid):
    """The engine vector keeps its tuned numbers; the HEXACO-implied bluff/anxiety/verbosity must lie close to it."""
    for k, delta in persona_spec.vector_alignment(pid).items():
        assert abs(delta) <= 0.25, f"{pid}.{k} differs from HEXACO by {delta}"


def test_check_lean_catches_a_rulebook_and_a_leak():
    p = dict(_p("downplayer"))
    p["how_they_react"] = "At most two short sentences. Tier 2 facts only after warmth."
    p["stories"] = ["He smokes twenty a day for 30 years"]
    bad = persona_spec.check_lean(p, casting.case_for("chest_pain", "downplayer"))
    assert any("rule-pile" in b for b in bad) and any("case value" in b for b in bad)
    assert persona_spec.check_lean({"id": "x"}) and persona_spec.exit_spec("nobody")["line"]


def test_the_reference_file_stays_the_quality_bar():
    ref = json.loads((ROOT / "vip" / "data" / "personas_lean.json").read_text())
    assert [p["id"] for p in ref["patients"]] == [p["id"] for p in prompts.personas()["patients"][:3]]
    assert ref["shared_rules"] == persona_spec.shared_rules()


def test_roster_personas_are_lean_too():
    """Kartik's roster patients (asthma, migraine, appendicitis, diabetes) follow the same format and pass the leak test."""
    from vip import roster
    roster.register()
    extra = [p for p in prompts.personas()["patients"] if p["id"] not in {x for x, _ in DEMO}]
    assert extra
    for p in extra:
        assert persona_spec.check_lean(p, casting.case_for(p["case"], p["id"])) == [], p["id"]


def test_casting_templates_are_lean_and_match_their_casting_entries(monkeypatch):
    """Emma, Nadia and Arthur exist as casting entries (persona_cases.json); their lean characters live in personas_templates.json."""
    ts = json.loads((ROOT / "vip" / "data" / "personas_templates.json").read_text())["patients"]
    assert {t["id"] for t in ts} == {"overwhelmed", "sceptical", "stoic_senior"}
    monkeypatch.setattr(prompts, "personas", lambda: {**{"patients": []}, "patients": [*json.loads(
        (ROOT / "vip" / "data" / "personas.json").read_text())["patients"], *ts]})
    for t in ts:
        c = casting.case_for(t["case"], t["id"])
        assert persona_spec.check_lean(t, c) == [], t["id"]
        cast = json.loads((ROOT / "vip" / "data" / "persona_cases.json").read_text())[t["id"]]
        assert c["opening_line"] == cast["opening_line"] and c["identity"]["name"] == t["name"] and c["identity"]["age"] == t["age"]
    assert "Sam" in casting.case_for("chest_pain", "sceptical")["identity"]["family"]
