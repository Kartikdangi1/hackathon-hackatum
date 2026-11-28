"""Animated patient: psychological state -> supported facial controls (pure logic, no model)."""
from vip.animated import expression as ex


def test_label_and_intensity_are_restrained():
    lab, inten, dom = ex.choose({"anxious": 1.0, "attentive": 0.4})
    assert lab == "fear" and 0.5 < inten <= 0.75 and dom == "anxious"        # capped: never a full-strength fear face
    assert ex.choose({"attentive": 1.0, "guarded": 1.0}) [:2] == ("neutral", 0.0)  # no expression of their own
    assert ex.choose({"anxious": 0.05})[0] == "neutral"                        # below the visibility floor


def test_every_mapped_emotion_is_a_real_ampixa_label_and_capped():
    labels = {"angry", "disgust", "fear", "happy", "neutral", "sad", "surprise", "contempt"}
    for emo, (lab, gain, cap) in ex.MAP.items():
        assert lab in labels, emo
        assert 0 <= cap <= 0.8, emo                                            # nothing theatrical


def test_anger_is_held_back():
    lab, inten, _ = ex.choose({"frustrated": 1.0})
    assert lab == "angry" and inten <= 0.45


def test_tracker_gives_continuity_and_gradual_relaxation():
    t = ex.Tracker()
    first = t.update({"anxious": 0.9})
    assert first["anxious"] == 0.9
    calmer = t.update({"anxious": 0.1, "relieved": 0.5})                       # empathic doctor: anxiety drops, relief rises
    assert 0.1 < calmer["anxious"] < 0.9                                       # but not instantly
    assert 0 < calmer["relieved"] < 0.5
    third = t.update({"anxious": 0.1, "relieved": 0.5})
    assert third["anxious"] < calmer["anxious"] and third["relieved"] > calmer["relieved"]
    t.reset()
    assert t.update({"puzzled": 0.4}) == {"puzzled": 0.4}


def test_mood_machine_feeds_the_face():
    t = ex.Tracker()
    w = t.update({}, mood="angry")
    assert w["frustrated"] >= 0.9
    p = ex.plan(w)
    assert p.emotion == "angry" and p.intensity <= 0.45 and p.idle == "tense"


def test_confusion_tilts_the_head_and_relief_nods():
    p = ex.plan({"puzzled": 0.6}, duration_s=4)
    assert any(g["type"] == "tilt" for g in p.gestures) and p.emotion == "surprise"      # questioning, low intensity
    assert p.intensity <= 0.35
    assert any(g["type"] == "nod" for g in ex.plan({"relieved": 0.5}, 4).gestures)
    assert all(g["t"] < 1.0 for g in ex.plan({"puzzled": 0.6}, 1.0).gestures)             # never scheduled past the clip


def test_idle_loop_follows_the_emotion():
    assert ex.plan({"anxious": 0.9}).idle == "worried"
    assert ex.plan({"tearful": 0.9}).idle == "low"
    assert ex.plan({"attentive": 1.0}).idle == "neutral"
    assert set(ex.IDLE_CLIPS) >= {"neutral", "worried", "low", "tense"}


def test_voice_hint_only_when_the_face_shows_it():
    assert "anxious" in ex.plan({"anxious": 0.9}).voice_hint.lower()
    assert ex.plan({"attentive": 1.0}).voice_hint == ""


def test_phrase_split_keeps_first_chunk_short_and_loses_nothing():
    text = ("Well, I've been getting this tight feeling right in the middle of my chest, like a band, especially when I'm "
            "climbing stairs. It started last Tuesday. Uh, five times since then.")
    parts = ex.split_phrases(text)
    assert len(parts[0].split()) <= 14 and len(parts) >= 3        # cut at a clause break, never mid-clause (TTS intonation)
    assert len(ex.split_phrases("Well, I felt it, you know, when I climbed the stairs at the depot yesterday evening.")[0].split()) <= 11
    assert " ".join(parts).replace("  ", " ") == " ".join(text.split())      # same words, same order
    assert ex.split_phrases("") == [] and ex.split_phrases("Yes.") == ["Yes."]
    assert all(len(p.split()) >= 3 for p in ex.split_phrases("No. Not really. It hurts a bit, you know, when I walk fast up the stairs."))
    assert all(len(p.split()) >= 3 for p in ex.split_phrases("No. Not really. It hurts a bit, you know, when I walk fast up the stairs."))
