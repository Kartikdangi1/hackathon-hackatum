"""The student page must never receive a fact's value or a topic that contains it (Coach tab ledger leak)."""
import json
import os

os.environ["VIP_FAKE"] = "1"
from fastapi.testclient import TestClient  # noqa: E402

from vip import ledger_view, prompts  # noqa: E402
from vip.server import app  # noqa: E402


def test_demo_case_topics_are_neutral():
    got = {f["id"]: ledger_view.public_label(f) for f in prompts.load_case("demo_angina")["facts"]}
    assert got["smoking"] == "smoking" and got["radiation"] == "where the pain goes"
    assert got["family_hx"] == "hidden worry"


def test_config_exposes_no_fact_values_or_value_bearing_topics():
    cfg = TestClient(app).get("/api/config").json()
    blob = json.dumps(cfg)
    for cid in prompts.list_case_ids():
        for f in prompts.load_case(cid)["facts"]:
            assert f["value"] not in blob
            if "(" in f["topic"] or any(ch.isdigit() for ch in f["topic"]):
                assert f["topic"] not in blob, f["topic"]
    for c in list(cfg["cases"].values()) + list(cfg["patient_cases"].values()):
        for f in c["facts"]:
            assert set(f) == {"id", "tier", "topic"} and not any(ch.isdigit() for ch in f["topic"]) and "(" not in f["topic"]
