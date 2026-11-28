"""Naturalness score vs PriMock57 real patients."""

from vip import naturalness


def test_reference_matches_real_speech():
    import json
    ref = json.loads(naturalness.REF.read_text())
    assert 5 < ref["filler_rate"] < 8 and ref["words_per_turn"]["p50"] == 6 and ref["turns"] > 3000


def test_human_like_beats_bot_like():
    human = ["Yeah.", "Since Tuesday, I think.", "No, never.", "Um, a bit, on the stairs going up to work.",
             "Now and then.", "My dad had heart trouble, yeah, years ago.", "Not really, I sit all day at work."]
    bot = ["I have been experiencing a tightness in the middle of my chest when I climb stairs or walk fast."] * 7
    h = naturalness.score(human, [520, 610, 480])
    b = naturalness.score(bot, [250, 240, 260])
    assert h["score"] >= b["score"] + 30, (h, b)
    assert naturalness.score([], [])["score"] is None
