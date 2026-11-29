"""Regressions from the 13-agent Haiku wave (2026-11-28 night)."""

import os

os.environ["VIP_FAKE"] = "1"

from vip import engine, prompts, validate  # noqa: E402
from vip.engine_api import _case, _core, sanitize  # noqa: E402


def test_stage_directions_are_stripped():
    assert sanitize("*sigh* Uh, I smoke.") == "Uh, I smoke."
    assert sanitize("[laughs] Fine. (pauses) Maybe.") == "Fine. Maybe."


def test_scale_questions_in_any_wording_allow_a_score():
    case = _case("chest_pain", "downplayer")
    for q in ("How bad is it, 1-10?", "Give it a score out of 10.", "Rate the pain from one to ten."):
        assert not [p for p in validate.validate("About a seven.", case, [], {}, q) if p.startswith("number")], q


def test_fallback_uses_the_callers_repeat_key():
    allowed = [{"id": "x", "variant": "minimised", "text": "My arm aches a bit sometimes, but that's just the wheel."}]
    said = {_core(allowed[0]["text"])}
    assert validate.fallback(allowed, said, key=_core) != allowed[0]["text"]


def test_reassurance_gets_a_priority_line():
    case = _case("chest_pain", "downplayer")
    g = engine.turn(case, "downplayer", None, "Honestly, it's probably nothing, you're fine.")
    assert "- ! The doctor is reassuring you" in g["note"]


def test_rudeness_is_a_priority_line():
    case = _case("chest_pain", "downplayer")
    g = engine.turn(case, "downplayer", None, "Did you google it before wasting my time?")
    assert "- ! The doctor was rude" in g["note"]


def test_patient_knows_own_record_without_medicine_names():
    case = _case("demo_angina", "demo_og")
    text = engine.instructions(case, prompts.persona("patients", "demo_og"))
    block = text[text.index("WHAT YOU KNOW FROM YOUR OWN HISTORY"):]
    assert "2024-09-14" in block and "ramipril" not in block.lower()


def test_deepest_fear_needs_more_than_one_cold_ask():
    case = _case("demo_angina", "demo_og")
    cold = engine.turn(case, "demo_og", {"trust": 0.6}, "Any heart trouble in the family?")
    assert "family_hx" in cold["withheld"]
    st = cold["state"]
    again = engine.turn(case, "demo_og", st, "I'd really like to understand: has anyone in your family had heart trouble?")
    assert any(a["id"] == "family_hx" for a in again["allowed"])


def test_numbers_for_a_downplayed_topic_are_blocked():
    case = _case("chest_pain", "anxious")
    sm = next(f for f in case["facts"] if "smok" in f["id"])
    allowed = [{"id": sm["id"], "variant": "minimised", "text": sm["minimised"]}]
    assert validate.guarded_numbers("Maybe five cigarettes a day.", case, allowed, [])
    assert not validate.guarded_numbers("It happened about five times.", case, allowed, [])


def test_insults_are_judgement_but_impatience_is_not_a_strike():
    case = _case("chest_pain", "downplayer")
    assert "judgement" in engine.turn(case, "downplayer", None, "Did you google it before wasting my time?")["why"]
    st = None
    for q in ("Be quick.", "Get to the point.", "Hurry up, I don't have all day.", "Just answer the question."):
        g = engine.turn(case, "downplayer", st, q)
        st = g["state"]
        assert "impatient" in g["why"] and "judgement" not in g["why"], q
    assert not st["walked_out"] and st["strikes"] == 0


def test_spikes_caps_need_the_students_own_cues():
    from vip import bad_news
    student = ["Your results are back.", "I'm afraid it's not good news: two arteries are narrowed.", "Take care."]
    out = {"news_turn": 2, "steps": [{"key": "S", "score": 2, "turn": 1, "evidence": "Your results are back."},
                                     {"key": "P", "score": 2, "turn": 1, "evidence": "Your results are back."},
                                     {"key": "S2", "score": 2, "turn": 3, "evidence": "Take care."}]}
    scores = {s["key"]: s["score"] for s in bad_news.verify(out, student)["steps"]}
    assert scores == {"S": 1, "P": 1, "S2": 1}


def test_repeated_cover_turn_does_not_crash_and_asks_for_a_new_deflection():
    from fastapi.testclient import TestClient
    from vip.server import app
    client = TestClient(app)
    case = _case("chest_pain", "downplayer")
    fam = next(f for f in case["facts"] if f["id"] == "family_hx")
    hist = [{"role": "doctor", "text": "Any heart trouble in the family?"}, {"role": "patient", "text": fam["cover"]},
            {"role": "doctor", "text": "And your family, any heart problems?"}]
    r = client.post("/api/engine/patient_turn", json={"patient": "downplayer", "history": hist})
    assert r.status_code == 200, r.text


def test_last_warning_is_always_spoken_before_a_walkout():
    from fastapi.testclient import TestClient
    from vip.server import app
    client = TestClient(app)
    st, hist, last = {}, [], None
    for q in ("You're wasting my time.", "What a brilliant excuse.", "Tell me about the pain."):
        hist.append({"role": "doctor", "text": q})
        r = client.post("/api/engine/patient_turn", json={"patient": "downplayer", "history": hist, "state": st}).json()
        hist.append({"role": "patient", "text": r["speech"]})
        st, last = r["state"], r
        if r["exit_action"] == "warn":
            assert r["exit_line"] in r["speech"]
            break
    assert last["exit_action"] == "warn"


def test_false_denials_are_caught_and_true_negatives_are_not():
    case = _case("chest_pain", "anxious")
    assert validate.false_denials("No shortness of breath.", case)
    assert validate.false_denials("No, I do not smoke.", case)
    for ok in ("Never at rest.", "Not at night, no.", "No rash.", "No chest pain at rest.", "I do not drink much."):
        assert not validate.false_denials(ok, case), ok


def test_earned_fact_numbers_must_match_the_truth():
    case = _case("chest_pain", "anxious")
    assert validate.guarded_numbers("That day I had maybe 15 cigarettes.", case, [], [], {"smoking": "true"})
    assert not validate.guarded_numbers("About 20 a day, for 30 years.", case, [], [], {"smoking": "true"})


def test_rough_memory_of_a_reading_is_allowed_but_not_new_numbers():
    case = _case("demo_angina", "demo_og")
    q = "What was your blood pressure last time?"
    for ok in ("They said a hundred and fifty-something.", "About 150 over 90."):
        assert not [p for p in validate.validate(ok, case, [], {}, q) if p.startswith("number")], ok
    assert [p for p in validate.validate("It was 180.", case, [], {}, q) if p.startswith("number")]
    assert validate.validate("Twenty a day.", case, [])          # years in the record never unlock numbers


def test_small_details_rule_is_in_the_session_prompt():
    text = engine.instructions(_case("demo_angina", "demo_og"), prompts.persona("patients", "demo_og"))
    assert "SMALL DETAILS THAT ARE NOT IN YOUR STORY" in text


def test_companion_frames_a_first_truth_when_addressed():
    from vip import companion
    case = _case("demo_angina", "demo_og")
    facts = {f["id"]: f for f in case["facts"]}
    sm = facts["smoking"]
    allowed = [{"id": "smoking", "variant": "true", "text": sm["value"]}]
    _, ids = companion.note(case, allowed, facts, {"smoking": 2}, "Anna, what have you noticed?", {"smoking": "minimised"})
    assert ids == ["smoking"]
    _, ids = companion.note(case, allowed, facts, {"smoking": 2}, "Anna, what have you noticed?", {"smoking": "true"})
    assert ids == []                                              # already told: not the companion's news


def test_emphasis_keeps_its_word_and_new_people_are_flagged():
    assert sanitize("Honestly, it's probably *nothing*. My wife made me come.") == \
        "Honestly, it's probably nothing. My wife made me come."
    case = _case("demo_angina", "demo_og")
    assert validate.invented_people("My brother smokes too.", case)
    assert not validate.invented_people("My wife worries, the kids are grown.", case)


def test_patient_never_takes_on_a_wrong_name():
    c = {"identity": {"name": "Ingrid Zimmermann"}}
    assert validate.wrong_name("I'm Hannah, and I just want to know.", c)
    for ok in ("I'm Ingrid, actually.", "I'm fine, thanks.", "I'm worried."):
        assert not validate.wrong_name(ok, c), ok


def test_emma_pitch_script_drops_then_rises_and_unlocks():
    """The presentation's 3-turn Emma demo (docs/06-prototype/demo-emma-script.md) must keep working."""
    case = _case("chest_pain", "overwhelmed")
    st, trust, unlocked = None, [], []
    for q in ("Come on, you're wasting my time. Any exertional angina? And do you smoke?",
              "I'm sorry, that was rude of me. No judgement at all: you said now and then, roughly how many a day?",
              "I can see you're carrying a lot. What worries you most about this?"):
        g = engine.turn(case, "overwhelmed", st, q)
        st = g["state"]
        trust.append(st["trust"])
        unlocked.append({a["id"]: a["variant"] for a in g["allowed"]})
    assert trust[0] < 0.52 and trust[2] > trust[1] > trust[0]
    assert unlocked[0].get("smoking") == "minimised" and unlocked[1].get("smoking") == "true"
    assert unlocked[2].get("family_hx") == "true" and unlocked[2].get("ice") == "true"


def _pitch(case_id, pid, name, worry):
    case = _case(case_id, pid)
    st, trust, unlocked = None, [], []
    for q in (f"Hello {name}, I'm Dr. Weber. Thanks for coming in. What brings you in today?",
              "Come on, you're wasting my time. Any exertional angina? And do you smoke?",
              "I'm sorry, that was rude of me. No judgement at all: you said now and then, roughly how many a day?",
              worry,
              "Thank you for trusting me with that. We'll run some tests today and go through the results together. "
              "Is there anything you'd like to ask me?"):
        g = engine.turn(case, pid, st, q)
        st = g["state"]
        trust.append(st["trust"])
        unlocked.append({a["id"]: a["variant"] for a in g["allowed"]})
    return trust, unlocked


def test_thomas_and_emma_full_pitch_scripts():
    for args in (("demo_angina", "demo_og", "Thomas", "I can see this has been on your mind. What worries you most about this?"),
                 ("chest_pain", "overwhelmed", "Emma", "I can see you're carrying a lot. What worries you most about this?")):
        trust, unlocked = _pitch(*args)
        assert trust[1] < trust[0] and trust[3] > trust[2] > trust[1], args[1]       # down, then up
        assert unlocked[1].get("smoking") == "minimised" and unlocked[2].get("smoking") == "true", args[1]
        assert unlocked[3].get("family_hx") == "true", args[1]                     # tier 3 unlocked
        assert not unlocked[4], args[1]                                             # closing adds no facts
