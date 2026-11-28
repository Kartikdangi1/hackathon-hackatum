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


def test_notes_are_one_line_per_situation():
    life = t("How do you get to work?")["note"]
    assert "An everyday question" in life and "from your life" in life and "under 12 words" not in life
    inner = t("What scares you most?")["note"]
    assert "own view or feelings" in inner and "Private for now" in inner
    gap = t("Have you ever broken a bone?")["note"]
    assert "Your health facts don't cover this" in gap and "No, not that I know of" in gap
    assert "Medical facts: only those above" in gap
    assert len(life.split()) < 120                                  # a line about the situation, not a rule pile


def test_reactions_are_what_the_doctor_did_and_the_character_reacts():
    assert "offers an explanation" in t("Maybe it's just from sitting all day.")["note"]
    assert "sounds worrying" in t("It could be your heart, to be honest.")["note"]
    assert "reassures you" in t("Don't worry, it's nothing serious.")["note"]
    assert "announces a plan" in t("We'll do an ECG and see you next week.")["note"]
    assert "sums up what you said" in t("To summarise, you have chest tightness on the stairs.")["note"]
    assert "different words" in t("Sorry, could you say that again?")["note"]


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


def test_an_invitation_to_ask_uses_what_the_character_will_ask():
    note = t("Do you have any questions for me?")["note"]
    assert "invites your questions" in note and "So I can drive Monday?" in note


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


def test_session_prompt_has_no_zone_or_rule_pile_but_the_shared_rules():
    from vip import prompts
    text = engine.instructions(CASE, prompts.persona("patients", "downplayer"))
    assert "THREE ZONES" not in text and "DISCLOSURE RULES" not in text and "NEVER SOUND LIKE AN ASSISTANT" not in text
    assert "never really thought about it" not in text and "A private topic" not in text
    assert text.count("\n") < 90 and "RULES\n1." in text


def test_a_reaction_that_restates_the_complaint_is_regenerated_and_assistant_speak_is_caught():
    bad = "Yeah, that makes sense. But the tightness in the middle of my chest, like a band, when climbing stairs..."
    assert any("restates the main complaint" in p for p in validate.validate(bad, CASE, [], {}, "Maybe it's stress.", "reaction", "explanation"))
    assert not validate.validate("Could be, yeah. It has been a mad month.", CASE, [], {}, "Maybe it's stress.", "reaction", "explanation")
    assert not any("restates" in p for p in validate.validate(bad, CASE, [], {}, "What's the issue?", "medical", "question"))
    assert any("assistant-style" in p for p in validate.validate("How can I help you with that?", CASE, [], {}, "Hello", "reaction", "statement"))
    r = client.post("/api/tag_facts", json={"text": "Of course! Is there anything else you would like to know?"}).json()
    assert r.get("assistant")
