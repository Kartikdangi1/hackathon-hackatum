"""The history the student took, as an HL7 FHIR R4 document Bundle (structured patient-history extraction).

Why: Avelios builds a hospital OS. A history taken in VIP should land in a record the way a real one would:
Patient, Encounter, a Composition ("History and physical note") with sections, and one resource per elicited
fact (Observation / MedicationStatement / FamilyMemberHistory / Condition / AllergyIntolerance).
Only what the student actually elicited goes in; topics never asked about appear as empty sections with
emptyReason "notasked", which doubles as a completeness check for the teacher. Downplayed answers keep the
patient's words and are flagged as patient-reported, possibly minimised.
"""

from __future__ import annotations

import datetime as _dt
import uuid

LOINC = "http://loinc.org"
SECTIONS = [  # key, LOINC code, title, matcher on fact id/topic
    ("hpi", "10164-2", "History of present illness", ()),
    ("meds", "10160-0", "History of medication use", ("med", "tablet", "inhaler", "painkiller", "drug")),
    ("allergy", "48765-2", "Allergies and adverse reactions", ("allerg",)),
    ("family", "10157-6", "Family history", ("family", "fam_")),
    ("social", "29762-2", "Social history", ("smok", "alcohol", "drink", "diet", "lifestyle", "social", "work", "job")),
]


def _section_of(fact: dict) -> str:
    key = (fact["id"] + " " + fact.get("topic", "")).lower()
    for sec, _, _, words in SECTIONS[1:]:
        if any(w in key for w in words):
            return sec
    return "hpi"


def _id() -> str:
    return str(uuid.uuid4())


def _ref(res: dict) -> dict:
    return {"reference": f"urn:uuid:{res['id']}"}


def bundle(case: dict, facts: list[str], said: dict | None = None, student_diagnosis: str = "",
           doctor_name: str = "Student Doctor", now: _dt.datetime | None = None) -> dict:
    now = now or _dt.datetime.now(_dt.timezone.utc)
    ts = now.replace(microsecond=0).isoformat()
    said = said or {}
    ident = case.get("identity", {})
    record = case.get("medical_record") or {}
    by_id = {f["id"]: f for f in case.get("facts", [])}
    got = [fid for fid in facts if fid in by_id]

    sex = str(ident.get("sex", "")).lower()
    try:
        birth_year = str(now.year - int(ident.get("age")))
    except (TypeError, ValueError):
        birth_year = None
    names = str(ident.get("name", "Patient")).split()
    patient = {"resourceType": "Patient", "id": _id(),
               "name": [{"text": ident.get("name", "Patient"), "family": names[-1] if names else "",
                         "given": names[:-1]}],
               "gender": "female" if sex.startswith("f") else "male" if sex.startswith("m") else "unknown",
               "extension": [{"url": "http://vip.local/fhir/StructureDefinition/simulated-patient",
                              "valueBoolean": True}]}
    if birth_year:
        patient["birthDate"] = birth_year
    if ident.get("job"):
        patient["extension"].append({"url": "http://vip.local/fhir/StructureDefinition/occupation",
                                     "valueString": ident["job"]})
    subj = _ref(patient)
    practitioner = {"resourceType": "Practitioner", "id": _id(), "name": [{"text": doctor_name}]}
    encounter = {"resourceType": "Encounter", "id": _id(), "status": "finished",
                 "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB",
                           "display": "ambulatory"},
                 "subject": subj, "period": {"end": ts},
                 "reasonCode": [{"text": case.get("title", "")}] if case.get("title") else []}
    enc = _ref(encounter)
    entries_by_section: dict[str, list[dict]] = {s[0]: [] for s in SECTIONS}
    resources: list[dict] = [patient, practitioner, encounter]

    def add(sec: str, res: dict) -> None:
        resources.append(res)
        entries_by_section[sec].append(_ref(res))

    for fid in got:
        f = by_id[fid]
        variant = said.get(fid, "true")
        minimised = variant == "minimised" and f.get("minimised")
        text = f["minimised"] if minimised else f["value"]
        note = [{"text": "Patient-reported; likely minimised (downplayed answer)."}] if minimised else []
        sec = _section_of(f)
        if sec == "meds":
            res = {"resourceType": "MedicationStatement", "id": _id(), "status": "active",
                   "medicationCodeableConcept": {"text": f.get("topic", fid)}, "subject": subj, "context": enc,
                   "dateAsserted": ts, "informationSource": subj, "note": [{"text": text}] + note}
        elif sec == "family":
            res = {"resourceType": "FamilyMemberHistory", "id": _id(), "status": "completed", "patient": subj,
                   "date": ts, "relationship": {"text": "family member"}, "note": [{"text": text}] + note}
        elif sec == "allergy":
            res = {"resourceType": "AllergyIntolerance", "id": _id(), "patient": subj, "recordedDate": ts,
                   "code": {"text": text}, "note": note}
        else:
            code = {"text": f.get("topic", fid)}
            if "smok" in fid:
                code["coding"] = [{"system": LOINC, "code": "72166-2", "display": "Tobacco smoking status"}]
            res = {"resourceType": "Observation", "id": _id(), "status": "final", "subject": subj,
                   "encounter": enc, "effectiveDateTime": ts, "performer": [_ref(practitioner)],
                   "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                             "code": "social-history" if sec == "social" else "exam"}]}],
                   "code": code, "valueString": text, "note": note}
        res["meta"] = {"tag": [{"system": "http://vip.local/fhir/fact", "code": fid,
                                "display": f"tier {f.get('tier', 1)}"}]}
        add(sec, res)

    # Known from the pre-visit record (not elicited): prior diagnoses and meds on file.
    for dx in record.get("prior_diagnoses", []) or []:
        add("hpi", {"resourceType": "Condition", "id": _id(), "subject": subj, "code": {"text": dx},
                    "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                                                   "code": "active"}]},
                    "verificationStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                                                       "code": "confirmed"}]},
                    "note": [{"text": "From the pre-visit record."}]})
    if student_diagnosis.strip():
        add("hpi", {"resourceType": "Condition", "id": _id(), "subject": subj, "encounter": enc,
                    "code": {"text": student_diagnosis.strip()}, "recordedDate": ts, "recorder": _ref(practitioner),
                    "verificationStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                                                       "code": "provisional"}]},
                    "note": [{"text": "Student's working diagnosis."}]})

    missed = [by_id[i] for i in by_id if i not in got]
    sections = []
    for key, code, title, _ in SECTIONS:
        sec = {"title": title, "code": {"coding": [{"system": LOINC, "code": code, "display": title}]}}
        not_asked = [f.get("topic", f["id"]) for f in missed if _section_of(f) == key]
        if entries_by_section[key]:
            sec["entry"] = entries_by_section[key]
            sec["text"] = {"status": "generated",
                           "div": f"<div xmlns=\"http://www.w3.org/1999/xhtml\">{len(entries_by_section[key])} item(s)"
                                  + (f"; not explored: {', '.join(not_asked)}" if not_asked else "") + "</div>"}
        else:
            sec["emptyReason"] = {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/list-empty-reason",
                                              "code": "notasked", "display": "Not Asked"}]}
            if not_asked:
                sec["text"] = {"status": "generated",
                               "div": f"<div xmlns=\"http://www.w3.org/1999/xhtml\">Not explored: {', '.join(not_asked)}</div>"}
        sections.append(sec)
    composition = {"resourceType": "Composition", "id": _id(), "status": "final",
                   "type": {"coding": [{"system": LOINC, "code": "34117-2", "display": "History and physical note"}]},
                   "subject": subj, "encounter": enc, "date": ts, "author": [_ref(practitioner)],
                   "title": f"History taken in VIP · {ident.get('name', 'Patient')}", "section": sections}
    total = len(by_id) or 1
    return {"resourceType": "Bundle", "id": _id(), "type": "document", "timestamp": ts,
            "meta": {"tag": [{"system": "http://vip.local/fhir/completeness", "code": f"{len(got)}/{total}",
                              "display": f"{round(100 * len(got) / total)}% of case facts elicited"}]},
            "entry": [{"fullUrl": f"urn:uuid:{r['id']}", "resource": r} for r in [composition] + resources]}
