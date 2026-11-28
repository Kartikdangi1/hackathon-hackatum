"""Tests for human patient avatar spec, demographic morphing, FACS emotions, and adaptive trust vectors."""

import json
from pathlib import Path

from vip import avatar, delivery

ROOT = Path(__file__).resolve().parent.parent


def test_personas_produce_distinct_emotions_and_nonverbal_cues():
    dry = avatar.build_avatar_spec("chest_pain", "downplayer", question="Do you smoke?", opener="deflect")
    anx = avatar.build_avatar_spec("chest_pain", "anxious", question="Do you smoke?", opener="sigh")

    # Same case identity (Thomas Berger, 58, male)
    assert dry["identity"]["age"] == 58 and dry["identity"]["gender"] == "male"
    assert anx["identity"]["age"] == 58 and anx["identity"]["gender"] == "male"

    # Distinct emotional reactions & FACS expressions on the exact same sensitive question
    dry_st, anx_st = dry["state"], anx["state"]
    assert dry_st["facs"]["au12_asymmetric_smirk"] > anx_st["facs"]["au12_asymmetric_smirk"]
    assert anx_st["facs"]["au1_inner_brow_raise"] > dry_st["facs"]["au1_inner_brow_raise"]
    assert anx_st["nonverbal"]["blink_rate_per_min"] > dry_st["nonverbal"]["blink_rate_per_min"]
    assert anx_st["nonverbal"]["breath_rate_per_min"] > dry_st["nonverbal"]["breath_rate_per_min"]
    # Downplayer shows Ekman suppressed-worry micro-expression when deflecting a sensitive question
    assert dry_st["micro_expression"] is not None
    assert dry_st["micro_expression"]["kind"] == "suppressed_worry"


def test_demographic_age_and_gender_generator_morphs_continuously():
    young_f = avatar.compute_demographic_morph(age=24, gender="female")
    mid_f = avatar.compute_demographic_morph(age=42, gender="female")
    senior_m = avatar.compute_demographic_morph(age=78, gender="male")
    nb_mid = avatar.compute_demographic_morph(age=50, gender="nonbinary")

    assert young_f["primary"] == "female_26" and young_f["skin_creases"] < 0.1
    assert mid_f["primary"] == "female_26" and mid_f["secondary"] == "female_45" and 0.7 < mid_f["blend"] < 1.0
    assert senior_m["primary"] == "male_76" and senior_m["hair_silver"] > 0.85
    assert nb_mid["primary"].startswith("male_") and nb_mid["secondary"].startswith("female_") and nb_mid["blend"] == 0.5


def test_adaptive_trust_vector_evolves_posture_eye_contact_and_tier_unlocks():
    traits = delivery.persona_traits("downplayer")
    theta = {"1": 0.0, "2": 0.48, "3": 0.70}

    # Low initial trust: guarded, lower eye contact, tier 2 & 3 locked
    low = avatar.compute_avatar_state(traits, theta_by_tier=theta, trust=0.25)
    assert not low["unlocks"]["tier_2"] and not low["unlocks"]["tier_3"]

    # High earned trust after empathetic interviewing: warmer eye contact, positive lean, tier 3 unlocked
    high_ctx = avatar.AvatarTurnContext(
        question="How are you feeling about all this? Take your time, I understand it's worrying.",
        empathy=True, open_question=True, sensitive=True, fact_ids=["family_hx"],
    )
    high = avatar.compute_avatar_state(traits, theta_by_tier=theta, trust=0.76, ctx=high_ctx)
    assert high["unlocks"]["tier_2"] and high["unlocks"]["tier_3"]
    assert high["nonverbal"]["eye_contact"] > low["nonverbal"]["eye_contact"]
    assert high["nonverbal"]["head_pose"]["lean"] > low["nonverbal"]["head_pose"]["lean"]
    assert high["nonverbal"]["shoulder_tension"] < low["nonverbal"]["shoulder_tension"]
    assert high["emotion"] == "vulnerable"


def test_medical_jargon_triggers_puzzled_expression_and_drops_clinical_confidence():
    spec = avatar.build_avatar_spec(
        "chest_pain", "downplayer",
        question="Do you experience exertional angina or orthopnoea?",
    )
    st = spec["state"]
    assert st["flags"]["jargon_confused"] is True
    assert st["emotion"] == "puzzled"
    assert st["facs"]["au4_brow_lowerer"] > 0.5
    assert st["nonverbal"]["head_pose"]["roll"] >= 6.0


def test_portrait_manifest_and_assets_exist():
    manifest_path = ROOT / "web" / "avatars" / "manifest.json"
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = {"male_26", "male_58", "male_76", "female_26", "female_45", "female_76"}
    assert set(manifest["portraits"].keys()) == expected
    for key, info in manifest["portraits"].items():
        asset = ROOT / "web" / "avatars" / f"{key}.webp"
        assert asset.exists() and asset.stat().st_size > 5000
        lm = info["landmarks"]
        assert 0.36 < lm["left_eye"]["center"][0] < 0.47
        assert 0.53 < lm["right_eye"]["center"][0] < 0.64
        assert 0.46 < lm["mouth"]["center"][1] < 0.72
    assert (ROOT / "web" / "avatars" / "office_bg.webp").exists()
    assert (ROOT / "web" / "avatars" / "mouth_interior.webp").exists()
    assert (ROOT / "web" / "avatars" / "male_58_talk.webp").exists()


def test_blendshapes_and_chest_gesture_trigger_on_chest_symptoms():
    spec = avatar.build_avatar_spec(
        "chest_pain", "anxious",
        question="Where do you feel the tightness in your chest?",
        fact_ids=["cc_tight"],
    )
    st = spec["state"]
    assert st["blendshapes"]["worry"] > 0.4
    assert st["gesture"]["kind"] == "chest_touch" and st["gesture"]["intensity"] > 0.5


def test_patient_engine_turn_drives_avatar_bluff_and_trust():
    from fastapi.testclient import TestClient
    from vip.server import app

    client = TestClient(app)
    r = client.post("/api/engine/turn", json={"patient": "downplayer", "question": "Do you smoke?"}).json()
    assert "avatar" in r
    assert r["avatar"]["trust"] == r["state"]["trust"]
    assert r["avatar"]["flags"]["bluffing"] is True  # smoking gated as minimised on first ask


def test_expanded_expressions_blending_intensity_and_facs_overrides():
    from fastapi.testclient import TestClient
    from vip.server import app

    # 1. Skeptical triggers strong asymmetric single-brow raise
    skep = avatar.build_avatar_spec("chest_pain", "downplayer", emotion="skeptical")
    assert skep["state"]["emotion"] == "skeptical"
    assert skep["state"]["facs"]["brow_asymmetry"] > 0.65
    assert len(skep["available_expressions"]) >= 16

    # 2. Acute pain wince activates AU9 nose wrinkle, AU20 grimace, and AU38 nostril flare
    pain = avatar.build_avatar_spec("chest_pain", "anxious", emotion="in_pain", expression_intensity=1.2)
    assert pain["state"]["facs"]["au9_nose_wrinkler"] > 0.6
    assert pain["state"]["facs"]["au20_lip_stretcher"] > 0.6
    assert pain["state"]["facs"]["au38_nostril_dilator"] > 0.5

    # 3. Multi-emotion blend (smiling through pain) + direct per-channel FACS override via HTTP API
    client = TestClient(app)
    res = client.post("/api/avatar/spec", json={
        "patient": "downplayer",
        "emotion_mix": {"in_pain": 0.7, "wry_deflecting": 0.6},
        "expression_intensity": 1.15,
        "facs_overrides": {"tear_film": 0.85},
    }).json()
    facs = res["state"]["facs"]
    assert facs["au9_nose_wrinkler"] > 0.25
    assert facs["au12_asymmetric_smirk"] > 0.25
    assert facs["tear_film"] == 0.85


