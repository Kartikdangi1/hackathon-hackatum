"""Automatic Medical Case Ledger Generator & Web Clinical Reference Scraper.

Supports two teacher workflows for the Avelios VIP Case Creator ("Patient Constructor"):
1. Automatic Ledger Generation from any medical condition / OSCE topic:
   - Fetches open clinical summary text from Wikipedia's REST API when network is available
     (graceful offline fallback to curated OSCE clinical blueprints scraped from standard
     medical-school history-taking frameworks: Geeky Medics / SOCRATES / SNOOP10 / 4 Ts).
   - Uses the configured LLM (`vip/llm.py`) when a key is active, or rich deterministic OSCE
     blueprints when offline, to emit a complete VIP case ledger with spoiler-free pre-visit
     EHR (`medical_record`), Tier 1/2/3 selective-disclosure facts, concepts, and jargon lists.
   - Automatically validates and repairs the ledger against `vip/engine.py::lint_case()`.
2. Direct Teacher Editing & Registration of custom case ledgers.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from typing import Any

from vip import engine, llm

_DEFAULT_UNKNOWN = (
    "If asked something not covered by the facts, answer with a plausible, unremarkable negative "
    "or 'I'm not sure, never really thought about it'. Never invent new symptoms, diagnoses, medicines or events."
)
_DEFAULT_UNKNOWN_GATED = (
    "If asked about something not in your facts, FIRST check the PRIVATE TOPICS list below. "
    "If the question touches one (in any wording, medical words, a leading statement or a scolding), "
    "use that topic's cover line or stay vague: never say no, never, none or fine about it, never say "
    "a relative is alive or well, and do not agree when the student sums it up wrongly. Only for topics "
    "NOT on that list answer with a plausible, unremarkable negative or 'I'm not sure, never really thought about it'. "
    "Never invent new symptoms, diagnoses, medicines or events."
)


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(text or "case").lower()).strip("_")
    return s[:30] or "custom_case"


def fetch_clinical_reference(query: str, timeout: float = 3.0) -> dict[str, str]:
    """Fetch an open clinical summary from Wikipedia REST API (fails silently offline)."""
    q = (query or "").strip()
    if not q:
        return {"source": "osce_library", "title": "", "summary": "", "url": ""}
    headers = {"User-Agent": "VIP-Medical-Trainer/1.0 (hackaTUM educational prototype)"}
    try:
        # 1. Search for best matching medical article title
        search_url = (
            "https://en.wikipedia.org/w/api.php?action=opensearch&limit=1&namespace=0&format=json&search="
            + urllib.parse.quote(q)
        )
        req = urllib.request.Request(search_url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        title = (data[1][0] if len(data) > 1 and data[1] else q).replace(" ", "_")
        # 2. Fetch clean REST summary
        sum_url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(title)
        req2 = urllib.request.Request(sum_url, headers=headers)
        with urllib.request.urlopen(req2, timeout=timeout) as resp2:
            sdata = json.loads(resp2.read().decode("utf-8"))
        extract = (sdata.get("extract") or "").strip()
        page_url = sdata.get("content_urls", {}).get("desktop", {}).get("page", "")
        if extract:
            return {
                "source": "wikipedia_live",
                "title": sdata.get("title") or q,
                "summary": extract[:1400],
                "url": page_url,
            }
    except Exception:
        pass
    return {"source": "osce_library", "title": q, "summary": "", "url": ""}


# Curated OSCE blueprints grounded in Geeky Medics / NHS / Zero-to-Finals history-taking stations
OSCE_BLUEPRINTS: dict[str, dict[str, Any]] = {
    "asthma": {
        "keywords": ("asthma", "wheez", "inhaler", "salbutamol", "bronchospasm"),
        "title": "Worsening wheeze and night-time cough (Asthma flare)",
        "identity": {
            "name": "Emma Lindqvist",
            "age": 34,
            "sex": "female",
            "job": "primary school teacher",
            "family": "lives with her partner and a new rescue cat",
            "home": "ground-floor flat near a busy road",
        },
        "setting": "GP same-day clinic. Booked because she woke up wheezing last night.",
        "opening_line": "Hi doctor, my chest has been a bit wheezy this week — I probably just need a fresh blue inhaler.",
        "true_condition_hidden": "Poorly controlled asthma exacerbation driven by preventer non-adherence and a new pet trigger. Never state a diagnosis.",
        "medical_record": {
            "triage_note": "Same-day appointment: requests blue inhaler refill, mild wheeze reported at reception. Speaking in full sentences.",
            "vitals": {"BP": "122/76 mmHg", "HR": "96 bpm", "RR": "20 /min", "SpO2": "96% RA", "Temp": "36.8 °C", "PEFR": "340 L/min (best 460)"},
            "prior_diagnoses": ["Childhood-onset mild asthma (dx age 12)", "Seasonal allergic rhinitis (hay fever)"],
            "medications_on_file": [
                "Beclometasone 100 mcg preventer inhaler (last prescription issued 7 months ago)",
                "Salbutamol 100 mcg reliever inhaler PRN (3 refills in last 4 months)",
            ],
            "past_labs": ["Spirometry (2023): mild reversible airway obstruction"],
            "allergies": "Pollen, dust mites; no drug allergies",
            "previous_visits": ["2025-10-12 · Practice Nurse: Annual asthma review missed (rescheduled)."],
        },
        "facts": [
            {
                "id": "cc_wheeze", "tier": 1, "topic": "presenting complaint",
                "value": "Tight chest, wheezing, and a dry cough getting worse over the past ten days, especially at night.",
                "unlock": "Any open question about what brought her in or her breathing.",
                "concepts": ["what brings", "brings you", "breath", "wheez", "cough", "chest", "tight", "~feel", "~symptom"],
            },
            {
                "id": "triggers", "tier": 2, "topic": "triggers & home environment",
                "value": "Adopted a rescue cat about two weeks ago; the wheeze started a few days later (ten days ago) and gets worse at home; cold morning air also sets it off.",
                "minimised": "Maybe the cold weather lately, nothing else really.",
                "private": "pets, triggers at home",
                "followups": ["pet", "cat", "dog", "animal", "home", "changed", "allerg", "~trigger", "~worse"],
                "unlock": "Asked specifically about triggers, pets, or recent changes at home.",
                "concepts": ["trigger", "pet", "cat", "dog", "animal", "dust", "pollen", "allerg", "worse", "cold"],
            },
            {
                "id": "inhaler_adherence", "tier": 2, "topic": "inhaler adherence",
                "value": "Stopped taking her brown preventer inhaler five months ago because it gave her a sore throat and she felt fine; now uses her blue reliever four to five times a day.",
                "minimised": "I use my blue puffer when I need it, and I've got the brown one somewhere at home.",
                "private": "your brown preventer inhaler and how often you use the blue one",
                "followups": ["how often", "every day", "brown", "preventer", "steroid", "blue", "reliever", "salbutamol", "spacer", "~regularly"],
                "unlock": "Asked specifically how often she uses both the brown preventer and blue reliever inhalers.",
                "concepts": ["inhaler", "puffer", "salbutamol", "preventer", "reliever", "brown", "blue", "medicat", "medic", "spacer"],
            },
            {
                "id": "red_flags_asthma", "tier": 1, "topic": "red flags & severity",
                "value": "Can speak in full sentences, no fever, no green phlegm, no sharp chest pain, and never been admitted to ICU.",
                "unlock": "Asked about fever, phlegm, chest pain, or past hospital/ICU admissions.",
                "concepts": ["fever", "phlegm", "sputum", "icu", "intensive", "hospital", "admit", "intubat", "sharp pain", "sentence"],
            },
            {
                "id": "smoking_social", "tier": 1, "topic": "social history",
                "value": "Never smoked; drinks a glass of wine on weekends; teaches young children all day.",
                "unlock": "Asked about smoking, alcohol, or occupation.",
                "concepts": ["smok", "cigar", "vape", "alcohol", "drink", "work", "job"],
            },
            {
                "id": "ice_fear", "tier": 3, "topic": "ideas, concerns, expectations",
                "value": "Secretly terrified the doctor will tell her she has to give away her new rescue cat, and worried about ending up in A&E like her cousin did.",
                "private": "what worries you most, giving up the cat",
                "cover": "I just don't want to miss school this week, that's all.",
                "worry_unlocks": True,
                "unlock": "Asked warmly about her worries, concerns, or expectations.",
                "concepts": ["worr", "concern", "scared", "afraid", "fear", "expect", "hope", "think it is", "on your mind"],
            },
        ],
        "vocabulary": {
            "understands": ["asthma", "wheeze", "inhaler", "puffer", "allergy", "steroid"],
            "does_not_understand": ["bronchospasm", "dyspnoea", "exacerbation", "spirometry", "polyphonic", "beta-agonist", "atopy", "tachycardia"],
        },
    },
    "migraine": {
        "keywords": ("migraine", "headache", "aura", "photophobia", "head pain"),
        "title": "Recurrent throbbing headaches with visual aura and painkiller overuse",
        "identity": {
            "name": "Nadia Patel",
            "age": 31,
            "sex": "female",
            "job": "architect working late studio deadlines",
            "family": "lives with her sister",
            "home": "city apartment",
        },
        "setting": "GP clinic. Booked because headaches are making it hard to look at screens.",
        "opening_line": "I've been getting awful headaches for the last couple of months and regular painkillers aren't cutting it anymore.",
        "true_condition_hidden": "Migraine with visual aura complicated by early medication-overuse headache. Never state a diagnosis.",
        "medical_record": {
            "triage_note": "Reports recurrent headaches over 2 months affecting work. Alert, oriented, normal gait.",
            "vitals": {"BP": "118/74 mmHg", "HR": "72 bpm", "RR": "14 /min", "SpO2": "99% RA", "Temp": "36.6 °C"},
            "prior_diagnoses": ["Mild iron-deficiency anaemia (2022, resolved)"],
            "medications_on_file": ["No regular prescription medications on file"],
            "past_labs": ["FBC & Ferritin (2024): within normal limits"],
            "allergies": "NKDA (No known drug allergies)",
            "previous_visits": ["2024-11-04 · GP Clinic: Routine check, well."],
        },
        "facts": [
            {
                "id": "cc_headache", "tier": 1, "topic": "presenting complaint (SOCRATES)",
                "value": "A throbbing pain on the right side of her head and behind her right eye, lasting half a day, about twice a week for two months.",
                "unlock": "Asked about the headaches, where they are, what they feel like, or how often.",
                "concepts": ["what brings", "brings you", "headache", "head", "where", "throbb", "pain", "start", "how often", "~feel"],
            },
            {
                "id": "aura_assoc", "tier": 1, "topic": "associated symptoms & aura",
                "value": "Sees shimmering zigzag lines for about twenty minutes before the headache starts, feels nauseous, and needs a dark quiet room.",
                "unlock": "Asked about vision changes, light/sound sensitivity, nausea, or what makes it better.",
                "concepts": ["vision", "visual", "aura", "zigzag", "flash", "light", "sound", "noise", "nausea", "vomit", "dark", "better", "worse"],
            },
            {
                "id": "red_flags_neuro", "tier": 1, "topic": "red flags (SNOOP10)",
                "value": "Gradual onset (not a sudden thunderclap), no fever, no neck stiffness, no limb weakness or numbness, and no weight loss.",
                "unlock": "Asked about sudden onset, fever, neck stiffness, weakness, or red flags.",
                "concepts": ["sudden", "thunderclap", "fever", "stiff", "neck", "weak", "numb", "slur", "weight", "rash", "seizure"],
            },
            {
                "id": "moh_painkillers", "tier": 2, "topic": "over-the-counter medication overuse",
                "value": "Taking ibuprofen and codeine-paracetamol tablets on most days (about 16 days a month) just to get through studio deadlines.",
                "minimised": "Just the usual over-the-counter painkillers when it gets bad.",
                "private": "how many painkillers you take each week",
                "followups": ["how often", "how many", "every day", "which painkiller", "codeine", "ibuprofen", "paracetamol", "days a month", "~how much"],
                "unlock": "Asked specifically which painkillers she takes and how many days per week/month.",
                "concepts": ["painkiller", "ibuprofen", "paracetamol", "codeine", "tablet", "pill", "medicat", "over the counter", "take anything"],
            },
            {
                "id": "family_ice", "tier": 3, "topic": "family history & hidden fear",
                "value": "Her uncle died of a brain tumour two years ago, so she is terrified these headaches mean she has a brain tumour too. Her mother also had migraines.",
                "private": "your uncle and what you're terrified is causing the headaches",
                "cover": "Probably just too much screen time and stress, right?",
                "worry_unlocks": True,
                "unlock": "Asked warmly about her worries/concerns or family history.",
                "concepts": ["worr", "concern", "scared", "afraid", "fear", "tumour", "tumor", "cancer", "family", "mother", "relative", "think it is"],
            },
        ],
        "vocabulary": {
            "understands": ["migraine", "headache", "painkillers", "nausea", "stress"],
            "does_not_understand": ["photophobia", "phonophobia", "subarachnoid", "papilloedema", "scotoma", "claudication", "analgesic", "intracranial"],
        },
    },
    "appendicitis": {
        "keywords": ("appendic", "abdominal", "stomach pain", "tummy", "belly", "rif"),
        "title": "Migrating right lower abdominal pain with nausea (Suspected appendicitis)",
        "identity": {
            "name": "Lukas Weber",
            "age": 26,
            "sex": "male",
            "job": "delivery courier",
            "family": "lives with two flatmates",
            "home": "shared flat",
        },
        "setting": "Urgent care / GP acute assessment room. Walked in holding his lower right side.",
        "opening_line": "My stomach has been killing me since yesterday — I thought it was food poisoning, but it's just getting sharper.",
        "true_condition_hidden": "Acute appendicitis with classic periumbilical-to-RIF migration and anorexia. Never state a diagnosis.",
        "medical_record": {
            "triage_note": "Acute abdominal pain since yesterday afternoon. Guarding slightly when walking from waiting room.",
            "vitals": {"BP": "124/78 mmHg", "HR": "102 bpm", "RR": "18 /min", "SpO2": "99% RA", "Temp": "37.9 °C"},
            "prior_diagnoses": ["No significant past medical history"],
            "medications_on_file": ["None"],
            "past_labs": ["No recent laboratory results on file"],
            "allergies": "NKDA (No known drug allergies)",
            "previous_visits": ["No prior GP visits in the last 2 years."],
        },
        "facts": [
            {
                "id": "cc_pain_migration", "tier": 1, "topic": "presenting complaint & migration",
                "value": "Started yesterday afternoon as a dull ache around his belly button, then moved down to the lower right side of his stomach this morning and turned sharp.",
                "unlock": "Asked about the pain, where it is, when it started, or if it moved.",
                "concepts": ["what brings", "brings you", "stomach", "belly", "abdom", "pain", "where", "start", "move", "spread", "sharp", "~feel"],
            },
            {
                "id": "aggravating", "tier": 1, "topic": "exacerbating factors",
                "value": "Much worse when walking, coughing, or hitting bumps in his van; lying completely still helps a little.",
                "unlock": "Asked what makes the pain better or worse.",
                "concepts": ["worse", "better", "cough", "walk", "move", "still", "reliev", "aggravat"],
            },
            {
                "id": "gi_assoc", "tier": 1, "topic": "associated GI symptoms",
                "value": "Completely lost his appetite since yesterday evening and threw up once this morning after the pain started. No diarrhoea, no blood in stools, and no pain passing urine.",
                "unlock": "Asked about appetite, nausea, vomiting, bowels, or urination.",
                "concepts": ["appetite", "eat", "food", "nausea", "vomit", "sick", "diarrh", "bowel", "stool", "constipat", "urin", "pee", "blood"],
            },
            {
                "id": "self_meds", "tier": 2, "topic": "self-medication & delay",
                "value": "Took six ibuprofen tablets since last night on an empty stomach so he could finish his delivery shift.",
                "minimised": "Took a couple of painkillers earlier, didn't really help.",
                "private": "how many painkillers you took on an empty stomach",
                "followups": ["how many", "which", "ibuprofen", "empty stomach", "painkiller", "tablet", "~how much"],
                "unlock": "Asked specifically which painkillers and how many he took.",
                "concepts": ["painkiller", "ibuprofen", "paracetamol", "tablet", "medicat", "medic", "take anything"],
            },
            {
                "id": "ice_surgery", "tier": 3, "topic": "ideas, concerns, expectations",
                "value": "Scared he will need emergency surgery and lose two weeks of courier shifts that he needs to pay rent.",
                "private": "your fear about surgery and missing work",
                "cover": "I'm just hoping for some strong antibiotics so I can get back on the road tomorrow.",
                "worry_unlocks": True,
                "unlock": "Asked warmly about his worries, concerns, or expectations.",
                "concepts": ["worr", "concern", "scared", "afraid", "fear", "surgery", "operat", "expect", "hope", "work", "think it is"],
            },
        ],
        "vocabulary": {
            "understands": ["appendix", "stomach pain", "fever", "nausea", "surgery", "antibiotics"],
            "does_not_understand": ["peritonism", "rebound", "iliac fossa", "anorexia", "haematemesis", "melaena", "dysuria", "periumbilical"],
        },
    },
    "diabetes": {
        "keywords": ("diabet", "polyuria", "polydipsia", "thirst", "glucose", "sugar", "pee", "urin"),
        "title": "Excessive thirst, frequent urination, and fatigue (New-onset Diabetes)",
        "identity": {
            "name": "Arthur König",
            "age": 54,
            "sex": "male",
            "job": "warehouse supervisor",
            "family": "married with two teenage kids",
            "home": "suburban house",
        },
        "setting": "GP clinic. Booked because he feels drained and wakes up three times a night.",
        "opening_line": "Doctor, I've just been completely wiped out for the last two months, no matter how much I sleep.",
        "true_condition_hidden": "New-onset Type 2 Diabetes Mellitus with classic osmotic symptoms (4 Ts). Never state a diagnosis.",
        "medical_record": {
            "triage_note": "Reports 2 months of persistent fatigue. Appears mildly dehydrated, alert and coherent.",
            "vitals": {"BP": "142/88 mmHg", "HR": "82 bpm", "RR": "16 /min", "SpO2": "98% RA", "Temp": "36.6 °C", "BMI": "31.2"},
            "prior_diagnoses": ["Mild hypertension (diet-controlled, 2023)"],
            "medications_on_file": ["No regular prescription medications"],
            "past_labs": ["Fasting glucose (2022): 5.9 mmol/L (upper limit of normal)"],
            "allergies": "NKDA (No known drug allergies)",
            "previous_visits": ["2023-06-18 · GP Clinic: BP 138/86, advised weight loss and repeat bloods (not done)."],
        },
        "facts": [
            {
                "id": "cc_fatigue_osmotic", "tier": 1, "topic": "presenting complaint (4 Ts)",
                "value": "Constantly thirsty, drinking four litres of water a day, and getting up three or four times every night to pass large amounts of urine for the past two months.",
                "unlock": "Asked about fatigue, thirst, drinking, or passing urine.",
                "concepts": ["what brings", "brings you", "tired", "fatigue", "thirst", "drink", "water", "urin", "pee", "toilet", "night", "~feel"],
            },
            {
                "id": "vision_infections", "tier": 1, "topic": "associated hyperglycaemic symptoms",
                "value": "Vision goes slightly blurry at the end of the day, and a small cut on his shin took three weeks to heal.",
                "unlock": "Asked about vision, skin cuts healing, or infections/thrush.",
                "concepts": ["vision", "blur", "eye", "cut", "heal", "infect", "thrush", "itch", "skin", "weight"],
            },
            {
                "id": "red_flags_dka", "tier": 1, "topic": "red flags (DKA / HHS)",
                "value": "No nausea, no vomiting, no stomach pain, no confusion, and breathing feels normal.",
                "unlock": "Asked about vomiting, stomach pain, confusion, or deep fast breathing.",
                "concepts": ["vomit", "nausea", "stomach", "abdom", "confus", "breath", "dizzy", "faint"],
            },
            {
                "id": "diet_lifestyle", "tier": 2, "topic": "diet & lifestyle",
                "value": "Drinks three cans of sugary energy drinks on shift and eats fast food most evenings; lost 4 kg unintentionally in the last month.",
                "minimised": "I eat pretty normally, maybe a bit rushed at work.",
                "private": "your diet, sugary drinks, and recent weight loss",
                "followups": ["what do you eat", "sweet", "sugar", "energy drink", "soda", "weight", "lost weight", "how much", "~diet"],
                "unlock": "Asked specifically about diet, sugary drinks, or recent weight changes.",
                "concepts": ["diet", "eat", "food", "sugar", "sweet", "weight", "exercise", "lifestyle", "alcohol", "smok"],
            },
            {
                "id": "family_ice", "tier": 3, "topic": "family history & hidden fear",
                "value": "His older brother has Type 2 diabetes and lost a toe last year; he is terrified of needles and of losing his foot.",
                "private": "your brother's diabetes and your fear of needles or amputation",
                "cover": "I'm sure I just need some iron tablets or vitamins.",
                "worry_unlocks": True,
                "unlock": "Asked warmly about family history or what worries him most.",
                "concepts": ["worr", "concern", "scared", "afraid", "fear", "family", "brother", "parent", "diabet", "needle", "think it is"],
            },
        ],
        "vocabulary": {
            "understands": ["diabetes", "blood sugar", "thirst", "blurred vision", "weight loss"],
            "does_not_understand": ["polyuria", "polydipsia", "nocturia", "ketoacidosis", "hyperosmolar", "neuropathy", "retinopathy", "glycosuria"],
        },
    },
}


def _match_blueprint(condition: str) -> dict[str, Any] | None:
    low = (condition or "").lower()
    for key, bp in OSCE_BLUEPRINTS.items():
        if key in low or any(kw in low for kw in bp["keywords"]):
            return bp
    return None


def _generic_blueprint(condition: str, web_ref: dict[str, str], age: int, gender: str) -> dict[str, Any]:
    """Deterministic clinically structured OSCE fallback for any arbitrary condition."""
    cond_clean = (condition or "General medical complaint").strip()
    summary_hint = (web_ref.get("summary") or "").split(".")[0].strip()
    name = "Clara Richter" if gender == "female" else "Martin Keller"
    return {
        "id": _slug(cond_clean),
        "title": f"{cond_clean.title()} — OSCE History-Taking Case",
        "identity": {
            "name": name,
            "age": age,
            "sex": gender,
            "job": "office administrator",
            "family": "lives with partner",
            "home": "second-floor flat",
        },
        "setting": f"GP consultation clinic. Patient booked a visit regarding {cond_clean.lower()}.",
        "opening_line": "Hi doctor, I've not been feeling quite myself over the last couple of weeks and thought I should get checked out.",
        "true_condition_hidden": f"{cond_clean}. {summary_hint}. Never state a diagnosis.".strip(),
        "medical_record": {
            "triage_note": f"Booked routine GP review — patient reports non-specific symptoms over recent weeks.",
            "vitals": {"BP": "128/80 mmHg", "HR": "80 bpm", "RR": "16 /min", "SpO2": "98% RA", "Temp": "36.8 °C"},
            "prior_diagnoses": ["No major chronic conditions recorded"],
            "medications_on_file": ["No regular prescription medications on file"],
            "past_labs": ["Routine bloods (12 months ago): within normal limits"],
            "allergies": "NKDA (No known drug allergies)",
            "previous_visits": ["No GP visits recorded in the last 12 months."],
        },
        "facts": [
            {
                "id": "cc_main", "tier": 1, "topic": "presenting complaint",
                "value": f"Main symptoms consistent with {cond_clean.lower()}, building up over the past two weeks and interfering with daily routines.",
                "unlock": "Any open question about what brought them in or how they feel.",
                "concepts": ["what brings", "brings you", "symptom", "problem", "feel", "pain", "start", "when", "~bother"],
            },
            {
                "id": "timeline_pattern", "tier": 1, "topic": "onset & pattern",
                "value": "Started gradually about two weeks ago; worse toward the evening and slightly eased by rest.",
                "unlock": "Asked when it started, how it behaves, or what makes it better/worse.",
                "concepts": ["when", "start", "began", "how long", "worse", "better", "pattern", "rest"],
            },
            {
                "id": "red_flags", "tier": 1, "topic": "red flags & negatives",
                "value": "No high fever, no fainting, no unexplained bleeding, and no sudden severe deterioration.",
                "unlock": "Asked about fever, fainting, bleeding, or red-flag symptoms.",
                "concepts": ["fever", "faint", "dizzy", "bleed", "blood", "weight", "chest", "breath", "red flag"],
            },
            {
                "id": "self_treatment", "tier": 2, "topic": "self-medication & habits",
                "value": "Has been taking over-the-counter remedies daily for ten days without telling anyone and skipping meals due to work stress.",
                "minimised": "Just tried resting a bit and some pharmacy stuff.",
                "private": "what you've been taking from the pharmacy and your daily habits",
                "followups": ["how often", "how much", "which", "pharmacy", "tablet", "remedy", "every day", "~medicat"],
                "unlock": "Asked specifically about over-the-counter medicines or daily habits.",
                "concepts": ["medic", "tablet", "pill", "pharmacy", "over the counter", "smok", "alcohol", "stress", "diet"],
            },
            {
                "id": "ice_concern", "tier": 3, "topic": "ideas, concerns, expectations",
                "value": "Secretly worried this is something serious that will force them to take time off work or go to hospital.",
                "private": "what you're really afraid this could be",
                "cover": "Probably just run down from work, nothing major.",
                "worry_unlocks": True,
                "unlock": "Asked warmly about worries, concerns, or expectations.",
                "concepts": ["worr", "concern", "scared", "afraid", "fear", "expect", "hope", "think it is", "family"],
            },
        ],
        "vocabulary": {
            "understands": ["symptoms", "stress", "tablets", "blood test", "rest"],
            "does_not_understand": ["idiopathic", "aetiology", "prodromal", "differential", "comorbidity", "prophylaxis"],
        },
    }


# Downplayed wording when an author gives none: vague but never a denial ("nothing", "no") of a true fact,
# and never the same line for every topic (stress test: smoking and tablets both got "Nothing major").
_DOWNPLAY = [
    (("smok", "cigar", "tobacco", "vape"), "Now and then."),
    (("alcohol", "drink", "beer", "wine"), "The odd drink, like anyone."),
    (("medic", "tablet", "pill", "inhaler", "dose", "adheren"), "I take what the doctor gave me, mostly."),
    (("diet", "eat", "food", "sugar", "weight"), "I eat pretty normally, more or less."),
    (("work", "job", "stress", "shift"), "Work's busy, same as always."),
    (("sleep", "night"), "I sleep okay, mostly."),
    (("drug", "cannabis"), "Not really my thing, mostly."),
]


def _clinical(line: str) -> bool:
    """A chart note, not something a patient says ("Patient uses inhalers inconsistently": FHIR twin wave)."""
    low = line.lower().strip()
    return bool(re.match(r"(patient|pt\b|known|ex-?smoker|concerned|history of|reports|denies|no known)", low)
                or not re.search(r"\b(i|i'm|i've|i'd|my|me|just|bit|not|nothing|mostly|really|sometimes|now and then|usual|odd|few|couple|more or less|suppose|guess|fine|okay)\b", low))


def default_downplay(text: str) -> str:
    low = text.lower()
    # A negative or past habit is not downplayed into a present one (FHIR twins: a never-smoker said
    # "Now and then I smoke" because the smoking default ignored the value).
    if re.search(r"never|non-?smoker|does not|doesn't|no history|denies|none\b|teetotal|abstain", low):
        return "Not really, no."
    if re.search(r"ex-?smoker|former|quit|stopped|gave up|used to", low):
        return "Used to, a bit. Not now."
    return next((line for keys, line in _DOWNPLAY if any(k in low for k in keys)), "A bit, I suppose. Hard to say.")


def normalize_case(raw: dict[str, Any]) -> dict[str, Any]:
    """Ensure any generated or teacher-edited case strictly conforms to the VIP engine schema."""
    cid = _slug(raw.get("id") or raw.get("title") or f"case_{int(time.time()) % 10000}")
    ident = raw.get("identity") or {}
    identity = {
        "name": str(ident.get("name") or "Simulated Patient").strip(),
        "age": max(18, min(92, int(ident.get("age") or 48))),
        "sex": str(ident.get("sex") or ident.get("gender") or "female").strip().lower(),
        "job": str(ident.get("job") or "office worker").strip(),
        "family": str(ident.get("family") or "lives locally").strip(),
        "home": str(ident.get("home") or "flat").strip(),
    }

    facts_out: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, f in enumerate(raw.get("facts") or []):
        fid = _slug(f.get("id") or f.get("topic") or f"fact_{idx + 1}")
        if fid in seen_ids:
            fid = f"{fid}_{idx + 1}"
        seen_ids.add(fid)
        tier = int(f.get("tier") or 1)
        tier = 1 if tier < 1 else (3 if tier > 3 else tier)
        topic = str(f.get("topic") or "clinical detail").strip()
        value = str(f.get("value") or "").strip()
        if not value:
            continue
        unlock = str(f.get("unlock") or f"Asked about {topic}.").strip()
        concepts = [str(c).strip().lower() for c in (f.get("concepts") or []) if str(c).strip()]
        if not concepts:
            concepts = [w for w in re.findall(r"[a-z]{4,}", topic.lower())[:4]] or ["symptom"]
        item: dict[str, Any] = {
            "id": fid,
            "tier": tier,
            "topic": topic,
            "value": value,
            "unlock": unlock,
            "concepts": concepts,
        }
        if tier == 2:
            mini = str(f.get("minimised") or "").strip()
            # Ensure minimised never introduces numbers absent from value (engine.lint_case rule)
            if mini and not (engine.numbers(mini) <= engine.numbers(value)):
                # Keep the author's topic-specific wording and drop only the stray numbers (FHIR twins: whole
                # lines were swapped for generic defaults, an allergy fact even got a diet line).
                extra = engine.numbers(mini) - engine.numbers(value)
                mini = re.sub(r"\b(\d+(?:\.\d+)?|" + "|".join(k for k, v in engine.WORDNUM.items() if v in extra) + r")\b",
                              lambda m: m.group(0) if engine.WORDNUM.get(m.group(0).lower(), m.group(0)) not in extra else "a few",
                              mini, flags=re.I) if extra else mini
            if not mini or not (engine.numbers(mini) <= engine.numbers(value)) or _clinical(mini):
                mini = default_downplay(topic + " " + value)
            item["minimised"] = mini
            item["private"] = str(f.get("private") or f"your {topic}").strip()
            fups = [str(x).strip().lower() for x in (f.get("followups") or []) if str(x).strip()]
            item["followups"] = fups or ["how often", "how much", "specifically", "~describe"]
        elif tier == 3:
            cover = str(f.get("cover") or "").strip()
            if not cover or not (engine.numbers(cover) <= engine.numbers(value)) or _clinical(cover):
                cover = "I'd rather not get into all that right now."
            item["cover"] = cover
            item["private"] = str(f.get("private") or f"your {topic}").strip()
            if f.get("worry_unlocks", True):
                item["worry_unlocks"] = True
        facts_out.append(item)

    vocab_in = raw.get("vocabulary") or {}
    vocab = {
        "understands": [str(w).strip() for w in (vocab_in.get("understands") or ["pain", "tablets", "tired"]) if str(w).strip()],
        "does_not_understand": [str(w).strip() for w in (vocab_in.get("does_not_understand") or ["dyspnoea", "aetiology", "comorbidity"]) if str(w).strip()],
    }

    mr_in = raw.get("medical_record") or {}
    medical_record = {
        "triage_note": str(mr_in.get("triage_note") or "Routine appointment booked. Alert and oriented.").strip(),
        "vitals": dict(mr_in.get("vitals") or {"BP": "126/80 mmHg", "HR": "78 bpm", "SpO2": "98% RA", "Temp": "36.7 °C"}),
        "prior_diagnoses": [str(x).strip() for x in (mr_in.get("prior_diagnoses") or []) if str(x).strip()],
        "medications_on_file": [str(x).strip() for x in (mr_in.get("medications_on_file") or []) if str(x).strip()],
        "past_labs": [str(x).strip() for x in (mr_in.get("past_labs") or []) if str(x).strip()],
        "allergies": str(mr_in.get("allergies") or "NKDA (No known drug allergies)").strip(),
        "previous_visits": [str(x).strip() for x in (mr_in.get("previous_visits") or []) if str(x).strip()],
    }

    case_out = {
        "id": cid,
        "title": str(raw.get("title") or cid.replace("_", " ").title()).strip(),
        "identity": identity,
        "setting": str(raw.get("setting") or "GP consultation clinic.").strip(),
        "opening_line": str(raw.get("opening_line") or "Hi doctor, thanks for seeing me today.").strip(),
        "true_condition_hidden": str(raw.get("true_condition_hidden") or "Never state a diagnosis.").strip(),
        "medical_record": medical_record,
        "facts": facts_out,
        "vocabulary": vocab,
        "unknown_policy": str(raw.get("unknown_policy") or _DEFAULT_UNKNOWN),
        "unknown_policy_gated": str(raw.get("unknown_policy_gated") or _DEFAULT_UNKNOWN_GATED),
        "source_reference": raw.get("source_reference") or {},
        "custom": True,
    }
    return case_out


async def generate_case_ledger(
    condition: str,
    *,
    age: int = 44,
    gender: str = "female",
    scrape_web: bool = True,
) -> dict[str, Any]:
    """Automatically generate a clinically grounded, lint-clean VIP Case Ledger."""
    web_ref = fetch_clinical_reference(condition) if scrape_web else {"source": "osce_library", "title": condition, "summary": "", "url": ""}
    bp = _match_blueprint(condition)

    # Use live LLM synthesis when a real key is configured and no exact curated blueprint matches
    if not llm.text_fake() and not bp:
        sys_prompt = (
            "You are a senior medical school OSCE case author designing a Virtual Interview Patient case ledger.\n"
            "Return ONLY valid JSON with keys: id, title, identity {name, age, sex, job, family, home}, setting, "
            "opening_line (vague lay opening), true_condition_hidden, medical_record {triage_note, vitals {BP, HR, RR, SpO2, Temp}, "
            "prior_diagnoses [], medications_on_file [], past_labs [], allergies, previous_visits []} (NO spoilers of hidden tier 2/3 facts!), "
            "facts (6 items: 3 tier-1, 2 tier-2 with minimised/private/followups, 1 tier-3 hidden fear with cover/private/worry_unlocks=true; "
            "each fact has id, tier, topic, value, unlock, concepts [lowercase trigger stems]), and vocabulary {understands [], does_not_understand []}.\n"
            "Rule: minimised and cover lines must NEVER contain numbers that are not in value."
        )
        user_msg = (
            f"Condition/topic: {condition}\nTarget patient: {age}-year-old {gender}.\n"
            + (f"Scraped clinical reference ({web_ref['source']}): {web_ref['summary']}" if web_ref.get("summary") else "")
        )
        try:
            generated = await llm.chat_json(sys_prompt, [{"role": "user", "content": user_msg}], temperature=0.4, max_tokens=1600)
            if isinstance(generated, dict) and generated.get("facts"):
                generated["source_reference"] = web_ref
                case = normalize_case(generated)
                return {"case": case, "lint": engine.lint_case(case), "reference": web_ref}
        except Exception:
            pass

    base = json.loads(json.dumps(bp)) if bp else _generic_blueprint(condition, web_ref, age, gender)
    if bp:
        base["id"] = _slug(condition) if _slug(condition) not in ("chest_pain", "heart_failure") else f"{_slug(condition)}_custom"
    base["source_reference"] = web_ref
    case = normalize_case(base)
    return {"case": case, "lint": engine.lint_case(case), "reference": web_ref}
