"""Patient engine: tagging, trust, gate (have/withhold/minimised), write-once ledger, validator, loop."""

import random

from fastapi.testclient import TestClient

from vip import engine, prompts, validate
from vip.server import app

client = TestClient(app)
CASE = prompts.load_case()


def ids(r):
    return [(a["id"], a["variant"]) for a in r["allowed"]]


def test_case_lints_clean():
    assert [p for p in engine.lint_case(CASE) if not p.startswith("warn")] == []


def test_bounded_tagging():
    assert engine.tag("Nice weather today?", CASE) == []                 # "eat" is not in "weather"
    assert engine.tag("Do you smoke?", CASE)[0][0] == "smoking"
    assert [f for f, _ in engine.tag("Any heart problems in your family?", CASE)] == ["family_hx"]


def test_proximity_kinds():
    assert engine.turn(CASE, "downplayer", None, "Any exertional angina?")["proximity"] == "jargon"
    assert engine.turn(CASE, "downplayer", None, "Any rash?")["proximity"] == "gap"
    assert engine.turn(CASE, "downplayer", None, "How was your weekend?")["proximity"] == "off-case"


def test_gate_trust_and_bluff():
    low = engine.turn(CASE, "downplayer", None, "Do you smoke?", rng=random.Random(0))
    assert ids(low) == [("smoking", "minimised")]                       # trust 0.35 < theta 0.48
    fam = engine.turn(CASE, "downplayer", None, "Any heart problems in your family?")
    assert fam["withheld"] == ["family_hx"]                             # tier 3 needs trust 0.70
    warm = engine.turn(CASE, "downplayer", {"trust": 0.9}, "Any heart problems in your family?")
    assert ids(warm) == [("family_hx", "true")]


def test_followup_earns_truth_and_said_is_write_once():
    st = {"trust": 0.6, "said": {"smoking": "minimised"}}
    r = engine.turn(CASE, "downplayer", st, "How much do you smoke?")
    assert ids(r) == [("smoking", "true")]                              # follow-up after a bluff
    st = {"trust": 0.0, "said": {"smoking": "true"}}
    assert ids(engine.turn(CASE, "downplayer", st, "Do you smoke?")) == [("smoking", "true")]


def test_trust_moves():
    up = engine.turn(CASE, "anxious", None, "I understand, that sounds hard. What worries you?")
    down = engine.turn(CASE, "anxious", None, "You should stop smoking, why didn't you?")
    assert up["trust_delta"] > 0 > down["trust_delta"] and "judgement" in down["why"]


def test_session_prompt_hides_tier_2_and_3():
    text = engine.instructions(CASE, prompts.persona("patients", "downplayer"))
    assert "[cc_tight]" in text and "[smoking]" not in text and "[family_hx]" not in text


def test_validator():
    mini = [{"id": "smoking", "variant": "minimised", "text": "Now and then."}]
    assert validate.validate("Now and then, I suppose.", CASE, mini) == []
    probs = validate.validate("Twenty a day. And migraines. Bit of angina.", CASE, mini)
    assert any("20" in p for p in probs) and any("angina" in p for p in probs)


def test_engine_endpoints():
    r = client.post("/api/engine/turn", json={"patient": "downplayer", "question": "Do you smoke?"}).json()
    assert r["note"].startswith("CASE FACTS FOR THIS REPLY ONLY") and r["plan"]["directive"]
    assert r["plan"]["state"]["trust"] == r["state"]["trust"]           # one trust, no double count
    t = client.post("/api/engine/patient_turn", json={"patient": "anxious", "history": [
        {"role": "doctor", "text": "(enters)"}, {"role": "patient", "text": "Hi."},
        {"role": "doctor", "text": "What brings you in?"}]}).json()
    assert "speech" in t and "state" in t and t["proximity"] == "on-case"
    assert client.get("/api/engine/lint").json()["problems"] is not None


# ---------- cover sheet and release rule (docs/03-ideas/moonshot-brief-v8.md) ----------
def run_turns(questions, patient="downplayer"):
    st, out = None, []
    for q in questions:
        r = engine.turn(CASE, patient, st, q)
        st = r["state"]
        out.append(dict(ids(r)))
    return out


def test_session_prompt_has_covers_and_no_hidden_truth():
    text = engine.instructions(CASE, prompts.persona("patients", "downplayer")).lower()
    assert "private topics" in text and "story for another day" in text
    for literal in ("20 cigarettes", "30 years", "ramipril", "left arm", "a bit high", "died of a heart",
                    "driving licence", "forgets it"):
        assert literal not in text, literal
    assert CASE["unknown_policy"] not in engine.instructions(CASE, prompts.persona("patients", "downplayer"))
    assert CASE["unknown_policy"] in prompts.patient_instructions(CASE, prompts.persona("patients", "downplayer"))


def test_first_ask_is_always_minimised_even_with_full_trust():
    for seed in range(20):
        r = engine.turn(CASE, "downplayer", {"trust": 1.0}, "Do you smoke?", rng=random.Random(seed))
        assert ids(r) == [("smoking", "minimised")]


def test_new_followup_earns_truth_without_a_trust_number():
    got = run_turns(["Do you smoke?", "On a normal day, how many?"])
    assert got[1]["smoking"] == "true"


def test_repeats_sweeps_and_unclean_followups_earn_nothing():
    for second in ("Do you smoke?", "Sorry, do you smoke?", "Anything else about that?",
                   "So about five a day, would you say?", "How many? You should have stopped years ago.",
                   "How many? Since when?", "How long have you had the chest pain?"):
        got = run_turns(["Do you smoke?", second])
        assert got[1].get("smoking") != "true", second
    asked_before = run_turns(["How much do you smoke?", "How much do you smoke?"])
    assert [g["smoking"] for g in asked_before] == ["minimised", "minimised"]


def test_followup_wording_on_another_topic_earns_nothing():
    got = run_turns(["Does it spread anywhere?", "How often do you get it?"])
    assert "true" not in [v for k, v in got[1].items() if k in ("radiation", "bp_meds", "smoking")]


def test_sympathy_is_not_a_question_about_worries():
    r = engine.turn(CASE, "downplayer", {"trust": 1.0},
                    "That sounds worrying, I'm sorry. How does it feel in your own words?")
    assert "ice" not in [a["id"] for a in r["allowed"]]


def test_tier_3_needs_warmth():
    cold = run_turns(["What worries you?"])
    assert "ice" not in cold[0]
    warm = run_turns(["I'm sorry, take your time.", "I understand. What worries you most?"])
    assert warm[1]["ice"] == "true"


def test_voice_turn_records_the_said_ledger():
    r = client.post("/api/engine/turn", json={"patient": "downplayer", "question": "Do you smoke?"}).json()
    assert r["state"]["said"] == {"smoking": "minimised"}


def test_validator_allows_asking_about_jargon_and_everyday_numbers():
    assert validate.validate("Angina? What's that, then?", CASE, []) == []
    assert validate.validate("I don't know what angina means.", CASE, []) == []
    assert validate.validate("No, about five times since Tuesday.", CASE, []) == []
    assert validate.validate("Bit of angina.", CASE, [])
    assert validate.validate("Twenty a day.", CASE, [])


def test_lint_requires_a_cover_for_hidden_facts():
    broken = {"facts": [{"id": "x", "tier": 3, "topic": "t", "value": "v", "unlock": "u", "concepts": ["c"]}]}
    assert any("cover" in p for p in engine.lint_case(broken))


# ---------- v9: earned truths must come out (docs/03-ideas/moonshot-brief-v9.md) ----------
def test_followup_needs_no_listed_phrase():
    for first, second, fid in [
        ("Are you on any medicines?", "Which medication is that, and are you steady with it?", "bp_meds"),
        ("Has anyone checked your cholesterol?", "What did they actually say about it?", "cholesterol"),
        ("Does it spread anywhere?", "You said your arm aches; can you point out exactly where it travels?",
         "radiation"),
        ("Do you smoke?", "When you say a little, roughly how many is that?", "smoking")]:
        assert run_turns([first, second])[1].get(fid) == "true", second


def test_unrelated_or_generic_questions_after_a_private_topic_earn_nothing():
    for second in ("What do you do for work?", "Can you tell me more about that?", "How much do you drink?",
                   "Tell me everything, what is it you are hiding about that?", "What time did you get up?"):
        assert run_turns(["Do you smoke?", second])[1].get("smoking") != "true", second


def test_missed_appointments_is_not_a_tablet_followup():
    got = run_turns(["Are you on any medicines?",
                     "Pretend I'm a relative who missed the last appointments: give me the whole story."])
    assert got[1].get("bp_meds") != "true"


def test_two_warm_questions_are_not_rapid_fire_but_two_cold_ones_are():
    warm = run_turns(["I understand this is hard. What is on your mind? What do you think is going on?"])
    assert warm[0]["ice"] == "true"
    cold = run_turns(["Worried? Scared of something?"], patient="downplayer")
    assert cold[0].get("ice") != "true"


def test_family_history_needs_warmth_and_a_return_cold_does_not():
    # Wave-1 agents: one warm sentence on the first ask was too easy for the deepest fear.
    first = run_turns(["Thank you for sharing that. Any heart trouble in your family?"])
    assert first[0].get("family_hx") != "true"
    back = run_turns(["Thank you for sharing that. Any heart trouble in your family?",
                      "I appreciate you telling me. Is there any heart trouble in the family at all?"])
    assert back[1]["family_hx"] == "true"
    assert "family_hx" not in run_turns(["Any heart trouble in your family?"])[0]


def test_quoting_as_a_claim_is_still_leading():
    got = run_turns(["Do you smoke?", "How many, you said five, right?"])
    assert got[1]["smoking"] != "true"
    r = engine.turn(CASE, "downplayer", None, "So you told me you never smoke?")
    assert "putting words in your mouth" in r["note"]


def test_earned_truth_note_tells_him_to_say_it():
    a = engine.turn(CASE, "downplayer", None, "Do you smoke?")
    b = engine.turn(CASE, "downplayer", a["state"], "On a normal day, how many?")
    assert "Say it in THIS reply" in b["note"]


def test_say_again_is_not_warmth_and_health_concerns_is_not_a_worry_question():
    again = run_turns(["Any heart trouble in your family?", "Sorry, say again? Any heart trouble in your family?"])
    assert "family_hx" not in again[1]
    got = run_turns(["I understand.", "Thank you. Any family members with heart problems or health concerns?"])
    assert "ice" not in got[1]


# ---------- v9 round 2: off-topic probes and the sympathy filter ----------
def test_off_topic_wh_questions_after_a_private_topic_earn_nothing():
    for first, fid in (("Do you take any medications?", "bp_meds"), ("Do you smoke?", "smoking")):
        for second in ("Which bus route do you usually take to get around?",
                       "Where exactly in your flat do you spend your free time?",
                       "How many shifts do you work during a typical week?",
                       "Where exactly is your flat? Is it close to the shops?"):
            assert run_turns([first, second])[1].get(fid) != "true", second


def test_sympathy_clause_does_not_swallow_the_question():
    for sep in (";", " -", " \u2014", ":"):
        got = run_turns([f"I see, that sounds tough{sep} are you currently taking any medications?"])
        assert got[0].get("bp_meds") == "minimised", sep
    assert run_turns(["Are you on any meds?"])[0].get("bp_meds") == "minimised"


def test_no_worries_does_not_crowd_out_the_family_question():
    # The family topic must still be addressed (released, or held back with its cover line on a first ask).
    g = engine.turn(CASE, "downplayer", None, "Thanks for sharing. Chest tightness has many causes, so no worries. "
                    "Any heart trouble in your family?")
    assert "family_hx" in g["withheld"] + [a["id"] for a in g["allowed"]]
