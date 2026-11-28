"""Regressions from the Haiku-doctor stress test (2026-11-28)."""

from vip import validate
from vip.engine_api import _case


def test_pain_score_numbers_are_allowed_after_a_scale_question():
    case = _case("chest_pain", "downplayer")
    q = "On a scale of 0 to 10, how bad is it?"
    assert not [p for p in validate.validate("About a four, maybe 4.", case, [], {}, q) if p.startswith("number")]
    # without a scale question an unknown number is still caught
    assert [p for p in validate.validate("It's been 9 years.", case, [], {}, "How long?") if p.startswith("number")]


def test_fallback_never_claims_an_earlier_statement():
    for line in validate.AGAIN:
        low = line.lower()
        assert "told you" not in low and "like i said" not in low and "as i said" not in low and "same as" not in low
    assert "told you" not in validate.fallback([], set()).lower()


def test_anxious_persona_has_its_own_opening_line():
    assert _case("chest_pain", "anxious")["opening_line"] != _case("chest_pain", "downplayer")["opening_line"]


def test_false_premise_and_jargon_are_detected():
    from vip import engine
    case = _case("chest_pain", "downplayer")
    g = engine.turn(case, "downplayer", {}, "So it started on Monday, right?")
    assert "putting words in your mouth" in g["note"] and "correct that" in g["note"]
    g = engine.turn(case, "downplayer", {}, "Any exertional dyspnoea?")
    assert g["proximity"] == "jargon"


def test_bundled_question_note_asks_to_touch_each_part():
    from vip import engine
    case = _case("chest_pain", "downplayer")
    g = engine.turn(case, "downplayer", {}, "Do you smoke? Do you drink? Any family history?")
    assert "several things at once" in g["note"]
