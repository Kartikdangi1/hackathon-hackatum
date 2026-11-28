"""Extra roster patients (vip/roster.py): four more cases beyond chest pain and heart failure."""

import json

from vip import casting, engine, prompts, roster


def test_extra_patients_register_with_their_cases():
    roster.register()
    ids = {p["id"]: p["case"] for p in prompts.personas()["patients"]}
    for e in roster.entries():
        assert ids.get(e["id"]) == e["case"]
    assert {"asthma", "migraine", "appendicitis", "diabetes"} <= {p.stem[5:] for p in prompts.DATA.glob("case_*.json")}


def test_extra_cases_lint_clean_and_identity_matches():
    roster.register()
    names = set()
    for e in roster.entries():
        c = casting.case_for(e["case"], e["id"])
        assert not [x for x in engine.lint_case(c) if not x.startswith("warn")], e["id"]
        assert c["identity"]["name"] == e["name"] == prompts.load_case(e["case"])["identity"]["name"]
        names.add(e["name"])
    built_in = {p.get("name") for p in json.loads((prompts.DATA / "personas.json").read_text(encoding="utf-8"))["patients"]}
    assert not names & built_in                     # no clash with Emma / Nadia / Arthur


def test_no_two_roster_patients_share_a_face_model_except_rigs():
    faces = [e["avatar_model"] for e in roster.entries()]
    assert len(set(faces)) == len(faces)
