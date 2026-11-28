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

from vip import agenda as agenda_mod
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
    student_diagnosis: str = "",
    agenda: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Simulate what the patient actually does at home after the consultation. ``agenda`` is the final state of
    the patient's own agenda (vip/agenda.py): what he understood, accepted and could say back decides whether
    the next 72 hours go well."""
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

    true_dx = (case.get("true_condition_hidden") or "").replace("Never state a diagnosis.", "").strip()
    if walked_out:
        return {
            "patient_name": name,
            "true_diagnosis": true_dx,
            "student_diagnosis": (student_diagnosis or "").strip(),
            "grade": "Patient Walked Out",
            "tone": "danger",
            "headline": f"{first} walked out early, refused to rebook, and is filing a malpractice suit against the doctor.",
            "outcomes": [
                {
                    "task": "Malpractice suit & formal complaint",
                    "status": "missed",
                    "detail": f"{first} reported the consultation to the clinic director and contacted a lawyer to file a medical malpractice suit after feeling disrespected and dismissed.",
                },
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

    ao = agenda_mod.outcome(agenda, t_end)
    if ao:
        outcomes = _agenda_outcomes(outcomes, ao, first, case, persona)
    passed = sum(1 for o in outcomes if o["status"] == "passed")
    if ao and not (ao["accepted"] and ao["plan_understood"] >= 0.5 and ao["teachback"] != "wrong"):
        grade, tone = "At Risk — Misunderstood or Unconvinced", "danger"
        headline = (f"{first} left without a plan he could repeat" if ao["accepted"] else f"{first} left unconvinced") \
            + " and was back at his routine within a day: the risk was not dealt with."
    elif passed >= 3:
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
        "true_diagnosis": true_dx,
        "student_diagnosis": (student_diagnosis or "").strip(),
        "grade": grade,
        "tone": tone,
        "headline": headline,
        "outcomes": outcomes,
        "trust_gain": trust_gain,
        "tier2_ratio": f"{got_t2}/{len(tier2)}",
        "tier3_ratio": f"{got_t3}/{len(tier3)}",
        "agenda": ao,
    }


def _agenda_outcomes(outcomes: list[dict[str, str]], ao: dict, first: str, case: dict, persona: dict) -> list[dict[str, str]]:
    """Communication quality decides the 72 hours (agenda Phase 3): understood and said back correctly -> adherent and
    stable; misunderstood or unconvinced -> non-adherent, back at his routine (his shift), at risk."""
    job_full = f"{persona.get('job') or ''} {case['identity'].get('job') or ''}".lower()
    work = "shift" if "shift" in job_full else "usual work"
    good = ao["accepted"] and ao["plan_understood"] >= 0.6 and ao["teachback"] in ("correct", "")
    partial = ao["accepted"] and ao["teachback"] != "wrong" and ao["plan_understood"] > 0
    out = []
    for o in outcomes:
        if o["task"] == "Medication & daily routine":
            if good and ao["teachback_correct"]:
                o = {"task": o["task"], "status": "passed", "detail": f"{first} could say the plan back correctly, took the medicine the next morning and kept at it: adherent and stable."}
            elif partial:
                o = {"task": o["task"], "status": "partial", "detail": f"{first} half-remembered the plan (what he said back was hazy or incomplete) and took the medicine on some days only."}
            else:
                o = {"task": o["task"], "status": "missed", "detail": f"{first} did not take the plan on board ({'unconvinced' if not ao['accepted'] else 'he could not say it back'}): no medicine started, non-adherent."}
        out.append(o)
    if ao["life_met"] and ao["accepted"] and ao["teachback"] != "wrong":
        out.append({"task": "72 hours at home", "status": "passed", "detail": f"His question about daily life was answered, so {first} changed what the doctor asked and stayed stable."})
    else:
        out.append({"task": "72 hours at home", "status": "missed", "detail": (
            f"{first} was unsure what it meant for daily life and went straight back to the {work} the next morning as if nothing had changed: a risk the visit was meant to remove.")})
    return out


def build_clinical_note(
    *,
    case_id: str,
    patient_id: str,
    facts_disclosed: list[str],
    history: list[dict[str, Any]],
    note_format: str = "sbar",
    student_diagnosis: str = "",
    doctor_name: str = "Student Doctor",
    walked_out: bool = False,
) -> dict[str, Any]:
    """Generate a structured SBAR or SOAP clinical note strictly from pre-visit EHR + elicited facts (no spoilers)."""
    import time as _time

    case = prompts.load_case(case_id)
    try:
        persona = prompts.persona("patients", patient_id)
    except KeyError:
        persona = {"id": patient_id, "label": patient_id}

    name = persona.get("name") or case["identity"]["name"]
    age = persona.get("age") or case["identity"].get("age", "")
    sex = (persona.get("gender") or case["identity"].get("sex") or "").upper()
    job = persona.get("job") or case["identity"].get("job", "")
    mr = case.get("medical_record") or {}
    vitals = mr.get("vitals") or {}
    vitals_line = ", ".join(f"{k}: {v}" for k, v in vitals.items()) or "Not recorded"

    disclosed = set(facts_disclosed or [])
    elicited_facts = [f for f in case.get("facts", []) if f["id"] in disclosed]
    by_topic = {f["id"]: f for f in elicited_facts}

    cc_lines = [f["value"] for f in elicited_facts if "presenting" in f["topic"].lower() or f["id"].startswith("cc_")]
    red_lines = [f["value"] for f in elicited_facts if "red flag" in f["topic"].lower() or "associated" in f["topic"].lower() or "radiation" in f["topic"].lower()]
    med_lines = [f["value"] for f in elicited_facts if any(k in f["topic"].lower() for k in ("med", "tablet", "inhaler", "adherence"))]
    soc_fam_lines = [f["value"] for f in elicited_facts if any(k in f["topic"].lower() for k in ("smok", "social", "family", "fear", "ice", "lifestyle", "diet", "trigger"))]
    other_lines = [
        f["value"] for f in elicited_facts
        if f["value"] not in cc_lines + red_lines + med_lines + soc_fam_lines
    ]

    doctor_text = " ".join(str(h.get("text", "")) for h in (history or []) if h.get("role") == "doctor")
    safety_netted = bool(_SAFETY_NET_RE.search(doctor_text))
    planned_followup = bool(_FOLLOWUP_RE.search(doctor_text))
    addressed_meds = bool(_MEDS_PLAN_RE.search(doctor_text))

    date_str = _time.strftime("%Y-%m-%d %H:%M")
    fmt = "soap" if (note_format or "").lower() == "soap" else "sbar"
    dx_line = (student_diagnosis or "").strip() or (
        "Patient walked out prior to clinical assessment."
        if walked_out else "Pending clinician assessment / further diagnostic work-up."
    )

    plan_items: list[str] = []
    if walked_out:
        plan_items.append("Patient terminated consultation early; document incident and offer follow-up with another clinician.")
    else:
        plan_items.append("Targeted physical examination and baseline investigations (ECG / bloods as indicated)." if planned_followup else "Arrange diagnostic investigations and structured follow-up.")
        if addressed_meds or med_lines:
            plan_items.append("Review medication adherence and simplify daily dosing routine with patient.")
        if safety_netted:
            plan_items.append("Red-flag safety-netting discussed; patient advised to seek urgent emergency care if symptoms worsen or occur at rest.")
        else:
            plan_items.append("Provide clear red-flag safety-netting instructions before discharge.")

    if fmt == "sbar":
        situation = (
            f"{name} ({age}{sex[:1] if sex else ''}{', ' + job if job else ''}) presented to clinic. "
            + (" ".join(cc_lines) if cc_lines else mr.get("triage_note", "Presenting complaint not yet fully elicited."))
        )
        background_parts = []
        if mr.get("prior_diagnoses"):
            background_parts.append("Prior diagnoses: " + "; ".join(mr["prior_diagnoses"]) + ".")
        if mr.get("medications_on_file"):
            background_parts.append("Medications on file: " + "; ".join(mr["medications_on_file"]) + ".")
        if med_lines:
            background_parts.append("Elicited medication history: " + " ".join(med_lines))
        if soc_fam_lines:
            background_parts.append("Social / Family / ICE: " + " ".join(soc_fam_lines))
        if other_lines:
            background_parts.append("Additional history: " + " ".join(other_lines))
        background_parts.append(f"Allergies: {mr.get('allergies', 'NKDA')}.")
        background = " ".join(background_parts)

        assessment = (
            f"Vitals: {vitals_line}. "
            + ("Key symptom findings: " + " ".join(red_lines) + " " if red_lines else "")
            + f"Working impression: {dx_line}"
        )
        recommendation = " ".join(f"({i+1}) {p}" for i, p in enumerate(plan_items))
        sections = [
            {"key": "S", "title": "Situation", "body": situation},
            {"key": "B", "title": "Background", "body": background},
            {"key": "A", "title": "Assessment", "body": assessment},
            {"key": "R", "title": "Recommendation", "body": recommendation},
        ]
    else:
        subjective_parts = cc_lines + red_lines + med_lines + soc_fam_lines + other_lines
        subjective = " ".join(subjective_parts) if subjective_parts else (mr.get("triage_note") or "History not yet elicited.")
        objective = (
            f"Triage Vitals: {vitals_line}. "
            + (f"Past Labs: {'; '.join(mr['past_labs'])}. " if mr.get("past_labs") else "")
            + f"Allergies: {mr.get('allergies', 'NKDA')}."
        )
        assessment = (
            f"Working diagnosis: {dx_line} "
            + (f"(Prior diagnoses on file: {'; '.join(mr['prior_diagnoses'])}.)" if mr.get("prior_diagnoses") else "")
        ).strip()
        plan = "\n".join(f"- {p}" for p in plan_items)
        sections = [
            {"key": "S", "title": "Subjective", "body": subjective},
            {"key": "O", "title": "Objective", "body": objective},
            {"key": "A", "title": "Assessment", "body": assessment},
            {"key": "P", "title": "Plan", "body": plan},
        ]

    header = (
        f"# Clinical Encounter Note ({fmt.upper()})\n"
        f"- **Patient:** {name} ({age} {sex})\n"
        f"- **Clinician:** {doctor_name or 'Student Doctor'}\n"
        f"- **Date:** {date_str}\n"
        f"- **Elicited History Coverage:** {len(elicited_facts)}/{len(case.get('facts', []))} case facts\n"
    )
    body_md = "\n\n".join(f"## {s['title']}\n{s['body']}" for s in sections)
    markdown = f"{header}\n{body_md}\n"
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "patient"
    return {
        "format": fmt,
        "patient_name": name,
        "elicited_count": len(elicited_facts),
        "total_facts": len(case.get("facts", [])),
        "filename": f"{slug}_{fmt}_note.md",
        "sections": sections,
        "markdown": markdown,
    }
