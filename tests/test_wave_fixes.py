"""Regressions from the 13-agent Haiku wave (2026-11-28 night)."""

import os

os.environ["VIP_FAKE"] = "1"

from vip import engine, prompts, validate  # noqa: E402
from vip.engine_api import _case  # noqa: E402


def test_scale_questions_in_any_wording_allow_a_score():
    case = _case("chest_pain", "downplayer")
    for q in ("How bad is it, 1-10?", "Give it a score out of 10.", "Rate the pain from one to ten."):
        assert not [p for p in validate.validate("About a seven.", case, [], {}, q) if p.startswith("number")], q


