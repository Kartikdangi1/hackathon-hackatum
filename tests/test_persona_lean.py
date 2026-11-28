import asyncio
import copy
import os

os.environ["VIP_FAKE"] = "1"

import pytest  # noqa: E402

from vip import casting, llm, persona_lean, prompts  # noqa: E402


def _good():
    return {k: copy.deepcopy(v) for k, v in prompts.persona("patients", "downplayer").items()
            if k in ("who_they_are", "a_normal_day", "stories", "opinions_and_contradictions", "own_theory", "health_literacy",
                     "what_drives_them", "sample_lines", "how_they_react", "style", "disclosure")}


def test_generator_regenerates_until_the_leak_test_passes(monkeypatch):
    case = casting.case_for("chest_pain", "downplayer")
    bad = _good(); bad["stories"] = ["He smokes 20 cigarettes a day"]
    seen = []

    async def fake(system, messages, **kw):
        seen.append(messages[-1]["content"])
        return bad if len(seen) == 1 else _good()

    monkeypatch.setattr(llm, "chat_json", fake)
    p = asyncio.run(persona_lean.generate(case, "downplayer"))
    assert p["who_they_are"] and len(seen) == 2 and "failed these checks" in seen[1] and "case value" in seen[1]


def test_generator_gives_up_with_the_reasons(monkeypatch):
    async def fake(system, messages, **kw):
        return {"who_they_are": "x"}

    monkeypatch.setattr(llm, "chat_json", fake)
    with pytest.raises(ValueError, match="failed its checks"):
        asyncio.run(persona_lean.generate(casting.case_for("chest_pain", "downplayer"), tries=2))
