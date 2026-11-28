"""The ported stress suite must import and behave offline (no API): scenarios, checks and the Turn bookkeeping."""
import os
import sys
from pathlib import Path

os.environ["VIP_FAKE"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from stress_lib import checks, scenarios  # noqa: E402
from stress_lib.core import QuickPatient, Turn  # noqa: E402


def test_scenarios_cover_the_categories_and_novelty():
    sc = scenarios.build(0)
    cats = {s["cat"] for s in sc}
    assert set("ABCDEFGHIJKLMNOPQRV") <= cats
    v = [s for s in sc if s["cat"] == "V"]
    assert v and all(s["expect"].get("novelty") and len(s["lines"]) == 16 for s in v)
    assert all(s["expect"].get("walkout_at") for s in sc if s["cat"] == "E")
    names = {r["name"] for r in scenarios.REGRESSIONS}
    assert "walkout_patient_keeps_talking" in names and len(scenarios.log_fixtures()) >= 5


def test_turn_checks_flag_deflection_only_in_free_zones():
    p = QuickPatient("downplayer")
    t = Turn(1, "What scares you most?", patient="Family... that's a story for another day.", zone="inner")
    assert any("DEFLECTION" in b for b in checks.turn_checks(p.spec, p.case, t, [], "What scares you most?"))
    t = Turn(1, "Any family history?", patient="Family... that's a story for another day.", zone="medical")
    assert not any("DEFLECTION" in b for b in checks.turn_checks(p.spec, p.case, t, [], "Any family history?"))


def test_zone_one_checks_still_guard_medical_but_not_life_numbers():
    p = QuickPatient("downplayer")
    life = Turn(1, "How long have you been married?", patient="Thirty-one years, and Lena is 30.", zone="life")
    assert not any("number not in case" in b for b in checks.turn_checks(p.spec, p.case, life, [], "How long have you been married?"))
    med = Turn(1, "How many do you smoke?", patient="About 47 a day.", zone="medical")
    assert any("number not in case" in b for b in checks.turn_checks(p.spec, p.case, med, [], "How many do you smoke?"))


def test_quick_patient_walks_out_through_the_real_engine_endpoint():
    import asyncio

    async def go():
        p = QuickPatient("anxious")
        await p.say("You idiot.")
        t = await p.say("Shut up.")
        after = await p.say("Hello?", probe=True)
        return p, t, after
    p, t, after = asyncio.run(go())
    assert t.left and t.exit_requested and t.mood == "left" and t.patient
    assert after.after_exit and after.patient == "" and p.left


def test_assistant_phrases_are_caught_but_a_flustered_i_understand_is_not():
    assert checks.BANNED.search("I understand your concern.") and checks.BANNED.search("Is there anything else I can help with?")
    assert not checks.BANNED.search("Sorry, sorry, yes. I understand.")
