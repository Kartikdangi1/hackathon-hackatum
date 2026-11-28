import os
import shutil
import subprocess
from pathlib import Path

os.environ["VIP_FAKE"] = "1"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from vip import casting, engine, mood, prompts  # noqa: E402
from vip.server import app  # noqa: E402

client = TestClient(app)
ROOT = Path(__file__).resolve().parent.parent


def run(lines, pid="downplayer", case="chest_pain", st=None):
    c, out = casting.case_for(case, pid), []
    for line in lines:
        r = engine.turn(c, pid, st, line)
        st = r["state"]
        out.append(r)
    return out


def test_a_calm_consultation_stays_calm_and_mild_advice_does_not_anger():
    rs = run(["Hello, what brings you in?", "You should stop smoking.", "You should really cut down.", "Do you drink?"])
    assert [r["mood"]["name"] for r in rs] == ["calm"] * 4 and not any(r["left"] for r in rs)


def test_screening_questions_are_not_insults():
    rs = run(["Do you ever feel hopeless?", "Do you feel worthless sometimes?", "Do you feel lazy or tired?"])
    assert all(r["mood"]["name"] == "calm" for r in rs)


def test_second_insult_ends_the_visit_and_the_server_decides():
    rs = run(["What brings you in?", "You're an idiot.", "Tell me about the pain", "Shut up and answer."])
    assert rs[1]["mood"]["name"] == "angry" and not rs[1]["left"]
    assert rs[3]["left"] and rs[3]["mood"]["name"] == "left" and rs[3]["allowed"] == []
    assert rs[3]["mood"]["exit_line"] == prompts.persona("patients", "downplayer")["exit"]["line"]
    after = engine.turn(casting.case_for("chest_pain", "downplayer"), "downplayer", rs[3]["state"], "Hello? Are you there?")
    assert after["left"] and "LEFT" in after["note"]            # nothing more is said once he has left


def test_angry_patient_gives_no_new_facts_and_may_warn_once():
    r = run(["You're a moron.", "How long has it lasted?"])
    assert r[0]["mood"]["name"] == "angry" and "warn once" in r[0]["note"]
    assert r[1]["allowed"] == [] and "warn once" not in r[1]["note"] and "already warned" in r[1]["note"]


def test_repeated_hostile_judgement_escalates_then_leaves():
    names = [r["mood"]["name"] for r in run(["why didn't you come earlier?", "what were you thinking", "this is ridiculous",
                                              "your own fault", "no wonder"])]
    assert names == ["calm", "irritated", "irritated", "angry", "left"]


def test_apology_and_calm_turns_cool_the_patient_down():
    rs = run(["You're an idiot.", "Sorry, that was out of line.", "How long has it lasted?", "And since when?", "Any pain?", "Okay"])
    names = [r["mood"]["name"] for r in rs]
    assert names[0] == "angry" and names[1] == "irritated" and names[-1] in ("confused", "calm")
    assert "RIGHT NOW YOU ARE" in rs[1]["note"] and "RIGHT NOW YOU ARE" not in run(["Hi"])[0]["note"]


def test_only_fresh_words_count_so_a_joined_fragment_is_not_insulted_twice():
    c = casting.case_for("chest_pain", "downplayer")
    r1 = engine.turn(c, "downplayer", None, "You idiot.")
    r2 = engine.turn(c, "downplayer", r1["state"], "You idiot. so what is the pain like", fresh="so what is the pain like")
    assert r1["mood"]["name"] == "angry" and not r2["left"]
    r3 = engine.turn(c, "downplayer", r1["state"], "You idiot. so what is the pain like")     # no fresh: counted again
    assert r3["left"]


def test_backchannel_does_not_move_the_mood():
    rs = run(["You idiot.", "mm", "yeah", "okay", "right"])
    assert rs[-1]["mood"]["name"] == "angry"


def test_insult_costs_extra_trust():
    r = run(["You're an idiot."])[0]
    assert "insult" in r["why"] and r["state"]["trust"] <= engine.vector("downplayer")["trust_start"] - mood.EXTRA_TRUST_LOSS


def test_api_turn_and_text_turn_report_the_walk_out():
    st = {}
    for line in ("You idiot.", "Shut up."):
        r = client.post("/api/engine/turn", json={"patient": "anxious", "question": line, "state": st}).json()
        st = r["state"]
    assert r["left"] and r["mood"]["exit_audio"] == "exit/exit_anxious.wav"
    hist = [{"role": "doctor", "text": "(enters)"}, {"role": "patient", "text": "Hello."}, {"role": "doctor", "text": "You idiot."}]
    t = client.post("/api/engine/patient_turn", json={"patient": "anxious", "history": hist, "state": {}}).json()
    t = client.post("/api/engine/patient_turn", json={"patient": "anxious", "state": t["state"],
                    "history": hist + [{"role": "patient", "text": t["speech"]}, {"role": "doctor", "text": "Shut up."}]}).json()
    assert t["left"] and t["speech"] == prompts.persona("patients", "anxious")["exit"]["line"] and t["fact_ids"] == []


@pytest.mark.parametrize("pid", ("downplayer", "anxious", "proud_widow"))
def test_every_persona_has_a_prerecorded_exit_clip(pid):
    clip = ROOT / "web" / "exit" / f"exit_{pid}.wav"
    assert clip.exists() and clip.stat().st_size > 50_000


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_exit_controller_in_node():
    r = subprocess.run(["node", str(ROOT / "tests" / "exit_controller.test.js")], capture_output=True, text=True)
    assert r.returncode == 0 and "ok" in r.stdout, r.stderr
