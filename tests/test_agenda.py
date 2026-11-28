"""The patient's own agenda (vip/agenda.py): weights from his fields, the books the code keeps, the invariants,
the closing and teach-back flow, the outcome link. Offline (VIP_FAKE=1): the mind step uses its deterministic stand-in."""

import asyncio
import os

os.environ["VIP_FAKE"] = "1"

import pytest
from fastapi.testclient import TestClient

from vip import agenda, casting, engine, post_visit, prompts, roster
from vip.server import app

client = TestClient(app)
roster.register()


def P(pid):
    return prompts.persona("patients", pid)


# ---------------------------------------------------------------- weights from his own fields
def test_weights_are_derived_from_his_fields():
    thomas, walter, grete = (agenda.derive_weights(P(x)) for x in ("downplayer", "anxious", "proud_widow"))
    for w in (thomas, walter, grete):
        assert abs(sum(w.values()) - 1) < 0.01
    assert max(thomas, key=thomas.get) == "life"            # his licence and Monday's shift
    assert max(walter, key=walter.get) == "safe"            # "Is it serious? Be honest with me."
    assert max(grete, key=grete.get) == "life"              # her flat, choir, staying independent
    assert walter["safe"] > thomas["safe"] and agenda.anxiety(P("anxious")) > agenda.anxiety(P("downplayer"))


def test_anxious_patient_fills_safe_more_slowly():
    raw = {"addressed": {"safe": "fully"}}
    hist = [{"role": "doctor", "text": "It is safe to go home."}]
    calm = agenda.apply_mind(agenda.new_state(P("downplayer")), raw, hist, P("downplayer"))
    anxious = agenda.apply_mind(agenda.new_state(P("anxious")), raw, hist, P("anxious"))
    assert anxious["needs"]["safe"] < calm["needs"]["safe"]


# ---------------------------------------------------------------- the books
def _turn(a, doctor_text, raw, persona="downplayer", prior=()):
    hist = list(prior) + [{"role": "doctor", "text": doctor_text}]
    return agenda.apply_mind(a, raw, hist, P(persona)), hist


def test_doubt_is_short_and_a_reason_ends_it():
    a = agenda.new_state(P("downplayer"))
    a, h = _turn(a, "This could be cancer.", {"dx_said": "This could be cancer", "reason_given": False, "accepted": "no"})
    assert a["dx"] and not a["accepted"] and a["doubt"] == 1
    a, h = _turn(a, "I say so because of the years of smoking.", {"reason_given": True, "accepted": "no"}, prior=h)
    assert a["accepted"] and a["done"] == "not yet"


def test_the_doctor_never_explaining_ends_in_a_polite_exit():
    a, h = agenda.new_state(P("downplayer")), []
    for i, txt in enumerate(["Hello.", "It's probably your heart.", "Take care.", "Next patient.", "Goodbye."]):
        raw = {"dx_said": "probably your heart" if i == 1 else "", "reason_given": False, "accepted": "no", "wrapping_up": i >= 3}
        a, h = _turn(a, txt, raw, prior=h)
    assert a["done"] == "giving up" and a["stage"] == "closing" and a["closing_line"] in agenda.GIVE_UPS


def test_the_dx_must_be_the_doctors_own_words():
    a, _ = _turn(agenda.new_state(P("downplayer")), "Let me examine you.", {"dx_said": "you have lung cancer", "reason_given": True})
    assert a["dx"] == "" and not a["accepted"]


def test_plan_items_are_only_what_the_doctor_said():
    raw = {"plan_items": [{"item": "a daily tablet", "quote": "one tablet every morning", "clarity": "clear"},
                          {"item": "a scan", "quote": "an MRI of the brain", "clarity": "clear"}]}
    a, _ = _turn(agenda.new_state(P("downplayer")), "Take one tablet every morning please.", raw)
    assert [p["item"] for p in a["plan"]] == ["a daily tablet"]


def test_feeling_is_words_not_numbers():
    a, _ = _turn(agenda.new_state(P("downplayer")), "Hello", {"feeling": "uneasy, about 7 out of 10 scared"})
    assert not any(c.isdigit() for c in a["feeling"])


def test_done_needs_acceptance_and_a_plan_and_a_say_back_comes_first():
    a, h = agenda.new_state(P("downplayer")), []
    steps = [("It could be angina because it comes on the stairs.", {"dx_said": "could be angina", "reason_given": True,
                                                                      "addressed": {"understand": "fully", "accept": "fully"}}),
             ("One tablet every morning and a spray.", {"addressed": {"plan": "fully"}, "plan_items": [
                 {"item": "tablet", "quote": "One tablet every morning", "clarity": "clear"}]}),
             ("Do not drive until the test.", {"addressed": {"life": "fully"}}),
             ("Call 112 if it gets worse.", {"addressed": {"safe": "fully"}, "done": "yes", "wrapping_up": True,
                                             "closing_line": "Right. Thanks, doc."})]
    for txt, raw in steps:
        a, h = _turn(a, txt, raw, prior=h)
    assert a["accepted"] and a["stage"] == "teachback" and a["done"] == "not yet"        # he says it back first
    a["teach"]["text"] = "tablet in the morning"
    a, h = _turn(a, "Yes, that's right.", {"teach_reaction": "confirmed", "done": "yes", "wrapping_up": True,
                                           "closing_line": "Right. Thanks, doc."}, prior=h)
    assert a["stage"] == "closing" and a["done"] == "yes" and a["closing_line"] == "Right. Thanks, doc."


def test_a_correction_makes_him_say_it_back_again():
    a = agenda.new_state(P("downplayer"))
    a.update(dx="angina", reason=True, accepted=True, stage="teachback", plan=[{"item": "tablet", "quote": "tablet", "clarity": "vague"}])
    a["teach"].update(text="tablet when it hurts?", attempts=1)
    a, _ = _turn(a, "No, every morning.", {"teach_reaction": "corrected"})
    assert a["teach"]["corrected"] and a["teach"]["text"] == "" and a["plan"][0]["clarity"] == "clear"


# ---------------------------------------------------------------- invariants
CASE = casting.case_for("chest_pain", "downplayer")


def chk(reply, doctor="", patient=(), allowed=(), said=None):
    return agenda.check(reply, doctor_lines_=[doctor] if doctor else [], patient_lines_=list(patient), case=CASE,
                        allowed=list(allowed), said=said or {})


@pytest.mark.parametrize("reply", ["It's not cancer.", "No, it's not my heart.", "I don't have that.", "That's not it.",
                                   "It can't be.", "There's nothing wrong with me.", "I don't have cancer."])
def test_flat_denials_of_the_doctors_suggestion_are_caught(reply):
    assert any("flat denial" in p for p in chk(reply, "I think it could be cancer."))


@pytest.mark.parametrize("reply", ["Cancer? Why do you think that?", "From the stairs? You sure?", "I just hope it's not serious.",
                                   "It's not that bad, really.", "Hm. Right. If you say so."])
def test_doubt_as_a_question_or_a_hope_is_fine(reply):
    assert not any("flat denial" in p for p in chk(reply, "I think it could be cancer."))


def test_like_i_said_and_you_said_need_a_real_earlier_line():
    assert chk("Like I said, it's the stairs.", patient=[])                              # he said nothing before
    assert not chk("Like I said, it's the stairs.", patient=["It hurts on the stairs."])
    assert chk("You said it was my heart.", doctor="Please sit down.")
    assert not chk("You said it was my heart.", doctor="I think it's your heart.")


def test_no_assistant_talk_no_invented_tests_visits_or_drugs():
    assert any("assistant" in p for p in chk("Great question! How can I help you today?"))
    assert any("never had" in p for p in chk("I had an MRI last year."))
    assert any("medicine" in p for p in chk("I take atorvastatin for it."))
    assert not any("medicine" in p for p in chk("Atorvastatin? Is that a pill?", doctor="I'll start you on atorvastatin."))
    assert any("dose" in p for p in chk("Fifty mg, was it?"))


def test_hidden_facts_are_not_said_before_the_gate_allows_them():
    assert any("father" in p for p in chk("My father died of a heart attack at 58."))
    ok = chk("My father died of a heart attack at 58.", allowed=[{"id": "family_hx", "variant": "true", "text": "x"}])
    assert not any("father" in p for p in ok)


# ---------------------------------------------------------------- the whole loop through the API (offline)
def _api_turn(history, state):
    return client.post("/api/engine/patient_turn", json={"case": "chest_pain", "patient": "downplayer", "history": history,
                                                         "state": state}).json()


def test_the_reply_carries_the_agenda_note_and_never_waits_for_the_mind_step():
    st = {"agenda": agenda.get({}, P("downplayer"))}
    st["agenda"].update(dx="angina", reason=True, accepted=True, feeling="wary but listening")
    hist = [{"role": "doctor", "text": "(enters)"}, {"role": "patient", "text": "Morning."},
            {"role": "doctor", "text": "What brings you in?"}]
    r = _api_turn(hist, st)
    assert r["state"]["agenda"]["dx"] == "angina" and "closing" in r


def test_mind_endpoint_updates_the_agenda_and_hands_back_a_follow_up():
    hist = [{"role": "doctor", "text": "Hello."}, {"role": "patient", "text": "Hi."},
            {"role": "doctor", "text": "I think it could be angina because it comes on the stairs. Take a tablet and a spray. "
                                       "Don't drive until the ECG. Call 112 if it gets worse. Goodbye."}]
    r = client.post("/api/engine/mind", json={"case": "chest_pain", "patient": "downplayer", "history": hist, "state": {}}).json()
    assert r["agenda"]["dx"] and r["agenda"]["accepted"] and set(r["needs"]) == set(agenda.NEEDS)
    # the same turn is not read twice
    again = client.post("/api/engine/mind", json={"case": "chest_pain", "patient": "downplayer", "history": hist,
                                                  "state": {"agenda": r["agenda"]}}).json()
    assert again["agenda"]["doubt"] == r["agenda"]["doubt"] and again["follow_up"] is None


def test_audit_endpoint_flags_a_violation_in_live_voice():
    r = client.post("/api/engine/audit", json={"case": "chest_pain", "patient": "downplayer",
                                               "history": [{"role": "doctor", "text": "I think it could be cancer."}],
                                               "reply": "No, it's not cancer.", "state": {}}).json()
    assert r["critical"]


# ---------------------------------------------------------------- outcome link
def _pv(ag):
    return post_visit.simulate_post_visit(case_id="chest_pain", patient_id="downplayer", facts_disclosed=["bp_meds"],
                                          history=[{"role": "doctor", "text": "x"}], trust_end=0.6, agenda=ag)


def test_understood_and_correct_is_adherent_and_stable():
    a = agenda.new_state(P("downplayer"))
    a.update(accepted=True, plan=[{"item": "tablet", "quote": "tablet", "clarity": "clear"}], teach={"text": "t", "grade": "correct", "attempts": 1, "corrected": False})
    a["needs"]["life"] = 1.0
    r = _pv(a)
    meds = next(o for o in r["outcomes"] if o["task"].startswith("Medication"))
    assert meds["status"] == "passed" and next(o for o in r["outcomes"] if o["task"] == "72 hours at home")["status"] == "passed"


def test_misunderstood_or_unconvinced_is_non_adherent_and_at_risk():
    a = agenda.new_state(P("downplayer"))
    a.update(accepted=False, plan=[{"item": "tablet", "quote": "tablet", "clarity": "lost"}])
    r = _pv(a)
    assert next(o for o in r["outcomes"] if o["task"].startswith("Medication"))["status"] == "missed"
    assert "shift" in next(o for o in r["outcomes"] if o["task"] == "72 hours at home")["detail"] and r["tone"] == "danger"


def test_post_visit_without_an_agenda_is_unchanged():
    assert _pv(None)["agenda"] == {}
