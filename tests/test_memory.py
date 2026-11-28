import json
import re

import pytest

from vip import memory, prompts

PERSONAS = ("downplayer", "anxious")


def mem(pid):
    return memory.PatientMemory(*memory.load("chest_pain", pid))


def test_variants_come_only_from_the_case():
    for pid in PERSONAS:
        case, _, init = memory.load("chest_pain", pid)
        facts = {f["id"]: f for f in case["facts"]}
        for fid, v in init["variants"].items():
            assert v["truthful"] == facts[fid]["value"]
            if "downplayed" in v:
                assert v["downplayed"] == facts[fid]["minimised"]
            if "fuzzy" in v:  # fuzzy blurs: no digits, number words, drug names or doses
                assert not re.search(r"\d|\b(one|two|three|four|five|six|half|ramipril|ibuprofen|mg)\b", v["fuzzy"], re.I)


def test_instructions_hold_no_case_facts():
    for pid in PERSONAS:
        case, spec, init = memory.load("chest_pain", pid)
        text = prompts.persona_realtime_instructions(spec, init).lower()
        for word in ("ramipril", "cigarette", "cholesterol", "licence", "pulled", "tuesday", "father"):   # the complaint itself ("tight", "chest") IS in the base instructions on purpose   # "heart" is allowed: the anxious reaction to a benign explanation is "could it still be my heart?"
            assert word not in text
        assert "training simulation" in text and "let's keep this respectful" in text   # frame and named bans


def test_downplayer_minimises_then_tells_the_truth():
    m = mem("downplayer")
    assert m.ask("Do you smoke?")["say"][0]["variant"] == "downplayed"
    assert m.ask("Do you smoke?")["say"][0]["variant"] == "truthful"


def test_deepest_facts_need_rapport_and_a_follow_up():
    m = mem("downplayer")
    m.ask("What's the issue?")
    q = "Any family history of heart problems?"
    assert m.ask(q)["withheld"] == ["family_hx"]                      # first touch: never
    assert m.ask(q)["withheld"] == ["family_hx"]                      # follow-up but rapport 0: still no
    m.ask("Take your time, that sounds difficult.")
    assert m.ask(q)["say"][0]["id"] == "family_hx"                    # rapport and a follow-up
    b = mem("anxious")                                                # threshold 0, but still a follow-up
    b.ask("What's the issue?")
    assert b.ask(q)["withheld"] == ["family_hx"] and b.ask(q)["say"][0]["id"] == "family_hx"


def test_ice_concern_needs_a_second_touch():
    b = mem("anxious")
    b.ask("What's the issue?")
    first = b.ask("What do you think is going on?")["say"][0]["text"].lower()
    assert "afraid" not in first and "heart" not in first and "licence" not in first
    assert "afraid" in b.ask("Is there anything else on your mind?")["say"][0]["text"]
    a = mem("downplayer")
    a.ask("What's the issue?")
    a.ask("What do you think is going on?")
    assert "worried" not in a.ask("Is there anything else on your mind?")["say"][0]["text"]  # rapport 0


def test_rushed_doctor_lowers_rapport_and_jargon_gets_no_facts():
    m = mem("downplayer")
    assert m.ask("Okay. Next question. Medication?")["manner"] == "rushed" and m.rapport == -1
    r = m.ask("Any history of myocardial ischaemia in the family?")
    assert r["jargon"] and not r["say"] and r["topic"] == "family_hx"   # still routed to the right fact


def test_a_miss_is_not_ignorance():
    m = mem("anxious")
    speak(m, m.ask("What's the issue?"))
    r = m.ask("Do you play the piano?")
    g = r["guidance"].lower()
    assert r["unknown"] and "never claim not to know your own symptoms" in g and "already_said" in g
    assert [x["id"] for x in r["already_said"]] if "already_said" in r else True
    m.mark_spoken("It's this tight feeling in the middle of my chest, like a band squeezing, on the depot stairs. It started last week sometime.")
    out = json.loads(m.tool_output("Do you play the piano?"))
    assert {x["id"] for x in out["already_said"]} == {"cc_tight", "onset"}     # the whole picture rides along


def test_follow_ups_about_what_was_said_route_to_it():
    m = mem("downplayer")
    speak(m, m.ask("What's the issue?"))
    for q in ("Is it the right side or the left side?", "Where exactly do you feel it?", "What does it feel like?"):
        r = speak(m, m.ask(q))
        assert r["say"][0]["id"] == "cc_tight" and r["say"][0]["repeat"]      # same fact, consistent with before
    assert m.ask("What symptoms do you have? Any other issues?")["say"][0]["id"] == "breathless"
    assert m.ask("Anything else going on?")["say"][0]["id"] == "radiation"


def test_memory_endpoint():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from vip.server import app
    c = TestClient(app)
    s = c.post("/api/realtime/session", json={"patient": "anxious"}).json()
    out = c.post("/api/patient/memory", json={"session_id": s["session_id"], "question": "Do you smoke?"}).json()
    assert "smoking" in [x["id"] for x in json.loads(out["output"])["say"]]
    assert c.post("/api/patient/memory", json={"session_id": "x", "question": "hi"}).status_code == 404


def test_pwp_levels_agree_with_trait_vector_and_behaviour():
    """PWP: for H and C a higher level = lower trait. Low H -> lifestyle downplayed; low C -> details fuzzy."""
    for pid in PERSONAS:
        _, _, init = memory.load("chest_pain", pid)
        for axis in ("H", "C"):
            assert (init["hexaco"][axis] >= 2) == (init["hexaco_unit"][axis] < 0.5), (pid, axis)
    a, b = mem("downplayer"), mem("anxious")
    assert a.ask("Do you smoke?")["say"][0]["variant"] == "downplayed"    # low H
    assert b.ask("Do you smoke?")["say"][0]["variant"] == "truthful"      # high H
    assert a.ask("When did it start?")["say"][0]["variant"] == "truthful"  # high C: exact recall
    assert b.ask("When did it start?")["say"][0]["variant"] == "fuzzy"     # low C
    assert memory.load("chest_pain", "downplayer")[2]["hexaco_unit"]["H"] < memory.load("chest_pain", "anxious")[2]["hexaco_unit"]["H"]


def test_case_is_name_free():
    case_text = json.dumps(memory.load("chest_pain", "anxious")[0]).lower()
    names = {"thomas", "berger", "anna", "walter", "brandt", "gisela"}   # every persona's name and partner
    for pid in PERSONAS:
        ident = memory.load("chest_pain", pid)[1]["identity"]
        assert any(n in (ident["name"] + ident["family"]).lower() for n in names)  # the list stays in sync
    assert not [n for n in names if re.search(rf"\b{n}\b", case_text)]


def test_insults_escalate_to_walking_out_and_apology_only_partly_helps():
    m = mem("downplayer")
    t = lambda q, tone: m.ask(q, tone=tone)
    assert t("Are you sure you have a wife?", "absurd")["mood"] == "confused"
    assert t("I don't think you have a wife.", "absurd")["mood"] == "irritated"
    assert t("You pathetic idiot.", "insult")["mood"] == "angry"
    assert t("Sorry, that was out of line.", "apology")["mood"] == "irritated"
    r = t("Do you smoke?", "neutral")                                  # still cold: minimal answer only
    assert [x["variant"] for x in r["say"]] == ["downplayed"]
    r = t("You useless idiot.", "insult")
    assert r["left"] and m.left and r["exit_line"] and t("Hello?", "neutral")["left"]


def test_anger_decays_slowly_and_angry_withholds_new_facts():
    m = mem("anxious")
    m.ask("You idiot.", tone="insult")
    r = m.ask("Do you smoke?", tone="neutral")
    assert r["withheld"] == ["smoking"] and not r["say"]               # angry: nothing new
    for _ in range(3):
        m.ask("Hello.", tone="neutral")
    assert m.mood_name == "irritated"                                  # one step per three calm turns


def test_unclear_input_gets_no_symptom():
    for text in ("왜?", "mmmf grrr"):
        tone = memory.heuristic_tone(text)
        if text == "왜?":
            assert tone == "unclear"
    r = mem("downplayer").ask("왜?")
    assert r["unclear"] and not r["say"]


OPENERS = ["What's the issue?", "Tell me what the issue is.", "What is the problem?", "What's wrong?", "What brings you in?",
           "Why are you here today?", "How can I help you?", "Tell me what's going on.", "Why did your wife make you come?",
           "Take your time, I'm here for you."]


@pytest.mark.parametrize("pid", PERSONAS)
@pytest.mark.parametrize("q", OPENERS)
def test_any_opener_gets_the_presenting_complaint(pid, q):
    r = mem(pid).ask(q, tone=memory.heuristic_tone(q))
    assert r["say"] and r["say"][0]["id"] == "cc_tight", r


def test_complaint_is_tier_zero_never_blocked():
    m = mem("downplayer")
    m.ask("You idiot.", tone="insult")                      # angry, rapport -2, cold
    r = m.ask("What's the issue?")
    assert r["say"][0]["id"] == "cc_tight" and r["say"][0]["variant"] == "downplayed"


def test_downplayer_minimises_complaint_anxious_volunteers_more():
    assert mem("downplayer").ask("What's the issue?")["say"][0]["variant"] == "downplayed"
    ids = [x["id"] for x in mem("anxious").ask("What's the issue?")["say"]]
    assert ids == ["cc_tight", "onset"]
    assert mem("anxious").ask("Do you smoke?")["say"][0]["id"] == "cc_tight"   # even unasked, at the first turn


def test_absence_phrases_rotate_and_a_repeat_engages():
    m = mem("anxious")
    m.ask("What's the issue?")
    guides = [m.ask(q)["guidance"] for q in ("Do you play chess?", "Any pets?", "Do you like jazz?")]
    phrases = [g.split("e.g. '")[1].split("'")[0] for g in guides]
    assert len(set(phrases)) == 3
    assert "asked this again" in m.ask("Do you like jazz?")["guidance"]


BLUNT = json.load(open(__import__("pathlib").Path(__file__).parent / "blunt_lines.json"))


@pytest.mark.parametrize("pid", PERSONAS)
def test_blunt_or_friendly_lines_are_never_hostile(pid):
    for line in BLUNT:                                  # 20 blunt-but-legit lines: zero false positives
        m = mem(pid)
        assert memory.heuristic_tone(line) not in ("insult", "absurd", "apology"), line
        r = m.ask(line, tone=memory.heuristic_tone(line))
        assert m.mood_name == "calm" and not m.left and r["rapport_band"] == "baseline", line


def test_brother_is_not_an_insult_and_real_insults_still_are():
    assert memory.heuristic_tone("Brother.") == "blunt"
    for line in ("You idiot.", "Are you sure you're not just lazy?", "Just fuck off.", "You pathetic coward."):
        assert memory.heuristic_tone(line) == "insult", line


@pytest.mark.parametrize("pid", PERSONAS)
def test_two_profanities_walk_both_personas_out(pid):
    m = mem(pid)
    m.ask("What's the issue?")
    assert m.ask("So just fuck off.", tone=memory.heuristic_tone("So just fuck off."))["mood"] == "angry"
    r = m.ask("Fucker, answer me.", tone=memory.heuristic_tone("Fucker, answer me."))
    assert r["left"] and r["exit_line"] == m.spec["exit_line"]


def test_new_session_and_patient_switch_start_fresh():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from vip.server import MEMORY, app
    c = TestClient(app)
    a = c.post("/api/realtime/session", json={"patient": "downplayer"}).json()["session_id"]
    ask = lambda sid, q: c.post("/api/patient/memory", json={"session_id": sid, "question": q}).json()
    ask(a, "You idiot."); out = ask(a, "You useless idiot.")
    assert out["left"]
    b = c.post("/api/realtime/session", json={"patient": "anxious"}).json()["session_id"]
    fresh = MEMORY[b]
    assert (fresh.mood, fresh.rapport, fresh.left, fresh.disclosed, fresh.turn) == (0, 0, False, set(), 0)
    assert a not in MEMORY and c.post("/api/patient/memory", json={"session_id": a, "question": "hi"}).status_code == 404
    assert json.loads(ask(b, "What's the issue?")["output"])["say"][0]["id"] == "cc_tight"


def test_backchannels_and_foreign_noise_touch_nothing():
    m = mem("anxious")
    m.ask("What's the issue?")
    before = (m.mood, m.rapport, dict(m.touched), set(m.disclosed), m.unknowns)
    for line in ("yeah", "Mm.", "okay", "Hey, wait.", "예.", "Hej.", "ওয়েট, হে"):
        r = m.ask(line, tone=memory.heuristic_tone(line))
        assert (r.get("backchannel") or r.get("unclear")) and not r["say"], line
    assert (m.mood, m.rapport, dict(m.touched), set(m.disclosed), m.unknowns) == before   # nothing reset, nothing insulted
    assert memory.heuristic_tone("yeah") == "backchannel" and memory.heuristic_tone("ওয়েট, হে") == "unclear"


def test_interrupted_opening_is_not_repeated():
    """Interrupt mid-opening: the first patient transcript spends the opening line for good."""
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from vip.server import MEMORY, app
    c = TestClient(app)
    for pid in PERSONAS:
        sid = c.post("/api/realtime/session", json={"patient": pid}).json()["session_id"]
        spec = MEMORY[sid].spec
        assert spec["opening_line"] in prompts.persona_realtime_instructions(spec, MEMORY[sid].init)
        first = c.post("/api/patient/said", json={"session_id": sid, "text": spec["opening_line"][:28]}).json()
        assert "already said your opening line" in first["instructions"] and spec["opening_line"] not in first["instructions"]
        again = c.post("/api/patient/said", json={"session_id": sid, "text": spec["opening_line"][:28]}).json()
        assert "instructions" not in again                       # only the first utterance flips it
        full = c.post("/api/patient/said", json={"session_id": sid, "text": spec["opening_line"]}).json()
        assert full["repeat"] is False or len(spec["opening_line"]) > 28   # a verbatim re-say of a whole line is flagged
        dup = c.post("/api/patient/said", json={"session_id": sid, "text": spec["opening_line"]}).json()
        assert dup["repeat"] is True
        # later instruction pushes (mood or rapport changes) keep the opening spent
        out = c.post("/api/patient/memory", json={"session_id": sid, "question": "You idiot."}).json()
        assert spec["opening_line"] not in out["instructions"]


def test_transcription_is_english_with_context():
    from vip.realtime_config import TUNING
    t = TUNING["transcription"]
    assert t["language"] == "en" and "consultation" in t["prompt"]


def test_hard_stop_controller_runs_in_node():
    import shutil, subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node not installed")
    r = subprocess.run([node, str(__import__("pathlib").Path(__file__).parent / "exit_controller.test.js")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_the_model_cannot_end_the_consultation_only_the_server_can():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    import vip.server as server
    c = TestClient(server.app)
    assert not hasattr(server, "LEAVE_TOOL") and server.MEMORY_TOOL["name"] == "ask_patient_memory"
    sid = c.post("/api/realtime/session", json={"patient": "anxious"}).json()["session_id"]
    assert c.post("/api/patient/left", json={"session_id": sid, "text": "fed up"}).status_code in (404, 405)   # no way to leave by request
    ask = lambda q: c.post("/api/patient/memory", json={"session_id": sid, "question": q}).json()
    first = ask("You pathetic idiot.")
    assert first["mood"] == "angry" and not first["left"] and "warn him once" in json.loads(first["output"])["guidance"]   # warning, no exit
    second = ask("You useless idiot.")
    assert second["left"] and json.loads(second["output"])["exit_line"]                                      # the machine ends it


REPEATS = ["I didn't hear you, can you repeat it?", "Sorry, could you say that again?",
           "I didn't listen to what you told in the beginning. Can you repeat it?", "What did you say?", "Pardon?"]


@pytest.mark.parametrize("pid", PERSONAS)
def test_repeat_requests_restate_content_never_refuse(pid):
    m = mem(pid)
    m.ask("What's the issue?"); m.ask("When did it start?")
    for line in REPEATS:
        assert memory.heuristic_tone(line) == "repeat", line
        r = m.ask(line, tone=memory.heuristic_tone(line))
        assert r["repeat_request"] and r["restate"] and not r["say"], line
        assert "never refuse" in r["guidance"].lower() and "DIFFERENT" in r["guidance"]
    first = m.ask(REPEATS[2], tone="repeat")["restate"]
    assert [x["id"] for x in first][0] == "cc_tight"                # "from the beginning" restates the earliest facts
    assert mem(pid).ask(REPEATS[0], tone="repeat")["say"][0]["id"] == "cc_tight"   # nothing said yet: say why you came


def test_friendly_address_variants_pass_the_whitelist():
    for line in ("Brother.", "Bro.", "Mate.", "Man.", "Buddy.", "My friend, I need to know.", "Brother, come on."):
        assert memory.heuristic_tone(line) == "blunt", line
        r = mem("downplayer").ask(line, tone=memory.heuristic_tone(line))
        if len(line.split()) <= 4:
            assert "not an insult" in r["guidance"] and "Never take offence" in r["guidance"], line
        assert mem("downplayer").mood_name == "calm"


def test_instructions_ban_meta_words_and_overused_sorry_what():
    for pid in PERSONAS:
        _, spec, init = memory.load("chest_pain", pid)
        t = prompts.persona_realtime_instructions(spec, init)
        assert '"session"' in t and "end_consultation" not in t and "only for speech in another language" in t
        assert "never end the consultation yourself" in t
        assert "What did you just call me" not in t


EXPLAINS = {
    "Maybe it's because you sit for so long, that would be the issue.": "explanation_benign",
    "It could actually be your heart.": "explanation_concerning",
    "Don't worry, I'm sure it's nothing serious.": "reassurance",
    "Right, we'll do an ECG and some blood tests.": "instruction",
    "So just to check: it started last Friday on the depot stairs, about five times since. Is that right?": "summary",
}


@pytest.mark.parametrize("pid", PERSONAS)
@pytest.mark.parametrize("line,key", list(EXPLAINS.items()))
def test_doctor_statements_get_a_reaction_not_the_fact_tool(pid, line, key):
    m = mem(pid)
    m.ask("What's the issue?"); m.ask("When did it start?")
    before = set(m.disclosed)
    r = m.ask(line, tone=memory.heuristic_tone(line))
    assert r["statement"] == key.split("_")[0] and not r["say"] and set(m.disclosed) == before
    assert r["reaction"] == m.spec["reactions"][key]
    assert "Do NOT restate your complaint" in r["guidance"]
    if key == "summary":
        assert {x["id"] for x in r["check_against"]} == {"cc_tight", "onset"}


def test_questions_still_reach_the_fact_tool_and_personas_react_differently():
    assert memory.utterance_kind("Do you smoke?") == "question" and memory.utterance_kind("Tell me about the pain.") == "question"
    assert memory.utterance_kind("Any family history? Take your time.") == "question"
    a, b = mem("downplayer"), mem("anxious")
    for m in (a, b): m.ask("What's the issue?")
    line = "Maybe it's because you sit for so long."
    ra, rb = a.ask(line), b.ask(line)
    assert "So it's nothing" in ra["reaction"] and "could it still be my heart" in rb["reaction"]


def test_like_i_said_is_allowed_once_per_session():
    m = mem("downplayer")
    speak(m, m.ask("What's the issue?"))
    outs = []
    for _ in range(3):
        o = json.loads(m.tool_output("Where exactly do you feel it?")); outs.append(o)
        m.mark_spoken(" ".join(x["text"] for x in o["say"]))
    assert [o["like_i_said_allowed"] for o in outs] == [True, False, False]


def test_like_i_said_only_for_content_the_patient_actually_spoke():
    m = mem("downplayer")
    m.ask("What's the issue?")                                   # released to the model, but the patient never said it (interrupted)
    r = m.ask("Where exactly do you feel it?")
    assert r["say"][0]["repeat"] is False
    assert json.loads(m.tool_output("Where exactly do you feel it?"))["like_i_said_allowed"] is False
    m.mark_spoken("A bit of tightness in the chest. Nothing much.")   # now it has been spoken
    assert m.ask("Where exactly do you feel it?")["say"][0]["repeat"] is True
    assert "cc_tight" in {x["id"] for x in json.loads(m.tool_output("Do you smoke?"))["already_said"]}


def test_direct_empathetic_ice_question_is_legitimate_elicitation():
    q = "You're worried it's your heart, aren't you?"
    b = mem("anxious"); b.ask("What's the issue?")
    r = b.ask(q)
    text = r["say"][0]["text"].lower()
    assert r["say"][0]["id"] == "ice" and "afraid" in text and "father" not in text and "dad" not in text   # confirms, no family history
    assert b.ask("Any family history of heart problems?")["withheld"] == ["family_hx"]                      # the medical content stays gated
    a = mem("downplayer"); a.ask("What's the issue?")
    r = a.ask(q)
    assert r.get("ice_denied") and "worried" not in r["say"][0]["text"].lower() and "Do not confirm" in r["guidance"]
    a.ask("Take your time, that sounds difficult.")                                                          # rapport 1
    r = a.ask(q)
    assert not r.get("ice_denied") and "worried" in r["say"][0]["text"].lower()
    assert "father" not in r["say"][0]["text"].lower()


def speak(m, r):
    """What the browser does: report the patient's finished utterance. Here: he says exactly what was released."""
    for x in r.get("say", []): m.mark_spoken(x["text"])
    return r


def test_server_hook_decides_the_walk_out_without_any_tool_call():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    import vip.server as server
    c = TestClient(server.app)
    for pid in PERSONAS:
        sid = c.post("/api/realtime/session", json={"patient": pid}).json()["session_id"]
        heard = lambda txt: c.post("/api/patient/heard", json={"session_id": sid, "text": txt}).json()
        a = heard("You pathetic idiot.")                                  # no memory-tool call at all
        assert a["mood"] == "angry" and not a["left"] and "instructions" in a          # mood pushed to the session at once
        assert heard("Sorry, that was out of line.")["mood"] == "irritated"
        b = heard("You useless idiot.")
        assert b["left"] and b["mood"] == "left" and b["exit_line"] == server.MEMORY[sid].spec["exit_line"]


def test_the_tool_no_longer_reapplies_mood_when_the_hook_is_active():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    import vip.server as server
    c = TestClient(server.app)
    sid = c.post("/api/realtime/session", json={"patient": "downplayer"}).json()["session_id"]
    c.post("/api/patient/heard", json={"session_id": sid, "text": "You pathetic idiot."})
    out = c.post("/api/patient/memory", json={"session_id": sid, "question": "You pathetic idiot."}).json()   # the model also calls the tool
    assert out["mood"] == "angry" and not out["left"]                      # still one insult, not two


def test_untooled_medical_answers_are_logged():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    import vip.server as server
    c = TestClient(server.app)
    sid = c.post("/api/realtime/session", json={"patient": "downplayer"}).json()["session_id"]
    c.post("/api/patient/heard", json={"session_id": sid, "text": "Do you smoke?"})
    c.post("/api/patient/said", json={"session_id": sid, "text": "Now and then."})      # answered with no tool call
    assert server.MEMORY[sid].untooled and server.MEMORY[sid].untooled[0]["question"] == "Do you smoke?"
    c.post("/api/patient/heard", json={"session_id": sid, "text": "Do you drink alcohol?"})
    c.post("/api/patient/memory", json={"session_id": sid, "question": "Do you drink alcohol?"})   # tooled
    c.post("/api/patient/said", json={"session_id": sid, "text": "Two or three beers."})
    assert len(server.MEMORY[sid].untooled) == 1


@pytest.mark.parametrize("pid", PERSONAS)
@pytest.mark.parametrize("q", ["Is it the right side or the left side?", "Where exactly do you feel it?", "What's the issue?"])
def test_every_complaint_variant_states_the_location(pid, q):
    r = mem(pid).ask(q)
    assert r["say"][0]["id"] == "cc_tight" and "middle" in r["say"][0]["text"].lower()


def test_broad_symptom_question_gets_one_minimised_symptom_and_no_negatives():
    for pid in PERSONAS:
        m = mem(pid); m.ask("What's the issue?")
        r = m.ask("Any other symptoms? Any other issues?")
        assert [x["id"] for x in r["say"]] == ["breathless"] and "ONE symptom" in r["guidance"]
        text = r["say"][0]["text"].lower()
        assert not any(w in text for w in ("sweat", "nausea", "faint")), text      # no checklist negatives volunteered


def test_negatives_only_for_the_specific_symptom_asked_with_a_plain_no():
    m = mem("downplayer"); m.ask("What's the issue?")
    r = m.ask("Any sweating?")
    assert r["say"][0]["id"] == "assoc_negatives" and r["say"][0]["negative"] and "plain 'No.'" in r["negative_rule"]
    assert "Never list the others" in r["negative_rule"]


HYPOTHESES = ["Maybe it's just from sitting all day?", "Could it be because you sit so much?", "Is it just stress?", "Is it because you're tired?",
              "Perhaps it's the long shifts.", "What if it's just a pulled muscle?"]


@pytest.mark.parametrize("pid", PERSONAS)
@pytest.mark.parametrize("line", HYPOTHESES)
def test_hypotheses_even_phrased_as_questions_take_the_statement_path(pid, line):
    assert memory.utterance_kind(line) == "explanation", line
    m = mem(pid); m.ask("What's the issue?")
    r = m.ask(line, tone=memory.heuristic_tone(line))
    assert r["statement"] == "explanation" and not r["say"]
    assert r["reaction"] == m.spec["reactions"]["explanation_benign"]
    assert utter_ok(r)


def utter_ok(r): return "Do NOT restate your complaint" in r["guidance"]


def test_real_side_question_is_still_a_question_not_a_hypothesis():
    assert memory.utterance_kind("Is it the right side or the left side?") == "question"
    assert memory.utterance_kind("Is it worse when you climb the stairs?") == "question"


def test_instructions_carry_the_reactions_to_explanations_even_without_a_tool_call():
    for pid in PERSONAS:
        _, spec, init = memory.load("chest_pain", pid)
        t = prompts.persona_realtime_instructions(spec, init)
        assert spec["reactions"]["explanation_benign"] in t and "harmless explanation" in t
        assert "call it when the doctor offers an explanation" in t.lower().replace("also c", "c") or "Also call it when the doctor offers an explanation" in t


def test_assistant_phrases_are_logged_as_critical_and_exit_audio_is_offered():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    import vip.server as server
    c = TestClient(server.app)
    s = c.post("/api/realtime/session", json={"patient": "downplayer"}).json()
    assert s["exit_line"] == "Right. I'm not doing this. I'll find another doctor."
    assert "exit_audio" in s                                           # URL when the pre-generated clip exists, else None
    for bad in ("Let's keep this conversation respectful. I'm here to help.", "How can I help you today?"):
        out = c.post("/api/patient/said", json={"session_id": s["session_id"], "text": bad}).json()
        assert out.get("critical"), bad
    assert len(server.MEMORY[s["session_id"]].critical) == 2
    assert not c.post("/api/patient/said", json={"session_id": s["session_id"], "text": "Bit of tightness, that's all."}).json().get("critical")


@pytest.mark.parametrize("pid", PERSONAS)
def test_presenting_complaint_is_in_the_base_instructions_and_matches_the_first_tool_answer(pid):
    case, spec, init = memory.load("chest_pain", pid)
    t = prompts.persona_realtime_instructions(spec, init)
    assert spec["complaint"] in t and "middle of the chest" in t
    assert "ONLY health problem you know about" in t and "Your back is not why you are here" in t
    assert mem(pid).ask("What's the issue?")["say"][0]["text"] == spec["complaint"]     # one source of truth, never contradicts the tool
    for band in ("tense", "open"):                                                       # every rebuilt instruction set keeps it
        for mood in ("calm", "angry"):
            assert spec["complaint"] in prompts.persona_realtime_instructions(spec, init, band, mood, True)


@pytest.mark.parametrize("pid", PERSONAS)
@pytest.mark.parametrize("q", ["What's the issue, though?", "Any pain?", "Do you have any pain somewhere?", "Where?"])
def test_openers_and_one_word_follow_ups_reach_the_chest_complaint(pid, q):
    m = mem(pid)
    r = m.ask(q, tone=memory.heuristic_tone(q))
    assert r["say"] and r["say"][0]["id"] == "cc_tight" and "middle of the chest" in r["say"][0]["text"]
    r2 = m.ask("Where?")                                    # a follow-up after the complaint was said
    assert r2["say"][0]["id"] == "cc_tight" and "middle of the chest" in r2["say"][0]["text"]


def test_other_meds_cannot_be_read_as_a_complaint():
    case = memory.load("chest_pain", "downplayer")[0]
    f = next(x for x in case["facts"] if x["id"] == "other_meds")
    assert "old back niggle" in f["value"] and "not why he is here" in f["value"]


def test_anything_else_is_a_banned_patient_phrase():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    import vip.server as server
    c = TestClient(server.app)
    sid = c.post("/api/realtime/session", json={"patient": "downplayer"}).json()["session_id"]
    for bad in ("Sure. Anything else?", "Is there anything else?", "Sure, anything else"):
        assert c.post("/api/patient/said", json={"session_id": sid, "text": bad}).json().get("critical"), bad
    assert not c.post("/api/patient/said", json={"session_id": sid, "text": "No, that's it. Nothing else."}).json().get("critical")
    for pid in PERSONAS:
        _, spec, init = memory.load("chest_pain", pid)
        assert '"anything else?"' in prompts.persona_realtime_instructions(spec, init)
