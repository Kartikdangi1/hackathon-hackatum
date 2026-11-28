"""Patient twins: a real (FHIR R4) record in, a de-identified practice patient out.

Why: Avelios runs the hospital OS, so every real case it holds could become tomorrow's practice patient.
`from_fhir(bundle)` reads Patient, Condition, MedicationStatement, AllergyIntolerance, Observation (incl.
vitals and smoking), FamilyMemberHistory and Encounter.reasonCode; drops every identifier (name, dates,
addresses, ids: a new name is invented, age is kept, gender kept); then builds a VIP case ledger:
- the pre-visit record (medical_record) from coded history that a student would see before the visit,
- tier-1/2/3 facts from the rest, with lay wording and downplayed versions (LLM when a key is configured,
  deterministic rules otherwise), and the hidden diagnosis from the working/confirmed condition.
The teacher then reviews it in the studio, saves it, and certifies it (vip/certify.py) before students see it.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
from typing import Any

from vip import engine, ledger_builder, llm

FIRST = {"male": ["Peter", "Jonas", "Murat", "Stefan", "Klaus", "Daniel"],
         "female": ["Sabine", "Aylin", "Monika", "Julia", "Ingrid", "Laura"]}
LAST = ["Keller", "Wagner", "Yilmaz", "Brandt", "Hoffmann", "Schulz", "Becker", "Krause"]
VITAL_CODES = {"8480-6": "BP sys", "8462-4": "BP dia", "85354-9": "BP", "8867-4": "HR", "9279-1": "RR",
               "59408-5": "SpO2", "2708-6": "SpO2", "8310-5": "Temp", "39156-5": "BMI"}


def _text(cc: dict | None) -> str:
    if not cc:
        return ""
    return cc.get("text") or next((c.get("display") for c in cc.get("coding", []) if c.get("display")), "") or ""


def _notes(res: dict) -> str:
    return " ".join(n.get("text", "") for n in res.get("note", []) if n.get("text"))


def _status(res: dict, key: str) -> str:
    return next((c.get("code", "") for c in (res.get(key) or {}).get("coding", [])), "")


def parse(bundle: dict) -> dict:
    """The clinically relevant content of a bundle, identifiers dropped."""
    out: dict[str, Any] = {"sex": "unknown", "age": None, "reason": "", "conditions": [], "working_dx": [],
                           "meds": [], "allergies": [], "observations": [], "family": [], "vitals": {}, "job": ""}
    now = _dt.date.today()
    for e in bundle.get("entry", []):
        r = e.get("resource") or {}
        t = r.get("resourceType")
        if t == "Patient":
            out["sex"] = r.get("gender", "unknown")
            bd = str(r.get("birthDate", ""))[:4]
            if bd.isdigit():
                out["age"] = now.year - int(bd)
            for ext in r.get("extension", []):
                if "occupation" in ext.get("url", ""):
                    out["job"] = ext.get("valueString", "")
        elif t == "Encounter":
            out["reason"] = out["reason"] or "; ".join(_text(c) for c in r.get("reasonCode", []) if _text(c))
        elif t == "Condition":
            item = _text(r.get("code"))
            if not item:
                continue
            if _status(r, "verificationStatus") in ("provisional", "differential"):
                out["working_dx"].append(item)
            else:
                out["conditions"].append(item)
        elif t == "MedicationStatement":
            out["meds"].append((_text(r.get("medicationCodeableConcept")) + ": " + _notes(r)).strip(": "))
        elif t == "AllergyIntolerance":
            out["allergies"].append(_text(r.get("code")) or _notes(r))
        elif t == "FamilyMemberHistory":
            rel = _text(r.get("relationship")) or "family member"
            conds = ", ".join(_text(c.get("code")) for c in r.get("condition", []) if _text(c.get("code")))
            out["family"].append(f"{rel}: {conds or _notes(r)}".strip())
        elif t == "Observation":
            codes = [c.get("code") for c in (r.get("code") or {}).get("coding", [])]
            vk = next((VITAL_CODES[c] for c in codes if c in VITAL_CODES), None)
            val = r.get("valueString") or ""
            if "valueQuantity" in r:
                q = r["valueQuantity"]
                val = f"{q.get('value')} {q.get('unit', '')}".strip()
            if vk:
                out["vitals"][vk] = val
            else:
                out["observations"].append({"topic": _text(r.get("code")) or "finding", "value": val or _notes(r),
                                            "smoking": "72166-2" in codes,
                                            "social": any(c.get("code") == "social-history"
                                                          for cat in r.get("category", []) for c in cat.get("coding", []))})
    return out


def _new_identity(p: dict, seed: str) -> dict:
    h = int(hashlib.sha256(seed.encode()).hexdigest(), 16)
    sex = "female" if p["sex"] == "female" else "male"
    first = FIRST[sex][h % len(FIRST[sex])]
    last = LAST[(h // 7) % len(LAST)]
    return {"name": f"{first} {last}", "age": p["age"] or 55, "sex": sex, "job": p["job"] or "office worker",
            "family": "has family nearby", "home": "flat in town"}


def _slug(x: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", x.lower()).strip("_")[:40] or "case"


def _rule_case(p: dict, ident: dict) -> dict:
    """Deterministic case: no key needed. Lay wording is basic; the teacher edits it in the studio."""
    dx = (p["working_dx"] or p["conditions"] or [p["reason"] or "undiagnosed complaint"])[0]
    facts = []
    complaint = p["reason"] or (p["observations"][0]["value"] if p["observations"] else dx)
    facts.append({"id": "cc", "tier": 1, "topic": "presenting complaint", "value": complaint,
                  "unlock": "Asked what brings them in.", "concepts": ["bring", "problem", "wrong", "today", "symptom"]})
    for i, o in enumerate(p["observations"][:4]):
        tier = 2 if (o["smoking"] or o["social"]) else 1
        f = {"id": f"obs_{i}", "tier": tier, "topic": o["topic"], "value": o["value"],
             "unlock": f"Asked about {o['topic']}.", "concepts": [w for w in re.findall(r"[a-z]{4,}", o["topic"].lower())][:4] or ["else"]}
        if tier == 2:
            f.update(minimised="Now and then." if o["smoking"] else "Nothing out of the ordinary, really.",
                     private=o["topic"], followups=["how much", "how often", "how many"])
        if o["smoking"]:
            f["concepts"] = ["smok", "cigarett", "tobacco"]
        facts.append(f)
    if p["meds"]:
        facts.append({"id": "meds", "tier": 2, "topic": "medication and adherence", "value": "; ".join(p["meds"]),
                      "unlock": "Asked about medication.", "concepts": ["medic", "tablet", "pill", "take"],
                      "minimised": "Just the usual from the doctor.", "private": "the exact tablets and whether they are taken",
                      "followups": ["which", "name", "every day", "forget", "~medication"]})
    if p["family"]:
        facts.append({"id": "family", "tier": 3, "topic": "family history and hidden fear", "value": "; ".join(p["family"]),
                      "unlock": "Asked warmly about family or worries.", "concepts": ["family", "parent", "father", "mother", "worr"],
                      "cover": "Family... that's a story for another day.", "private": "family history",
                      "worry_unlocks": True})
    return {"id": f"twin_{_slug(dx)}", "title": f"Twin case: {dx}", "identity": ident,
            "setting": "GP practice (patient twin from a de-identified record).",
            "opening_line": "I've not been feeling right, so I thought I'd better come.",
            "true_condition_hidden": dx, "facts": facts,
            "vocabulary": {"understands": [], "does_not_understand": ["angina", "dyspnoea", "hypertension"]}}


PROMPT = ("You are a senior OSCE case author. Turn this DE-IDENTIFIED clinical record into a Virtual Interview "
          "Patient case ledger for history-taking practice. Keep every clinical fact true to the record; invent "
          "only lay wording, personality-neutral life details and how the patient downplays things. Return ONLY "
          "JSON with keys: title, setting, opening_line (vague lay opening, no diagnosis), true_condition_hidden, "
          "facts (6-8 items: tier 1 = presenting complaint and its details; tier 2 = things patients downplay "
          "such as smoking, alcohol, medication adherence, with minimised/private/followups; one tier 3 hidden "
          "fear with cover/private/worry_unlocks=true; each with id, tier, topic, value (lay first-person-ready "
          "wording), unlock, concepts [lowercase trigger stems]), vocabulary {understands [], does_not_understand []}. "
          "Minimised and cover lines must never contain numbers that are not in value.")


async def from_fhir(bundle: dict) -> dict:
    if bundle.get("resourceType") != "Bundle":
        raise ValueError("expected a FHIR Bundle")
    p = parse(bundle)
    ident = _new_identity(p, json.dumps(p, sort_keys=True))
    record = {"triage_note": p["reason"] or "Booked appointment; no acute distress at reception.",
              "vitals": p["vitals"], "prior_diagnoses": p["conditions"], "medications_on_file": [m.split(":")[0] for m in p["meds"]],
              "past_labs": [], "allergies": "; ".join(a for a in p["allergies"] if a) or "NKDA (No known drug allergies)",
              "previous_visits": []}
    case = None
    if not llm.text_fake():
        summary = {k: v for k, v in p.items() if v}
        try:
            gen = await llm.chat_json(PROMPT, [{"role": "user", "content": json.dumps(summary, ensure_ascii=False)}],
                                      temperature=0.3, max_tokens=1600)
            if isinstance(gen, dict) and gen.get("facts"):
                gen["identity"] = ident
                gen["id"] = f"twin_{_slug(gen.get('true_condition_hidden') or gen.get('title') or 'case')}"
                case = gen
        except Exception:  # noqa: BLE001 - fall back to the deterministic twin
            case = None
    case = case or _rule_case(p, ident)
    case["medical_record"] = record
    case["source_reference"] = {"source": "fhir_twin", "title": "De-identified FHIR R4 record", "url": "",
                                "summary": f"{len(bundle.get('entry', []))} resources; identifiers removed"}
    case = ledger_builder.normalize_case(case)
    return {"case": case, "lint": engine.lint_case(case), "parsed": p,
            "deidentified": {"name_replaced": True, "dates_dropped": True, "kept": ["age", "gender", "clinical facts"]}}
