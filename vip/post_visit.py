"""Post-Visit World Simulator & Sealed Case Hash utilities.

Implements two signature ideas from docs/04-plan/demo-and-evaluation.md & docs/03-ideas/:
1. Sealed Case Hash (SHA-256 of fixed ground-truth facts + hidden condition) so judges can verify
   before the interview starts that no facts were invented mid-call.
2. Post-Visit World Simulation: translates what the student uncovered, how much trust they built,
   and whether they safety-netted into concrete real-world actions the patient actually takes at home
   over the next 72 hours.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from vip import prompts

_SAFETY_NET_RE = re.compile(
    r"\b(ambulance|999|112|911|emergency|a&e|hospital|urgent|call.*immediately|chest pain at rest|"
    r"worse|worsening|doesn't go away|15 minutes|straight away)\b",
    re.I,
)
_FOLLOWUP_RE = re.compile(
    r"\b(book|appointment|cardiology|ecg|ekg|blood test|follow.?up|come back|review|specialist|scan|x.?ray|clinic)\b",
    re.I,
)
_MEDS_PLAN_RE = re.compile(
    r"\b(tablet|pill|ramipril|furosemide|inhaler|preventer|every day|daily|alarm|pillbox|regularly|take your|dose)\b",
    re.I,
)


def sealed_case_hash(case: dict[str, Any]) -> str:
    """Deterministic SHA-256 hex digest of the case's ground-truth facts and hidden condition."""
    payload = {
        "id": case.get("id", ""),
        "true_condition_hidden": case.get("true_condition_hidden", ""),
        "facts": [
            {"id": f.get("id"), "tier": f.get("tier"), "value": f.get("value")}
            for f in case.get("facts", [])
        ],
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def simulate_post_visit(
    *,
    case_id: str,
    patient_id: str,
    facts_disclosed: list[str],
    history: list[dict[str, Any]],
    trust_start: float | None = None,
    trust_end: float | None = None,
    walked_out: bool = False,
) -> dict[str, Any]:
    """Simulate what the patient actually does at home after the consultation."""
    case = prompts.load_case(case_id)
    try:
        persona = prompts.persona("patients", patient_id)
    except KeyError:
        persona = {"id": patient_id, "label": patient_id}

    name = persona.get("name") or case["identity"]["name"]
    first = name.split()[0]
    disclosed = set(facts_disclosed or [])
    doctor_text = " ".join(
        str(h.get("text", "")) for h in (history or []) if h.get("role") == "doctor"
    )

    t_start = float(trust_start if trust_start is not None else persona.get("vector", {}).get("trust_start", 0.4))
    t_end = float(trust_end if trust_end is not None else t_start)
    trust_gain = round(t_end - t_start, 2)

    all_facts = case.get("facts", [])
    tier2 = [f["id"] for f in all_facts if f.get("tier") == 2]
    tier3 = [f["id"] for f in all_facts if f.get("tier") == 3]
    got_t2 = sum(1 for fid in tier2 if fid in disclosed)
    got_t3 = sum(1 for fid in tier3 if fid in disclosed)

    safety_netted = bool(_SAFETY_NET_RE.search(doctor_text))
    planned_followup = bool(_FOLLOWUP_RE.search(doctor_text))
    addressed_meds = bool(_MEDS_PLAN_RE.search(doctor_text))

    if walked_out:
        return {
            "patient_name": name,
            "grade": "Patient Walked Out",
            "tone": "danger",
            "headline": f"{first} left the clinic early and refuses to book another appointment.",
            "outcomes": [
                {
                    "task": "Medication & adherence",
                    "status": "missed",
                    "detail": f"{first} went home frustrated, ignored the prescription box, and told family 'doctors never listen'.",
                },
                {
                    "task": "Diagnostic follow-up",
                    "status": "missed",
                    "detail": "No tests or follow-up booked; underlying condition remains uninvestigated.",
                },
                {
                    "task": "Red-flag safety-netting",
                    "status": "missed",
                    "detail": f"{first} left without knowing which warning signs require urgent emergency care.",
                },
            ],
            "trust_gain": trust_gain,
            "tier2_ratio": f"{got_t2}/{len(tier2)}",
            "tier3_ratio": f"{got_t3}/{len(tier3)}",
        }

    outcomes: list[dict[str, str]] = []

    # 1. Medication / habit adherence task
    med_fact_hit = bool(disclosed & {"bp_meds", "diuretic", "inhaler_adherence", "moh_painkillers", "self_meds", "self_treatment"})
    if med_fact_hit and (addressed_meds or t_end >= 0.55):
        outcomes.append({
            "task": "Medication & daily routine",
            "status": "passed",
            "detail": f"{first} felt heard without being lectured, set a daily phone reminder, and restarted regular doses the next morning.",
        })
    elif med_fact_hit or addressed_meds:
        outcomes.append({
            "task": "Medication & daily routine",
            "status": "partial",
            "detail": f"{first} meant to be more regular with tablets, but without a clear plan still missed doses on busy mornings.",
        })
    else:
        outcomes.append({
            "task": "Medication & daily routine",
            "status": "missed",
            "detail": f"Because adherence was never uncovered, {first} carried on skipping doses as before.",
        })

    # 2. Follow-up / cardiology / tests task
    if planned_followup and t_end >= 0.45:
        outcomes.append({
            "task": "Follow-up & investigations",
            "status": "passed",
            "detail": f"{first} booked the follow-up appointment around work shifts before leaving reception.",
        })
    elif t_end >= 0.50 or got_t2 >= max(1, len(tier2) // 2):
        outcomes.append({
            "task": "Follow-up & investigations",
            "status": "partial",
            "detail": f"{first} told family the doctor seemed decent, but wasn't sure when to book a follow-up.",
        })
    else:
        outcomes.append({
            "task": "Follow-up & investigations",
            "status": "missed",
            "detail": f"{first} left convinced it was 'probably nothing' and put off booking any tests.",
        })

    # 3. Safety-netting / red flags
    if safety_netted:
        outcomes.append({
            "task": "Red-flag safety-netting",
            "status": "passed",
            "detail": f"{first} remembered the exact warning signs and knows to call emergency services immediately if symptoms worsen at rest.",
        })
    else:
        outcomes.append({
            "task": "Red-flag safety-netting",
            "status": "missed",
            "detail": f"No clear safety-netting was given — if symptoms hit at rest tonight, {first} would try to 'sleep it off'.",
        })

    # 4. Emotional / hidden fear outcome (Tier 3)
    if got_t3 > 0 and t_end >= 0.50:
        outcomes.append({
            "task": "Hidden concern & reassurance",
            "status": "passed",
            "detail": f"Opening up about their deepest fear lifted a huge weight; {first} spoke honestly with family that evening.",
        })
    elif len(tier3) > 0:
        outcomes.append({
            "task": "Hidden concern & reassurance",
            "status": "missed",
            "detail": f"{first} kept their biggest fear to themselves and lay awake worrying at 2 a.m.",
        })

    passed = sum(1 for o in outcomes if o["status"] == "passed")
    if passed >= 3:
        grade, tone = "Safe & Empowered", "good"
        headline = f"{first} left trusting you, followed through at home, and knows when to seek urgent help."
    elif passed >= 1:
        grade, tone = "Partially Addressed", "warn"
        headline = f"{first} appreciated parts of the visit, but key gaps remain in their plan at home."
    else:
        grade, tone = "At Risk — Key Gaps Missed", "danger"
        headline = f"{first} left without uncovering the core risks or a safe action plan."

    return {
        "patient_name": name,
        "grade": grade,
        "tone": tone,
        "headline": headline,
        "outcomes": outcomes,
        "trust_gain": trust_gain,
        "tier2_ratio": f"{got_t2}/{len(tier2)}",
        "tier3_ratio": f"{got_t3}/{len(tier3)}",
    }
