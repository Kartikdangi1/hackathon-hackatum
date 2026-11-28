"""Voice delivery engine: varied openers, real-data gaps, persona contrast, trust, endpoint contract."""

import random
from collections import Counter

from fastapi.testclient import TestClient

from vip import delivery
from vip.server import app

client = TestClient(app)


def run(patient, questions, seed=1):
    t, s, rng = delivery.persona_traits(patient), delivery.State(), random.Random(seed)
    plans = []
    for q in questions:
        p = delivery.plan_turn(t, s, q, ("angina", "dyspnoea"), rng)
        s = delivery.State.from_dict(p["state"])
        plans.append(p)
    return plans


def test_no_opener_twice_in_a_row_and_real_variety():
    plans = run("downplayer", ["When did it start?"] * 200)
    openers = [p["opener"] for p in plans]
    assert all(a != b for a, b in zip(openers, openers[1:]))
    assert len(set(openers)) >= 6
    assert max(Counter(openers).values()) / len(openers) < 0.4  # no dominant pattern


def test_gaps_follow_real_consultations():
    gaps = sorted(delivery.sample_gap(random.Random(i)) for i in range(4000))
    assert 470 < gaps[2000] < 570          # PriMock57 median after a question: 517 ms
    assert gaps[0] >= 200 and gaps[-1] <= 1400


def test_personas_sound_different():
    qs = ["Do you smoke?", "Does it spread?", "Any family history?", "What worries you?"] * 50
    anx = Counter(p["opener"] for p in run("anxious", qs))
    dry = Counter(p["opener"] for p in run("downplayer", qs))
    hesitant = lambda c: c["uh"] + c["um"] + c["sigh"]  # noqa: E731
    assert hesitant(anx) > hesitant(dry)
    assert dry["deflect"] + dry["well"] > anx["deflect"] + anx["well"]


def test_trust_moves_with_doctor_behaviour():
    t = delivery.persona_traits("downplayer")
    up = delivery.plan_turn(t, delivery.State(), "I understand, that must be hard.")["state"]["trust"]
    down = delivery.plan_turn(t, delivery.State(), "Any exertional angina?", ("angina",))["state"]["trust"]
    assert up > t.trust_start > down


def test_metrics_can_override_traits_and_trust():
    r = client.post("/api/voice/plan", json={"patient": "anxious", "question": "Do you smoke?",
                                              "traits": {"trust_start": 0.1}, "state": {"trust": 0.9}}).json()
    assert r["traits"]["trust_start"] == 0.1 and r["state"]["trust"] >= 0.9
    assert r["directive"].startswith("DELIVERY FOR THIS REPLY ONLY") and r["sensitive"] is True


def test_variants_cover_all_question_features():
    r = client.post("/api/voice/plan", json={"patient": "downplayer", "variants": True}).json()
    assert set(r["variants"]) == {f"{a}{b}{c}" for a in "01" for b in "01" for c in "01"}
    assert r["variants"]["100"]["sensitive"] and not r["variants"]["000"]["sensitive"]
    assert "angina" in r["patterns"]["jargon"]
