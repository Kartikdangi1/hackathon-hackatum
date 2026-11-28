"""Shared cases cast onto each persona (vip/casting.py): no identity bleed between personas."""

import pytest

from vip import casting, engine, prompts, validate


def _need(pid: str) -> None:
    if pid not in {p["id"] for p in prompts.personas()["patients"]}:
        pytest.skip(f"persona {pid} not in this checkout")


def _text(case: dict) -> str:
    return " ".join([case["opening_line"], case["setting"]] + [
        str(f.get(k) or "") for f in case["facts"] for k in casting.FACT_FIELDS]).lower()


def test_emma_lives_her_own_life():
    _need("overwhelmed")
    c = casting.case_for("chest_pain", "overwhelmed")
    assert c["identity"]["name"] == "Emma Lindqvist" and c["identity"]["age"] == 45
    t = _text(c)
    for leak in ("my wife", "wheel", "depot", "anna", " he ", " his "):
        assert leak not in f" {t} ", leak
    assert "husband" in c["opening_line"].lower()


def test_own_age_is_a_valid_number():
    _need("sceptical")
    c = casting.case_for("chest_pain", "sceptical")
    assert not validate.validate("I'm 29.", c, [], {})
    assert validate.validate("I'm 58.", c, [], {})


def test_arthur_is_male_on_the_heart_failure_case():
    _need("stoic_senior")
    c = casting.case_for("heart_failure", "stoic_senior")
    t = f" {_text(c)} "
    assert " she " not in t and " her " not in t and "skirt" not in t
    assert c["identity"]["sex"] == "male"


def test_base_case_untouched_and_gate_same():
    _need("overwhelmed")
    base = prompts.load_case("chest_pain")
    c = casting.case_for("chest_pain", "overwhelmed")
    assert base["identity"]["name"] == "Thomas Berger" and "wife" in base["opening_line"]
    q = "Does the pain go anywhere, like your arm?"
    assert engine.tag(q, base) == engine.tag(q, c)


def test_every_cast_case_lints_clean():
    for p in prompts.personas()["patients"]:
        c = casting.case_for(p["case"], p["id"])
        assert not [x for x in engine.lint_case(c) if not x.startswith("warn")], p["id"]


def test_validator_allows_doctor_word_echo():
    c = prompts.load_case("chest_pain")
    assert validate.validate("Yeah, vomited this morning.", c, [], {}, "Any vomiting?") == []
def test_validator_flags_unasked_term():
    c = prompts.load_case("chest_pain")
    assert validate.validate("Yeah, vomited this morning.", c, [], {}, "How is work?")


def test_tier2_threshold_applies_to_followups():
    """Hard persona: a clean follow-up alone does not earn tier 2 at low trust (round 13)."""
    from vip import engine as E
    f = {"id": "x", "tier": 2, "minimised": "now and then"}
    hard = {"trust_start": 0.22, "theta_by_tier": {"2": 0.54}}
    st = E.EngineState.from_dict({"trust": 0.22})
    assert E.gate(f, st, hard, followup=True) == "minimised"
    st.trust = 0.45
    assert E.gate(f, st, hard, followup=True) == "true"


def test_fallback_never_repeats_a_said_minimised_line():
    from vip.engine_api import _core
    line = "I take the little tablets from the doctor, more or less."
    already = {_core("Uh, " + line)}
    out = validate.fallback([{"id": "w", "variant": "minimised", "text": line}], already)
    assert _core(out) not in already


def test_custom_female_on_male_case_gets_no_wife_or_relatives():
    c = casting.cast(prompts.load_case("chest_pain"),
                     {"id": "custom_x", "name": "Lena Roth", "age": 50, "gender": "female", "job": "nurse"})
    assert "husband" in c["opening_line"].lower() and "wife" not in c["opening_line"].lower()
    assert "anna" not in c["identity"]["family"].lower()
    assert "bus driver" not in c["title"].lower()
    assert "her wife" not in c["setting"].lower()


def test_custom_male_on_female_case_object_pronoun():
    c = casting.cast(prompts.load_case("heart_failure"),
                     {"id": "custom_y", "name": "Karl Moser", "age": 70, "gender": "male", "job": "baker"})
    assert "talked him into" in c["setting"] and "hamburg" not in c["identity"]["family"].lower()


def test_spelled_out_age_passes():
    c = casting.cast(prompts.load_case("heart_failure"), {"id": "z", "name": "Grete H", "age": 76, "gender": "female"})
    assert validate.validate("I'm seventy-six.", c, [], {}) == []
