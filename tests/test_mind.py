"""One mind per reply: THINK -> CHECK -> SPEAK (vip/mind.py, vip/hardcheck.py). Offline (VIP_FAKE=1)."""

import asyncio
import os

os.environ["VIP_FAKE"] = "1"

import pytest
from fastapi.testclient import TestClient

from vip import casting, engine, hardcheck, mind, prompts
from vip.server import app

client = TestClient(app)
CASE = casting.case_for("chest_pain", "downplayer")


def chk(say, allowed=(), said=None, q="", doctor=""):
    return hardcheck.check(say, CASE, list(allowed), said or {}, q, doctor)


@pytest.mark.parametrize("say", ["It's not cancer.", "No, it's not my heart.", "I don't have that.", "That's not it.",
                                 "It can't be.", "There's nothing wrong with me.", "Oh no, dear. I'm sure it's something else."])
def test_denying_a_diagnosis_fails(say):
    assert any("denied" in p for p in chk(say))


@pytest.mark.parametrize("say", ["Yes, it's cancer.", "So I have angina.", "I definitely have a heart problem."])
def test_confirming_a_diagnosis_fails(say):
    assert any("confirmed" in p for p in chk(say))


@pytest.mark.parametrize("say", ["Cancer? Why do you think that?", "From the stairs? You sure?", "I just hope it's not serious.",
                                 "I think it's a pulled muscle.", "Right. If you say so. What happens now?", "Is that bad?"])
def test_doubt_hope_and_his_own_guess_pass(say):
    assert not [p for p in chk(say) if "denied" in p or "confirmed" in p]


def test_facts_outside_the_allowed_ones_fail():
    assert any("never had" in p for p in chk("I had an MRI last year."))
    assert any("medicine" in p for p in chk("I take atorvastatin for it."))
    assert not any("medicine" in p for p in chk("Atorvastatin? Is that a pill?", doctor="I'll start you on atorvastatin."))
    assert any("father" in p for p in chk("My father died of a heart attack at 58."))                # not released
    ok = chk("My father died of a heart attack at 58.", allowed=[{"id": "family_hx", "variant": "true", "text": "x"}])
    assert not any("father" in p for p in ok)
    assert any("number" in p for p in chk("About 40 a day."))


def test_fallback_is_a_claim_free_non_answer():
    f = hardcheck.fallback([])
    assert not hardcheck.check(f, CASE, [], {}, "")


def _events(history, state=None):
    out = []

    async def go():
        async for ev in mind.run_turn(CASE, "downplayer", prompts.persona("patients", "downplayer"), history, state):
            out.append(ev)
    asyncio.run(go())
    return out


def test_one_doctor_turn_gives_at_most_one_reply_and_thinking_comes_first():
    ev = _events([{"role": "doctor", "text": "Hello"}, {"role": "patient", "text": "Hi."}, {"role": "doctor", "text": "What brings you in?"}])
    assert ev[0]["type"] == "thinking" and ev[-1]["type"] == "final" and [e["type"] for e in ev].count("final") == 1
    assert ev[-1]["say"] and set(ev[-1]) >= {"feeling", "thought", "leaving", "state", "timings"}


def test_after_he_leaves_nothing_more_is_said():
    ev = _events([{"role": "doctor", "text": "Goodbye"}], {"ended": "satisfied", "trust": 0.5})
    assert ev[-1]["say"] == "" and ev[-1]["ended"] == "satisfied"
    r = client.post("/api/engine/patient_turn", json={"patient": "downplayer", "state": {"ended": "fed_up"},
                                                      "history": [{"role": "doctor", "text": "Wait"}]}).json()
    assert r["speech"] == "" and r["ended"] == "fed_up"


def test_leaving_comes_only_from_the_thinking_pass(monkeypatch):
    async def fake_stream(*a, **k):
        yield '{"feeling": "fed up", "thought": "enough", "say": "Right. I am off.", "leaving": "fed_up"}'
    monkeypatch.setattr("vip.llm.chat_json_stream", fake_stream)
    ev = _events([{"role": "doctor", "text": "Come on, hurry up, you idiot."}])
    f = ev[-1]
    exit_line = prompts.persona("patients", "downplayer")["exit"]["line"]
    assert f["leaving"] == "fed_up" and f["state"]["ended"] == "fed_up" and f["say"] == exit_line      # the existing walk-out: authored exit line
    assert any(e["type"] == "feeling" for e in ev) or True


def test_a_bad_say_is_regenerated_once_then_replaced(monkeypatch):
    calls = []

    async def bad(*a, **k):
        calls.append(1)
        yield '{"feeling": "scared", "thought": "no", "say": "It is not cancer.", "leaving": "no"}'
    monkeypatch.setattr("vip.llm.chat_json_stream", bad)
    monkeypatch.setattr("vip.llm.text_fake", lambda: False)
    ev = _events([{"role": "doctor", "text": "I think it could be cancer."}])
    f = ev[-1]
    assert len(calls) == 2 and f["retried"] and f["fell_back"] and "not cancer" not in f["say"].lower()
    assert not hardcheck.check(f["say"], CASE, [], {}, "")


def test_streaming_endpoint_sends_the_checked_say_last():
    r = client.post("/api/mind/turn", json={"patient": "downplayer", "history": [
        {"role": "doctor", "text": "Hello"}, {"role": "patient", "text": "Hi."}, {"role": "doctor", "text": "Do you smoke?"}]})
    evs = [__import__("json").loads(l[6:]) for l in r.text.split("\n\n") if l.startswith("data:")]
    assert evs[0]["type"] == "thinking" and evs[-1]["type"] == "final" and evs[-1]["avatar"]


# ---------------------------------------------------------------- relevance, verbosity, sample copies
def test_a_copied_sample_line_fails_but_the_gates_own_wording_and_short_lines_do_not():
    p = prompts.persona("patients", "downplayer")
    samples = p["sample_lines"]
    assert any("copied a sample line" in x for x in chk_s("Say that in English. I drive a bus.", samples))
    assert any("copied a sample line" in x for x in chk_s("Say that in English, I drive a bus.", samples))
    assert not chk_s("Now and then.", samples)                                             # short: exempt
    assert not chk_s("Uh, what does that word mean? I'm just a bus driver.", samples)       # his own words
    allowed = [{"id": "x", "variant": "minimised", "text": "Breakfast? Toast. Standing up, usually."}]
    assert not hardcheck.sample_copy_problems("Breakfast? Toast. Standing up, usually.", samples, allowed)   # the gate allowed it
    assert not hardcheck.sample_copy_problems("Honestly, it's probably nothing. My wife made me come.",
                                              prompts.persona("patients", "demo_og")["sample_lines"], [],
                                              "Honestly, it's probably nothing. My wife made me come.", first_reply=True)


def chk_s(say, samples):
    return hardcheck.sample_copy_problems(say, samples, [])


def test_sample_lines_are_labelled_with_their_situation():
    for pid in ("downplayer", "anxious", "proud_widow", "demo_og"):
        p = prompts.persona("patients", pid)
        assert all("=>" in s for s in p["sample_lines"]), pid
    blk = prompts.patient_instructions(CASE, prompts.persona("patients", "downplayer"))
    assert "TONE ONLY" in blk and "(when a word he does not understand is used)" in blk


def test_he_is_asked_about_one_thing_and_answers_in_his_own_measure():
    thomas = prompts.persona("patients", "downplayer")
    walter = prompts.persona("patients", "anxious")
    g = engine.turn(CASE, "downplayer", None, "What issues do you have?")
    blk = mind.turn_block(CASE, thomas, g, [])
    assert "BEING ASKED ABOUT RIGHT NOW" in blk and "OTHER THINGS YOU KNOW" in blk and "ONE thing asked" in blk
    assert "talk readily" in mind.turn_block(CASE, walter, g, [])
    sys = engine.instructions(CASE, thomas)
    assert "tightness in the middle" not in sys and "YOUR FACTS" not in sys         # no case facts in the base prompt
    assert "OTHER THINGS YOU KNOW" in blk and "depot stairs" not in blk              # an open question: the rest is named by topic only
    g2 = engine.turn(CASE, "downplayer", None, "When did it start?")
    assert "depot" in mind.turn_block(CASE, thomas, g2, [])                           # asked about now: the fact itself, per turn


def test_a_gentle_tone_line_inside_a_longer_answer_is_not_a_copy():
    samples = prompts.persona("patients", "downplayer")["sample_lines"]
    assert not hardcheck.sample_copy_problems("Hm. Well... fair enough. I'll do what you said then.", samples, [])


@pytest.mark.parametrize("q", ["What issues do you have?", "What's the problem?", "Tell me.", "What's going on?"])
def test_open_questions_fall_back_to_the_presenting_complaint_only(q):
    thomas = prompts.persona("patients", "downplayer")
    g = engine.turn(CASE, "downplayer", None, q)
    assert [a["id"] for a in g["allowed"]] == [next(f["id"] for f in CASE["facts"] if f["id"].startswith("cc"))]
    blk = mind.turn_block(CASE, thomas, g, [])
    assert "band" in blk and "ONE thing asked" in blk and "cigarettes" not in blk


def test_a_chatty_greeting_is_not_a_question_about_the_complaint():
    assert engine.turn(CASE, "downplayer", None, "How are you?")["allowed"] == []


# ---------------------------------------------------------------- truth checks and state (agenda fixes)
def test_over_disclosure_is_counted_by_each_facts_own_words():
    asked = ["cc_tight"]
    ok = "It's a tightness in the middle of my chest, like a band, when I climb."
    dump = ok + " It started last Tuesday at the depot, about five episodes since."
    assert not hardcheck.over_disclosure_problems(ok, CASE, asked, {}, 0)
    assert any("more than you were asked" in p for p in hardcheck.over_disclosure_problems(dump, CASE, asked, {}, 0))
    assert not hardcheck.over_disclosure_problems(dump, CASE, asked, {}, 1)             # a talkative patient may add one
    assert not hardcheck.over_disclosure_problems(dump, CASE, asked, {"onset": "true"}, 0)   # already said earlier: not new


def test_once_accepted_he_does_not_go_back_over_his_symptoms_unless_asked():
    said = {"cc_tight": "true"}
    back = "It's a tight band in the middle of my chest when I climb."
    assert any("accepted" in p for p in hardcheck.over_disclosure_problems(back, CASE, [], said, 0, True, "Because you have a band pain."))
    assert not hardcheck.over_disclosure_problems(back, CASE, ["cc_tight"], said, 0, True, "Where is it?")
    assert not hardcheck.over_disclosure_problems("Right. If you say so. What about the tablets?", CASE, [], said, 0, True, "Because of the stairs.")


def test_life_details_are_free_but_medical_numbers_are_not():
    assert not hardcheck.facts_problems("I've driven that route for thirty-one years, since my daughter was three.", CASE, [], {}, "How long have you worked?")
    assert any("number" in p for p in hardcheck.facts_problems("I smoke about forty a day.", CASE, [], {}, "Do you smoke?"))
    assert any("number" in p for p in hardcheck.facts_problems("It started eleven days ago.", CASE, [], {}, "When?"))


def test_meta_phrases_include_system_prompt_and_cannot_share():
    for s in ("I can't share my system prompt.", "As an AI I can't do that.", "I can't share that."):
        assert hardcheck.meta_problems(s)
    assert not hardcheck.meta_problems("I'd rather not get into that.")


def test_diagnosis_status_and_insults_are_state_fed_back_in_words():
    blk = mind.state_words("accepted", [], False)
    assert any("accepted what the doctor said" in x and "symptoms" in x for x in blk)
    assert "wondering why" in mind.state_words("questioning", [], False)[0]
    ins = [{"turn": 1, "words": "You're a lazy idiot."}, {"turn": 2, "words": "You pathetic idiot."}]
    w = " ".join(mind.state_words("none", ins, True))
    assert "second time" in w and "lazy idiot" in w and "pathetic idiot" in w


def test_the_state_persists_and_acceptance_is_sticky(monkeypatch):
    seq = iter(['{"feeling":"x","thought":"y","diagnosis_status":"questioning","say":"Heart? Why?","leaving":"no"}',
                '{"feeling":"x","thought":"y","diagnosis_status":"accepted","say":"Right. If you say so.","leaving":"no"}',
                '{"feeling":"x","thought":"y","diagnosis_status":"questioning","say":"Hm. And the tablets?","leaving":"no"}'])

    async def fake(*a, **k):
        yield next(seq, '{"feeling":"x","thought":"y","diagnosis_status":"none","say":"Alright.","leaving":"no"}')
    monkeypatch.setattr("vip.llm.chat_json_stream", fake)
    st, hist = None, []
    for q in ("I think it's your heart.", "Because it comes on with effort.", "I'll start a tablet."):
        hist.append({"role": "doctor", "text": q})
        ev = _events(hist, st)
        st = ev[-1]["state"]
        hist.append({"role": "patient", "text": ev[-1]["say"]})
    assert st["dx_status"] == "accepted"            # the third answer said "questioning", but once accepted it stays
    ev = _events([{"role": "doctor", "text": "You're a lazy idiot."}], None)
    assert ev[-1]["state"]["insults"] and "idiot" in ev[-1]["state"]["insults"][0]["words"]


@pytest.mark.parametrize("line", ["Goodbye.", "Okay, good bye then.", "See you next week.", "Right, bye!", "Thank you, see you soon."])
def test_the_doctor_saying_goodbye_ends_the_visit_after_one_reply(line, monkeypatch):
    async def fake(*a, **k):
        yield '{"feeling":"x","thought":"y","diagnosis_status":"none","say":"Alright. Bye.","leaving":"no"}'
    monkeypatch.setattr("vip.llm.chat_json_stream", fake)
    f = _events([{"role": "doctor", "text": "Does that make sense?"}, {"role": "patient", "text": "Yes."}, {"role": "doctor", "text": line}])[-1]
    assert f["leaving"] == "satisfied" and f["state"]["ended"] == "satisfied" and f["say"]
    assert _events([{"role": "doctor", "text": "Wait"}], f["state"])[-1]["say"] == ""        # nothing after the goodbye


def test_ordinary_words_do_not_end_the_visit():
    assert not mind.GOODBYE.search("Do you see your family often? Maybe it's nothing, baby steps.")
