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

FIRST = {"male": ["Peter", "Jonas", "Murat", "Stefan", "Klaus", "Daniel", "Thomas", "Mehmet", "Andreas", "Lukas",
                  "Georg", "Rainer", "Tobias", "Emil", "Karl", "Ali"],
         "female": ["Sabine", "Aylin", "Monika", "Julia", "Ingrid", "Laura", "Petra", "Elif", "Claudia", "Hanna",
                    "Renate", "Sofia", "Birgit", "Leyla", "Ursula", "Marie"]}
LAST = ["Keller", "Wagner", "Yilmaz", "Brandt", "Hoffmann", "Schulz", "Becker", "Krause", "Fischer", "Demir",
        "Lehmann", "Wolf", "Neumann", "Arslan", "Braun", "Zimmermann", "Hartmann", "Koch"]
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


SOCIAL = ("(finding)", "(situation)", "(person)", "(social concept)", "(occupation)", "(regime/therapy)",
          "(life style)", "(observable entity)")
LABS = {"4548-4": "HbA1c", "2339-0": "glucose", "2093-3": "total cholesterol", "18262-6": "LDL cholesterol",
        "33914-3": "eGFR", "2160-0": "creatinine", "718-7": "haemoglobin", "2571-8": "triglycerides"}
BP_PANEL = "85354-9"


def _clean_dx(t: str) -> str:
    return re.sub(r"\s*\((disorder|disease)\)$", "", t).strip()


def parse(bundle: dict) -> dict:
    """The clinically relevant content of a (real-world, e.g. Synthea) bundle, identifiers dropped.

    Real exports hold a lifetime: hundreds of encounters, resolved conditions, social findings ("full-time
    employment"), every lab ever drawn. Kept: ACTIVE conditions (clinical only, with onset year), a few resolved
    ones as history, active prescriptions, the LATEST value of each vital (blood pressure from its panel), latest
    key labs, coded smoking status, the latest encounter reason, marital status."""
    out: dict[str, Any] = {"sex": "unknown", "age": None, "reason": "", "conditions": [], "working_dx": [],
                           "past": [], "meds": [], "allergies": [], "observations": [], "family": [], "vitals": {},
                           "labs": {}, "job": "", "marital": "", "smoking": ""}
    now = _dt.date.today()
    latest: dict[str, tuple[str, str]] = {}           # vital/lab name -> (date, value)
    last_enc = ("", "")
    for e in bundle.get("entry", []):
        r = e.get("resource") or {}
        t = r.get("resourceType")
        if t == "Patient":
            out["sex"] = r.get("gender", "unknown")
            bd = str(r.get("birthDate", ""))[:4]
            if bd.isdigit():
                out["age"] = now.year - int(bd)
            out["marital"] = _text(r.get("maritalStatus"))
            for ext in r.get("extension", []):
                if "occupation" in ext.get("url", ""):
                    out["job"] = ext.get("valueString", "")
        elif t == "Encounter":
            when = str((r.get("period") or {}).get("start", ""))
            reason = "; ".join(_text(c) for c in r.get("reasonCode", []) if _text(c))
            if reason and when >= last_enc[0]:
                last_enc = (when, reason)
        elif t == "Condition":
            item = _text(r.get("code"))
            if not item or item.endswith(SOCIAL):
                continue
            item = _clean_dx(item)
            if re.search(r"(?i)malignan|neoplasm|metasta|carcinoma|lymphoma|leuk", item):
                out["omitted"] = out.get("omitted", 0) + 1     # oncology: out of scope for a GP history twin
                continue
            year = str(r.get("onsetDateTime", ""))[:4]
            ago = max(1, now.year - int(year)) if year.isdigit() else 0
            label = f"{item} (since {year}, about {ago} years ago)" if year.isdigit() else item
            status = _status(r, "clinicalStatus")
            if _status(r, "verificationStatus") in ("provisional", "differential"):
                out["working_dx"].append(item)
            elif status in ("active", "recurrence", "relapse", ""):
                if label not in out["conditions"] and item not in " ".join(out["conditions"]):
                    out["conditions"].append(label)
            elif len(out["past"]) < 4 and item not in out["past"]:
                out["past"].append(item)
        elif t in ("MedicationStatement", "MedicationRequest"):
            if r.get("status") not in (None, "active", "intended", "on-hold"):
                continue
            name = _text(r.get("medicationCodeableConcept")) or (r.get("medicationReference") or {}).get("display", "")
            if name:
                entry = (name + ": " + _notes(r)).strip(": ")
                if entry not in out["meds"]:
                    out["meds"].append(entry)
        elif t == "AllergyIntolerance":
            a = re.sub(r"\s*\((finding|substance|product|organism)\)$", "", _text(r.get("code")) or _notes(r)).strip()
            if re.search(r"(?i)disposition|allergic state|propensity", a):
                continue                                # chart wording, not an allergen
            if a and a not in out["allergies"]:
                out["allergies"].append(a)
        elif t == "FamilyMemberHistory":
            rel = _text(r.get("relationship")) or "family member"
            conds = ", ".join(_text(c.get("code")) for c in r.get("condition", []) if _text(c.get("code")))
            out["family"].append(f"{rel}: {conds or _notes(r)}".strip())
        elif t == "Observation":
            codes = [c.get("code") for c in (r.get("code") or {}).get("coding", [])]
            when = str(r.get("effectiveDateTime", ""))
            if "72166-2" in codes:                      # tobacco smoking status
                if when >= latest.get("smoking", ("", ""))[0]:
                    latest["smoking"] = (when, _text(r.get("valueCodeableConcept")) or r.get("valueString", ""))
                continue
            if BP_PANEL in codes:
                comp = {next((c.get("code") for c in (x.get("code") or {}).get("coding", [])), ""):
                        (x.get("valueQuantity") or {}).get("value") for x in r.get("component", [])}
                if comp.get("8480-6") and comp.get("8462-4") and when >= latest.get("BP", ("", ""))[0]:
                    latest["BP"] = (when, f"{round(comp['8480-6'])}/{round(comp['8462-4'])} mmHg")
                continue
            q = r.get("valueQuantity") or {}
            val = f"{round(q['value'], 1)} {q.get('unit', '')}".strip() if "value" in q else (r.get("valueString") or "")
            vk = next((VITAL_CODES[c] for c in codes if c in VITAL_CODES), None)
            lk = next((LABS[c] for c in codes if c in LABS), None)
            key = vk or (f"lab:{lk}" if lk else None)
            if key and val and when >= latest.get(key, ("", ""))[0]:
                latest[key] = (when, val)
            elif not key and val and not any(c in ("social-history", "survey", "laboratory", "vital-signs")
                                             for cat in r.get("category", []) for c in
                                             [x.get("code") for x in cat.get("coding", [])]) and len(out["observations"]) < 6:
                out["observations"].append({"topic": _text(r.get("code")) or "finding", "value": val,
                                            "smoking": False, "social": False})
    minor = re.compile(r"(?i)gingiv|tooth|teeth|molar|dental|caries|sprain|fracture|laceration|check.?up|"
                       r"examination|screening|wellness|prenatal|viral|bronchitis|pharyngitis|sinusitis|otitis")
    out["reason"] = "" if minor.search(last_enc[1]) else last_enc[1]
    out["smoking"] = latest.pop("smoking", ("", ""))[1]
    for k, (when, v) in latest.items():
        if k.startswith("lab:"):
            out["labs"][k[4:]] = f"{v} ({when[:4]})" if when[:4].isdigit() else v
        elif k not in ("BP sys", "BP dia", "Temp", "SpO2"):
            # Temperature / SpO2 in a lifetime export usually come from some old acute illness: shown as
            # today's triage they contradict the case (a twin had "39.0 C" and a patient with no fever).
            out["vitals"][k] = v
    if out["smoking"]:
        out["observations"].insert(0, {"topic": "tobacco smoking status", "value": out["smoking"], "smoking": True,
                                       "social": True})
    out["conditions"] = out["conditions"][:10]
    out["meds"] = out["meds"][:12]
    return out


def _new_identity(p: dict, seed: str) -> dict:
    h = int(hashlib.sha256(seed.encode()).hexdigest(), 16)
    sex = "female" if p["sex"] == "female" else "male"
    # Distinct from every patient already in VIP (ten twins once got four "Jonas").
    from vip import prompts
    taken = set()
    for cid in prompts.list_case_ids():
        try:
            taken.add(prompts.load_case(cid)["identity"].get("name", "").split()[0])
        except Exception:  # noqa: BLE001
            pass
    firsts = [f for f in FIRST[sex] if f not in taken] or FIRST[sex]
    first = firsts[h % len(firsts)]
    last = LAST[(h // 7) % len(LAST)]
    m = (p.get("marital") or "").lower()
    family = ("married" if m.startswith("married") else "widowed" if "widow" in m else
              "divorced" if "divorc" in m else "single, has family nearby" if m else "has family nearby")
    spouse = "wife" if sex == "male" else "husband"
    pron = "his" if sex == "male" else "her"
    home = (f"lives with {pron} {spouse} in a flat in town" if family == "married"
            else "lives alone in a flat in town" if family in ("widowed", "divorced") else "flat in town")
    if family == "married":
        family = f"married, lives with {pron} {spouse}"
    return {"name": f"{first} {last}", "age": p["age"] or 55, "sex": sex, "job": p["job"] or "office worker",
            "family": family, "home": home}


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
          "Patient case ledger for history-taking practice. Choose ONE active, clinically important chronic or "
          "serious condition (prefer cardiovascular, respiratory, metabolic/diabetes, kidney, neurological such as "
          "migraine; NEVER dental, gum, a sprain or minor injury, a routine check-up or a social finding) that "
          "would bring this person to a GP today, and make it the presenting complaint as lay symptoms of a "
          "flare or worsening (plausible for the record, consistent with the vitals and labs). "
          "true_condition_hidden = that condition. The other conditions, medicines, smoking and labs are "
          "background the student must uncover: put at least 2 tier-1 facts about the complaint itself, one of "
          "them the timeline (when it started, how often, how long it lasts, in concrete words like 'about three "
          "weeks ago'). Do not invent fever or other acute findings that the record does not show. "
          "Medication facts may only name medicines from the record's 'meds' list (in lay words, e.g. 'my "
          "heart tablets'); never add a medicine class the list does not contain (no 'water tablets' without a "
          "diuretic). Never imply events the record does not show (no 'in hospital again' without a recorded admission). "
          "Add one tier-1 fact with id 'past_history': what the patient knows about their own past (known "
          "conditions in lay words with roughly when, and that they had blood tests recently if labs are listed). "
          "Every tier-2 fact needs its own topic-specific 'minimised' line WITHOUT numbers, and the tier-3 fact "
          "a 'cover' line: both are the patient's own spoken words, first person, lay, short (e.g. 'I use them "
          "when I need them, mostly.'), never a chart note like 'Patient uses inhalers inconsistently'. "
          "Keep every clinical fact true to the record; invent "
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
    record = {"triage_note": "Booked appointment; no acute distress at reception.",
              "vitals": p["vitals"], "prior_diagnoses": p["conditions"], "medications_on_file": [m.split(":")[0] for m in p["meds"]],
              "past_labs": [f"{k}: {v}" for k, v in p.get("labs", {}).items()],
              "allergies": "; ".join(a for a in p["allergies"] if a) or "NKDA (No known drug allergies)",
              "previous_visits": [f"Last visit reason: {p['reason']}"] if p["reason"] else []}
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
    for f in case.get("facts", []):           # the model sometimes returns numbers for text fields
        for k in ("id", "topic", "value", "unlock", "minimised", "cover", "private"):
            if k in f and not isinstance(f[k], str):
                f[k] = str(f[k])
        f["concepts"] = [str(c) for c in f.get("concepts", [])]
    for k in ("id", "title", "opening_line", "true_condition_hidden", "setting"):
        if k in case and not isinstance(case[k], str):
            case[k] = str(case[k])
    case["medical_record"] = record
    case["source_reference"] = {"source": "fhir_twin", "title": "De-identified FHIR R4 record", "url": "",
                                "summary": f"{len(bundle.get('entry', []))} resources; identifiers removed"}
    case = ledger_builder.normalize_case(case)
    return {"case": case, "lint": engine.lint_case(case), "parsed": p,
            "deidentified": {"name_replaced": True, "dates_dropped": True, "kept": ["age", "gender", "clinical facts"]}}
