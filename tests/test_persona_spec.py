import os

os.environ["VIP_FAKE"] = "1"

import pytest  # noqa: E402

from vip import casting, engine, persona_spec, prompts  # noqa: E402

CHEST = ("downplayer", "anxious")


def _p(pid):
    return prompts.persona("patients", pid)


@pytest.mark.parametrize("pid", ("downplayer", "anxious", "proud_widow"))
def test_spec_content_lives_in_personas_json(pid):
    p = _p(pid)
    for k in ("ice", "lay_theories", "life", "tangents", "speech", "reactions", "closing", "states", "exit", "style_samples"):
        assert p.get(k), f"{pid}: {k}"
    for k in ("routine", "family", "home", "work", "opinions", "memories", "weekend", "improv"):
        assert p["life"].get(k), f"{pid}: life.{k}"
    for k in ("explanation_benign", "explanation_concerning", "reassurance", "summary", "instruction", "statement",
              "insulted", "small_talk", "anything_else", "theory_question", "feelings_question"):
        assert p["reactions"].get(k), f"{pid}: reactions.{k}"
    assert {"confused", "irritated", "angry"} <= set(p["states"])
    assert p["exit"]["line"] and p["exit"]["warning_line"] and p["exit"]["angry_samples"]
    assert p["closing"]["questions_for_doctor"]["always"]


@pytest.mark.parametrize("pid", CHEST)
def test_hexaco_levels_map_onto_the_engine_vector(pid):
    """Kartik's vector stays as tuned; the HEXACO-implied bluff/anxiety/verbosity must lie close to it."""
    p = _p(pid)
    assert set(p["hexaco"]["levels"]) == set("HEXACO") and set(p["hexaco"]["unit"]) == set("HEXACO")
    for k, delta in persona_spec.vector_alignment(pid).items():
        assert abs(delta) <= 0.25, f"{pid}.{k} differs from HEXACO by {delta}"


@pytest.mark.parametrize("pid,case", [("downplayer", "chest_pain"), ("anxious", "chest_pain"), ("proud_widow", "heart_failure")])
def test_session_prompt_has_life_and_inner_world_but_no_hidden_fact(pid, case):
    c = casting.case_for(case, pid)
    text = engine.instructions(c, _p(pid))
    assert "YOUR LIFE" in text and "YOUR INNER WORLD" in text and "HOW YOU REACT" in text
    low = text.lower()
    # the persona's hidden concern is gated: it must not sit in the session prompt (the engine's own
    # private-topic label 'your father' is by design)
    assert "concern" not in _p(pid)["ice"].get("idea", "").lower()
    for literal in ("licence", "heart attack at 58", "20 cigarettes", "care home", "furosemide"):
        assert literal not in low or literal in c["opening_line"].lower(), literal
    for f in c["facts"]:
        if f["tier"] >= 2:
            assert f["value"].lower() not in low


def test_unknown_persona_falls_back_to_defaults():
    assert persona_spec.reaction("nobody", "reassurance")
    assert persona_spec.state_spec("nobody", "angry")["behavior"]
    assert persona_spec.exit_spec("nobody")["line"]
    assert prompts.persona_block({}) == ""
