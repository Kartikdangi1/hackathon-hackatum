import os

os.environ["VIP_FAKE"] = "1"

from vip import llm, realtime_config as rc  # noqa: E402


def test_default_profile_is_the_pre_existing_behaviour():
    o = rc.resolve("", {"vad": "server_vad", "silence_ms": 350, "threshold": 0.6, "eagerness": "high",
                        "noise": "near_field", "auto_respond": False})
    assert rc.turn_detection(o) == {"type": "server_vad", "threshold": 0.6, "silence_duration_ms": 350,
                                    "prefix_padding_ms": 300, "create_response": False, "interrupt_response": False}
    assert rc.noise_reduction(o) == "near_field"
    assert o["profile"] == "default" and o["transcription_language"] == "en"


def test_page_boxes_win_with_the_default_profile():
    o = rc.resolve(None, {"vad": "semantic_vad", "eagerness": "low", "noise": "far_field"})
    assert rc.turn_detection(o)["type"] == "semantic_vad" and rc.noise_reduction(o) == "far_field"


def test_semantic_profile_overrides_boxes_but_push_to_talk_stays():
    o = rc.resolve("semantic", {"vad": "server_vad", "silence_ms": 900})
    assert rc.turn_detection(o)["type"] == "semantic_vad" and rc.turn_detection(o)["eagerness"] == "low"
    assert rc.turn_detection(rc.resolve("semantic", {"vad": "none"})) is None


def test_unknown_profile_falls_back_and_env_default(monkeypatch):
    assert rc.profile_name("nope") == "default"
    monkeypatch.setenv("VIP_REALTIME_PROFILE", "semantic")
    assert rc.profile_name("") == "semantic"


def test_transcription_language_is_an_option():
    s = llm.realtime_session_config("x", "ash", {"type": "server_vad"}, "near_field", transcription_language="de")
    assert s["audio"]["input"]["transcription"]["language"] == "de"
    s = llm.realtime_session_config("x", "ash", {"type": "server_vad"}, None, transcription_language=None)
    assert "language" not in s["audio"]["input"]["transcription"]
