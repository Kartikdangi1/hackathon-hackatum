"""Voice-profile layer: distinct stable voices per patient, small per-reply variation, offline."""

import copy
import random

from fastapi.testclient import TestClient

import json

from vip import delivery, llm, prompts, voices
from vip.server import app

GRAN = {"id": "gran", "age": 76, "gender": "female", "vector": {"anxiety": 0.4, "openness": 0.7}}
LAD = {"id": "lad", "age": 26, "gender": "male", "vector": {"anxiety": 0.7, "openness": 0.4}}


def shipped():
    return copy.deepcopy(prompts.personas()["patients"][:2])


def test_catalog_has_only_api_voices():
    assert set(voices.catalog()["voices"]) == {"alloy", "ash", "ballad", "cedar", "coral", "echo",
                                               "marin", "sage", "shimmer", "verse"}


def test_existing_patients_keep_voice_and_differ():
    dry, anx = voices.profile("downplayer"), voices.profile("anxious")
    assert (dry["voice"], anx["voice"]) == ("ash", "verse")
    assert dry["speed"] < 1.0 < anx["speed"]
    assert dry["identity"] != anx["identity"]


def test_new_patients_get_fitting_distinct_voices_without_moving_old_ones():
    before = voices.build_profiles(shipped(), {"coral", "echo"})
    after = voices.build_profiles(shipped() + [GRAN, LAD], {"coral", "echo"})
    assert all(after[k] == before[k] for k in before)
    assert after["gran"]["voice"] == "sage" and after["gran"]["speed"] < 0.97
    assert "76-year-old woman" in after["gran"]["identity"] and "old voice" in after["gran"]["identity"]
    assert voices.catalog()["voices"][after["lad"]["voice"]]["gender"] == "male"
    assert after["lad"]["speed"] > after["gran"]["speed"]
    assert len({p["voice"] for p in after.values()}) == 4
    assert after["gran"]["tts_instructions"] == after["gran"]["identity"]


def test_many_patients_stay_distinct():
    many = [{"id": f"p{i}", "age": 40, "gender": "male"} for i in range(8)]
    out = voices.build_profiles(many, {"echo"})
    order = [p["voice"] for p in out.values()]
    assert set(order[:4]) == {"ash", "ballad", "cedar", "verse"}  # the doctor's voice comes last,
    assert order[4] == "echo" and len(set(order[:5])) == 5        # but before any repeat
    assert len({(p["voice"], p["speed"], p["identity"]) for p in out.values()}) == 8


def test_hand_settings_win():
    p = {"id": "x", "age": 30, "gender": "female", "voice": "marin", "speed": 1.2,
         "voice_profile": {"accent": "light Bavarian accent"}}
    out = voices.build_profiles([p])["x"]
    assert out["voice"] == "marin" and out["speed"] == 1.2 and "Bavarian" in out["identity"]


def test_hydrate_fills_what_the_server_reads(monkeypatch):
    data = {"patients": shipped() + [copy.deepcopy(GRAN)], "doctors": prompts.personas()["doctors"]}
    monkeypatch.setattr(prompts, "personas", lambda: data)
    voices.hydrate()
    gran = data["patients"][2]
    assert gran["voice"] == "sage" and "76-year-old" in gran["tts_instructions"]
    assert voices.profile("gran")["voice"] == "sage"
    t = delivery.persona_traits("gran")
    assert (t.age, t.voice) == (76, "sage") and t.speed < 0.97


def test_session_config_gets_identity_and_speed():
    p = prompts.persona("patients", "anxious")
    base = f"PROMPT\n- Voice and delivery: {p['tts_instructions']}"
    s = llm.realtime_session_config(base, p["voice"], {"type": "server_vad"}, None)
    assert s["audio"]["output"] == {"voice": "verse", "speed": voices.profile("anxious")["speed"]}
    assert s["instructions"].startswith(base) and "YOUR VOICE" in s["instructions"]
    assert llm.realtime_session_config(base, "verse", {}, None, speed=9)["audio"]["output"]["speed"] == 1.5
    other = llm.realtime_session_config("PROMPT", "verse", {}, None)
    assert other["instructions"] == "PROMPT" and other["audio"]["output"] == {"voice": "verse"}


def test_the_server_route_reaches_the_profile(monkeypatch):
    """Guards the coupling: voices.match needs the server to keep tts_instructions word for word."""
    seen = {}

    async def fake_secret(instructions, voice, vad, noise):
        seen.update(i=instructions, v=voice)
        return {"value": "x", "fake": True}

    monkeypatch.setattr("vip.llm.realtime_secret", fake_secret)
    for pid in ("downplayer", "anxious"):
        for engine in (False, True):
            TestClient(app).post("/api/realtime/session", json={"patient": pid, "engine": engine})
            assert voices.match(seen["i"], seen["v"]) == voices.profile(pid)


def test_tts_style_adds_identity_for_patients_only():
    p, d = prompts.persona("patients", "downplayer"), prompts.persona("doctors", "rushed")
    assert "58-year-old man" in voices.tts_style(p["tts_instructions"], p["voice"])
    assert voices.tts_style(d["tts_instructions"], d["voice"]) == d["tts_instructions"]


def talk(patient, turns, question="When did it start?", seed=3, **start):
    t, s, rng = delivery.persona_traits(patient), delivery.State(**start), random.Random(seed)
    out = []
    for _ in range(turns):
        out.append(delivery.plan_turn(t, s, question, rng=rng))
        s = delivery.State.from_dict(out[-1]["state"])
    return t, out


def test_replies_vary_but_stay_the_same_voice():
    t, plans = talk("downplayer", 40)
    cues = [p["directive"].split("Your voice right now")[1].split(". A")[0] for p in plans]
    assert len(set(cues)) >= 12
    speeds = [p["speed"] for p in plans]
    assert len(set(speeds)) >= 3 and all(abs(x - t.speed) <= 0.07 for x in speeds)
    assert all(abs(a - b) <= 0.07 for a, b in zip(speeds, speeds[1:]))  # drift, not jumps


def test_anxiety_rises_on_worrying_questions_and_settles():
    t, worried = talk("anxious", 6, "Did your father die of a heart attack?")
    assert worried[-1]["voice_levels"]["arousal"] > t.anxiety + 0.1
    after = delivery.plan_turn(t, delivery.State.from_dict(worried[-1]["state"]),
                               "I understand, take your time.")
    assert after["voice_levels"]["arousal"] < worried[-1]["voice_levels"]["arousal"]


def test_fatigue_comes_late_and_earlier_when_old():
    assert voices.fatigue(5, 58) == 0 < voices.fatigue(40, 58) < voices.fatigue(40, 76)
    mean = lambda ps: sum(p["voice_levels"]["energy"] for p in ps) / len(ps)  # noqa: E731
    _, plans = talk("downplayer", 60)
    assert mean(plans[-20:]) < mean(plans[:20]) - 0.2


def test_worry_cue_and_voice_cue_do_not_fight_over_pace():
    _, plans = talk("anxious", 60, "Are you worried about your heart?")
    for p in plans:
        if "you speed up on the worrying part" in p["directive"]:
            assert "usual pace" not in p["directive"] and "words come a little faster" not in p["directive"]


def test_every_api_voice_distinct_across_patients_and_doctor_differs():
    ps = voices.profiles()
    base = {p["id"] for p in json.loads((prompts.DATA / "personas.json").read_text(encoding="utf-8"))["patients"]}
    core = {k: v for k, v in ps.items() if k in base}
    assert len({p["voice"] for p in core.values()}) == len(core)
    # Extra roster patients (vip/roster.py) may reuse a voice, but never with the same accent.
    pairs = [(p["voice"], p.get("identity", "")) for p in ps.values()]
    assert len(set(pairs)) == len(pairs)
    docs = {d["voice"] for d in prompts.personas()["doctors"]}
    assert not docs & {p["voice"] for p in ps.values()}


def test_accents_differ_between_patients():
    ps = voices.profiles()
    assert "Northern English" in ps["downplayer"]["identity"]
    assert "Bavarian" in ps["anxious"]["identity"]


def test_emotion_directive_and_speed():
    t = delivery.persona_traits("anxious")
    plan = delivery.plan_turn(t, delivery.State(emotion="sad"), "How are you?", rng=random.Random(1))
    assert plan["emotion"] == "sad" and "Sad:" in plan["directive"]
    assert plan["speed"] < t.speed
    pain = delivery.plan_turn(t, delivery.State(emotion="in_pain"), "x", rng=random.Random(1))
    assert pain["emotion"] == "pain"


def test_disfluency_scales_with_persona():
    assert voices.disfluency_level(anxiety=0.9, trust=0.3, age=70, arousal=0.8) == "lots"
    assert voices.disfluency_level(anxiety=0.1, trust=0.9, age=30, arousal=0.1) == "light"
