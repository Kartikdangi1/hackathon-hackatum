import os
import random

os.environ["VIP_FAKE"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from vip import casting, delivery, engine, validate  # noqa: E402
from vip.server import app  # noqa: E402

client = TestClient(app)
CASE = casting.case_for("chest_pain", "downplayer")


def t(q, pid="downplayer", st=None, case=CASE):
    return engine.turn(case, pid, st, q)


@pytest.mark.parametrize("q,zone", [
    ("What did you have for breakfast?", "life"), ("How do you get to work?", "life"), ("Any plans for the weekend?", "life"),
    ("How's work been lately?", "life"), ("What does your wife think?", "inner"), ("What do you think is causing it?", "inner"),
    ("What scares you most?", "inner"), ("Have you ever been in hospital?", "medical"), ("Have you ever broken a bone?", "medical"), ("Any rash?", "medical"), ("Any kidney problems?", "medical"),
    ("Maybe it's just from sitting all day.", "reaction"), ("Don't worry, it's probably nothing.", "reaction"),
    ("We'll do an ECG today.", "reaction"), ("Do you have any questions for me?", "reaction"),
])
def test_zone_of_each_kind_of_doctor_turn(q, zone):
    assert t(q)["zone"] == zone, q


def test_the_word_family_alone_is_life_but_a_family_history_question_is_medical():
    life = t("Tell me a bit about your family.")
    assert life["zone"] == "life" and "family_hx" not in [a["id"] for a in life["allowed"]] + life["withheld"]
    hist = t("Any heart problems in the family?")
    assert hist["zone"] == "medical" and "family_hx" in hist["withheld"] + [a["id"] for a in hist["allowed"]]
    # a follow-up straight after the history question stays medical
    after = t("And your mother?", st=hist["state"])
    assert after["zone"] == "medical"


def test_notes_are_free_for_life_and_inner_and_locked_for_medical():
    life = t("How do you get to work?")["note"]
    assert "zone 2: free" in life and "Answer the question that was asked FIRST" in life and "cover line, like a real person" not in life
    assert "one to four spoken sentences" in life
    inner = t("What scares you most?")["note"]
    assert "zone 3: free" in inner and "PRIVATE TOPICS stay private" in inner
    gap = t("Have you ever broken a bone?")["note"]
    assert "MEDICAL question your facts do not cover" in gap and "No, not that I know of" in gap and "never thought about it" in gap
    assert "under 12 words" in gap and "under 12 words" not in life


def test_reactions_come_from_the_persona_table():
    benign = t("Maybe it's just from sitting all day.")["note"]
    assert "explanation" in benign and "Sitting all day, yeah" in benign
    heart = t("It could be your heart, to be honest.")["note"]
    assert "Don't think so" in heart
    assert "Right. Good." in t("Don't worry, it's nothing serious.")["note"]
    assert "Will it take long" in t("We'll do an ECG and see you next week.")["note"]
    assert "Checks it against what he already said ONLY" in t("To summarise, you have chest tightness on the stairs.")["note"]
    assert "DIFFERENT words" in t("Sorry, could you say that again?")["note"]


def test_a_statement_that_names_a_topic_gates_no_fact_in():
    r = t("To summarise, you have chest tightness on the stairs and take tablets.")
    assert r["kind"] == "summary" and r["allowed"] == [] and r["withheld"] == [] and r["zone"] == "reaction"
    r = t("Maybe it's your blood pressure tablets, or the smoking.")
    assert r["kind"] == "explanation" and r["allowed"] == [] and r["zone"] == "reaction"
    assert t("Do you take any tablets?")["zone"] == "medical"                      # a real question still gates


@pytest.mark.parametrize("q", ["I'd like to ask you about your smoking.", "I want to know about your tablets.",
                               "Let me ask you about your medication.", "Talk me through the chest tightness.",
                               "You should tell me about your smoking habits."])
def test_requests_for_information_are_still_questions(q):
    r = t(q)
    assert r["kind"] == "question" and r["zone"] == "medical" and (r["allowed"] or r["withheld"]), q


def test_questions_for_the_doctor_open_up_with_trust():
    cold = t("Do you have any questions for me?")["note"]
    assert "Will I be able to drive Monday?" in cold and "licence" not in cold
    warm = engine.turn(CASE, "downplayer", {"trust": 0.9}, "Do you have any questions for me?")["note"]
    assert "licence" in warm


def test_free_replies_are_not_capped_at_three_words():
    tr = delivery.persona_traits("downplayer")
    cap = "1 to 3 words only"
    for _ in range(30):
        assert cap not in delivery.plan_turn(tr, delivery.State(), "x", rng=random.Random(_), free=True)["directive"]
    assert any(cap in delivery.plan_turn(tr, delivery.State(), "x", rng=random.Random(_))["directive"] for _ in range(30))


def test_validator_only_judges_zone_one():
    q = "Did you have to wait long today?"
    assert validate.validate("About forty minutes. A magazine from 2019.", CASE, [], {}, q, "life") == []
    assert validate.validate("Married 31 years, two kids, ten stops on the tram.", CASE, [], {}, "Tell me about your life", "life") == []
    assert validate.validate("Twenty a day.", CASE, [], {}, "How many a day?", "medical")                 # still a medical number
    assert validate.validate("Maybe it's a virus, I'm worried.", CASE, [], {}, "What do you think is causing it?", "inner") == []
    assert validate.validate("I had a virus last week.", CASE, [], {}, "How was your week?", "life")      # a claim, not a guess
    assert validate.validate("I sleep in the armchair after work.", CASE, [], {}, "What do you do after work?", "life") == []
    assert validate.validate("Bit of angina.", CASE, [], {}, "What do you think is causing it?", "inner")  # clinical jargon stays out


def test_hidden_facts_are_enforced_with_leak_terms_until_earned():
    q = "What scares you most?"
    assert validate.validate("What if it's my heart, like my father's?", CASE, [], {}, q, "inner")
    assert not validate.validate("What if it's my heart?", CASE, [{"id": "ice", "variant": "true", "text": "x"}], {}, q, "inner")
    assert not validate.validate("What if it's my heart?", CASE, [], {"ice": "true"}, q, "inner")     # earned earlier
    assert not validate.validate("Dad, you mean?", CASE, [], {}, "Did your dad have heart trouble?", "medical")  # his own words


def test_repair_keeps_the_life_and_drops_the_broken_sentence():
    reply = "Sunday's coffee with Anna's sister. My father died of a heart attack. Lena rings at five."
    fixed = validate.repair(reply, CASE, [], {}, "What do you do on Sunday?", "life")
    assert "father" not in fixed and "Anna" in fixed and "Lena" in fixed
    assert validate.repair("My father died.", CASE, [], {}, "How are you?", "life") == ""


def test_text_turn_reports_zone_in_fake_mode():
    hist = [{"role": "doctor", "text": "(enters)"}, {"role": "patient", "text": "Hello."},
            {"role": "doctor", "text": "What did you have for breakfast?"}]
    r = client.post("/api/engine/patient_turn", json={"patient": "downplayer", "history": hist}).json()
    assert r["zone"] == "life" and r["kind"] == "question" and "repaired" in r
    s = client.post("/api/engine/turn", json={"patient": "downplayer", "question": "Any plans for the weekend?"}).json()
    assert s["zone"] == "life" and "1 to 3 words only" not in s["plan"]["directive"]


def test_session_prompt_states_the_three_zones_and_scopes_the_old_rules_to_medical():
    from vip import prompts
    text = engine.instructions(CASE, prompts.persona("patients", "downplayer"))
    assert "THREE ZONES" in text and "ZONE 2, YOUR LIFE" in text and "ZONE 3, YOUR INNER WORLD" in text
    assert "DISCLOSURE RULES (zone 1, medical facts only)" in text
    assert "never really thought about it" not in text and "A private topic is only its MEDICAL content" in text


def test_a_cover_line_on_an_everyday_question_is_a_validation_failure():
    q = "Tell me a bit about your family."
    bad = validate.validate("Family... that's a story for another day.", CASE, [], {}, q, "life")
    assert any("cover line used on an everyday-life question" in p for p in bad)
    assert not validate.validate("Married to Anna, two grown kids, and a grandson called Luca.", CASE, [], {}, q, "life")
    # on a medical question about family history the same line is the designed cover
    assert not validate.validate("Family... that's a story for another day.", CASE, [], {}, "Any heart problems in the family?", "medical")


def test_curt_doctoring_costs_trust_but_is_not_abuse():
    r = t("Hurry up, just answer the question, yes or no.")
    assert "curt" in r["why"] and r["mood"]["name"] == "calm" and not r["left"]
    assert r["trust_delta"] < 0


def test_a_trusted_doctor_asking_the_specific_thing_gets_the_true_amount_at_once():
    st = {"trust": 0.8}
    r = engine.turn(CASE, "downplayer", st, "How many cigarettes a day do you smoke, roughly?")
    assert [(a["id"], a["variant"]) for a in r["allowed"]] == [("smoking", "true")]
    cold = engine.turn(CASE, "downplayer", {"trust": 0.4}, "How many cigarettes a day do you smoke, roughly?")
    assert [(a["id"], a["variant"]) for a in cold["allowed"]] == [("smoking", "minimised")]
    rude = engine.turn(CASE, "downplayer", {"trust": 0.8}, "Hurry up, how many cigarettes a day?")
    assert rude["allowed"][0]["variant"] == "minimised" or rude["state"]["trust"] < 0.8 + 0.1


def test_a_patient_may_downplay_a_fact_but_not_deny_it():
    q = "Does it spread anywhere?"
    assert validate.validate("No, it doesn't spread anywhere, just stays there.", CASE, [], {}, q, "medical")
    assert not validate.validate("My arm aches a bit sometimes, but that's just gripping the wheel.", CASE,
                                 [{"id": "radiation", "variant": "minimised", "text": "My arm aches a bit sometimes."}], {}, q, "medical")
    assert validate.validate("I don't smoke.", CASE, [], {}, "Do you smoke?", "medical")
