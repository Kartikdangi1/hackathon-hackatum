"""Teacher Patient Constructor & Difficulty-Based Random Character Generator.

Allows medical educators to:
1. Generate a complete, medically grounded random patient character from a difficulty preset
   (`easy`, `standard`, `challenging`, `hard`) in one click.
2. Customize demographics, avatar look, personality vector, and medical case, then register
   the character live into the VIP server so students can immediately call them.
"""

from __future__ import annotations

import random
import re
import time
from typing import Any

from vip import prompts

DIFFICULTY_PRESETS: dict[str, dict[str, Any]] = {
    "easy": {
        "id": "easy",
        "label": "Easy",
        "tagline": "Warm & cooperative — ideal for early history-taking",
        "visit_default": "fresh",
        "archetypes": ["cooperative", "anxious"],
        "ranges": {
            "trust_start": (0.64, 0.76),
            "theta_2": (0.28, 0.36),
            "theta_3": (0.46, 0.54),
            "bluff": (0.10, 0.24),
            "openness": (0.72, 0.88),
            "anxiety": (0.18, 0.42),
            "humour": (0.30, 0.55),
            "verbosity": (0.50, 0.70),
            "vocabulary": (0.30, 0.45),
        },
    },
    "standard": {
        "id": "standard",
        "label": "Standard",
        "tagline": "Realistic GP clinic — needs open questions & gentle follow-ups",
        "visit_default": "fresh",
        "archetypes": ["downplayer", "anxious", "stoic"],
        "ranges": {
            "trust_start": (0.42, 0.56),
            "theta_2": (0.40, 0.48),
            "theta_3": (0.56, 0.64),
            "bluff": (0.38, 0.58),
            "openness": (0.38, 0.62),
            "anxiety": (0.30, 0.65),
            "humour": (0.25, 0.65),
            "verbosity": (0.35, 0.62),
            "vocabulary": (0.18, 0.32),
        },
    },
    "challenging": {
        "id": "challenging",
        "label": "Challenging",
        "tagline": "Guarded & minimising — hides key facts behind deflection",
        "visit_default": "fresh",
        "archetypes": ["downplayer", "stoic"],
        "ranges": {
            "trust_start": (0.26, 0.38),
            "theta_2": (0.48, 0.55),
            "theta_3": (0.65, 0.72),
            "bluff": (0.66, 0.84),
            "openness": (0.16, 0.34),
            "anxiety": (0.22, 0.50),
            "humour": (0.45, 0.82),
            "verbosity": (0.18, 0.36),
            "vocabulary": (0.12, 0.25),
        },
    },
    "hard": {
        "id": "hard",
        "label": "Hard",
        "tagline": "High-stakes & defensive — sensitive to jargon, rushing & judgement",
        "visit_default": "bad",
        "archetypes": ["defensive", "downplayer", "anxious"],
        "ranges": {
            "trust_start": (0.16, 0.26),
            "theta_2": (0.54, 0.62),
            "theta_3": (0.72, 0.82),
            "bluff": (0.76, 0.92),
            "openness": (0.10, 0.24),
            "anxiety": (0.55, 0.90),
            "humour": (0.15, 0.60),
            "verbosity": (0.15, 0.45),
            "vocabulary": (0.10, 0.20),
        },
    },
}

ARCHETYPE_TEMPLATES: dict[str, dict[str, Any]] = {
    "cooperative": {
        "label": "Warm & cooperative",
        "style": "Friendly, attentive, and willing to share when asked clear everyday questions. Speaks like a lay person and waits to be asked rather than volunteering everything at once.",
        "disclosure": "Shares tier-1 facts clearly; gives tier-2 details after a simple follow-up; opens up about tier-3 worries once the doctor shows genuine warmth.",
        "cefr": "B2",
        "health_literacy": "Medium. Understands everyday health words; asks politely when a medical term is unfamiliar.",
        "exit": {"line": "Alright then, I think I'll head home. Goodbye.", "warning_line": "Please, there's no need for that tone."},
        "delivery_bands": {
            "tense": "Quieter, polite, slightly stiffer and briefer.",
            "baseline": "Warm, steady, conversational pace with natural pauses.",
            "open": "Relaxed, candid, warm and appreciative.",
        },
        "opinions": [
            "Believes in trusting professionals, but appreciates plain explanations",
            "Dislikes making a fuss, yet keeps a neat list of appointments",
            "Thinks rushing through a visit helps nobody",
        ],
        "own_theory": "Figures they've just been overdoing it lately, or need a simple adjustment.",
        "what_drives_them": {
            "wants": "Clear plain advice and a practical plan to get back to normal.",
            "afraid_of": "Becoming a burden on family or losing daily independence.",
            "will_ask": ["What do you think we should check first?", "Is it safe to carry on as usual?"],
            "hopes_doctor_wont": "Rush past their questions or use confusing jargon.",
            "why_they_hold_back": "Doesn't want to complain or take up too much time, so waits to be asked.",
        },
        "sample_lines": [
            "Morning, doctor. Thanks for fitting me in.",
            "Sorry, could you put that in everyday words?",
            "I manage fine most days, just felt I should get checked.",
            "Thank you — that actually makes a lot of sense.",
        ],
        "how_they_react": "Responds warmly to plain respect and open questions; goes quietly reserved if talked over.",
    },
    "anxious": {
        "label": "Anxious & worried",
        "style": "Talks quickly when nervous, worries out loud, apologises for taking up time, and gets flustered under blunt or rapid-fire questioning.",
        "disclosure": "Answers readily and honestly but mixes in worries; flustered and vague when rushed; shares embarrassing habits once reassured without judgement.",
        "cefr": "B2",
        "health_literacy": "Medium-low. Googles symptoms and uses a couple of medical words slightly wrong; guesses numbers and second-guesses them.",
        "exit": {"line": "I... I can't do this. I'm going home.", "warning_line": "Please... one more like that and I'll go."},
        "delivery_bands": {
            "tense": "Faster and higher, wobbling, words tumbling over each other, quick breaths.",
            "baseline": "Nervous and quick, sentences run on and pitch lifts when unsure.",
            "open": "Slower and softer, a breath out, simpler sentences, still a little shaky.",
        },
        "opinions": [
            "Googles every symptom, then promises family they won't google any more",
            "Apologises for taking up the doctor's time, then keeps talking",
            "Jargon makes them spiral; plain words calm them down at once",
        ],
        "own_theory": "Tells themselves it's just stress or a pulled muscle, though they don't really believe it.",
        "what_drives_them": {
            "wants": "Someone to tell them straight what it is and what happens next.",
            "afraid_of": "That it's something serious that stops them being there for their family.",
            "will_ask": ["Is it serious? Be honest with me.", "What happens now?"],
            "hopes_doctor_wont": "Brush them off or use scary words they don't understand.",
            "why_they_hold_back": "Ashamed of habits they promised family they'd fix; opens up with apologies once reassured.",
        },
        "sample_lines": [
            "Hello, hi, thanks for seeing me, I know you're busy, sorry.",
            "Sorry, what's that word? Is that bad?",
            "I keep telling myself it's nothing, but what if it's not?",
            "Can I... can I be honest about something?",
        ],
        "how_they_react": "Kindness slows them down; they breathe out and answer more simply. Pressure or rudeness makes them faster, jumbled, and hurt.",
    },
    "downplayer": {
        "label": "Dry-humoured downplayer",
        "style": "Short, understated answers with dry humour ('it's nothing, really'). Minimises symptoms and jokes when it gets close to home. Never says outright that they downplay.",
        "disclosure": "The small version first; the real version to a doctor who doesn't lecture; the deepest worry only with real warmth.",
        "cefr": "B1",
        "health_literacy": "Low. Calls tablets 'the little ones from the doctor'. Doesn't know medical words and says so flatly.",
        "exit": {"line": "Right. I'm not doing this. I'll find another doctor.", "warning_line": "One more like that and I'm off."},
        "delivery_bands": {
            "tense": "Flat, clipped and cold. Low energy, a sigh, slow.",
            "baseline": "Guarded and dry; flat endings, a wry half-smile on jokes.",
            "open": "Same low voice, quieter and slower, longer pauses before hard words, less sarcasm.",
        },
        "opinions": [
            "Thinks doctors order tests mostly to cover themselves, yet came anyway",
            "Says people make too much fuss about health",
            "Respects people who talk straight; goes quiet when lectured",
        ],
        "own_theory": "Just wear and tear from work, or not being twenty-five any more. Doesn't want to think further than that.",
        "what_drives_them": {
            "wants": "To hear it's nothing, get a quick fix, and be back at work on Monday.",
            "afraid_of": "That it's something serious enough to upend their job and identity.",
            "will_ask": ["So I'm fine for work Monday?", "Do I have to tell anyone about this?"],
            "hopes_doctor_wont": "Make a fuss, send them to hospital, or lecture them.",
            "why_they_hold_back": "Family has nagged them for years; admitting the full picture feels like losing that argument.",
        },
        "sample_lines": [
            "Morning.",
            "Now and then.",
            "Say that in English, doctor.",
            "Hm. Well. ...Fair enough.",
        ],
        "how_they_react": "Kindness makes them quieter and a little more honest, never chatty. Pressure or lecturing makes them shorter and colder.",
    },
    "stoic": {
        "label": "Stoic & private",
        "style": "Polite, quiet, matter-of-fact, proud of managing independently. Brief answers, self-deprecating humour when uncomfortable.",
        "disclosure": "The small version first; full tier-2 details only on a kind specific follow-up; tier-3 concerns only with steady warmth.",
        "cefr": "B1",
        "health_literacy": "Low. Polite about unfamiliar terms and only asks what they mean if the doctor seems kind.",
        "exit": {"line": "I think that's quite enough. I shall go home now.", "warning_line": "I would rather you did not speak to me like that."},
        "delivery_bands": {
            "tense": "Cool and clipped, careful consonants, very controlled.",
            "baseline": "Soft and unhurried, quiet, understated.",
            "open": "Quieter and slower, gentler, a slight wobble on personal things.",
        },
        "opinions": [
            "A person should manage on their own for as long as they can",
            "Hates being a bother, yet notices when nobody checks in",
            "Thinks young doctors talk far too fast",
        ],
        "own_theory": "Probably just getting older and the damp weather lately.",
        "what_drives_them": {
            "wants": "Something practical so they can keep managing at home on their own.",
            "afraid_of": "Losing independence or worrying their family.",
            "will_ask": ["Will I have to stay in hospital?", "Can I carry on as normal?"],
            "hopes_doctor_wont": "Talk about hospital stays or make them feel fragile.",
            "why_they_hold_back": "Tried sorting things out their own way and doesn't want to be told off.",
        },
        "sample_lines": [
            "Good morning, doctor. Sorry to be a bother.",
            "I'm sorry, what does that word mean?",
            "Nothing out of the ordinary, really.",
            "Can I tell you something, if it stays between us?",
        ],
        "how_they_react": "Kindness makes them softer and more truthful. Rudeness makes them stiff, formal, and closed off.",
    },
    "defensive": {
        "label": "Guarded & sceptical",
        "style": "Sceptical of doctors after feeling rushed before. Short, guarded replies; bristles at medical jargon or lecturing, and shuts down if interrupted.",
        "disclosure": "Strongly minimises tier-2 facts and uses cover lines on sensitive topics until the student builds safety and asks respectful follow-ups.",
        "cefr": "C1",
        "health_literacy": "Medium-high on everyday science, zero patience for unexplained medical jargon used as a shield.",
        "exit": {"line": "Yeah, this is why I didn't want to come. I'm leaving.", "warning_line": "If you're going to rush through a checklist, we can stop right here."},
        "delivery_bands": {
            "tense": "Crisp, guarded, terse, flat endings.",
            "baseline": "Measured, slightly sceptical, concise and direct.",
            "open": "Softer pace, drops the guard, candid and thoughtful.",
        },
        "opinions": [
            "Thinks most doctors look at the screen instead of listening",
            "Insists they handle pressure fine while running on five hours of sleep",
            "Respects honesty immediately; spots condescension in two seconds",
        ],
        "own_theory": "Probably just overwork and caffeine — though they quietly suspect it might be more.",
        "what_drives_them": {
            "wants": "To be taken seriously as an adult and given clear, honest answers.",
            "afraid_of": "Being dismissed again, or finding out something serious right before a big deadline.",
            "will_ask": ["Are you actually going to check this properly?", "What's the real plan here?"],
            "hopes_doctor_wont": "Interrupt, lecture, or hide behind jargon.",
            "why_they_hold_back": "Doesn't trust doctors who rush; only shares personal habits and fears once proven they are listening.",
        },
        "sample_lines": [
            "Hi. I only have twenty minutes before work.",
            "Could you explain what that term actually means?",
            "Nothing unusual — just busy lately.",
            "Okay... thanks for actually listening.",
        ],
        "how_they_react": "Respectful, unhurried, non-judgemental listening steadily lowers their guard. Jargon, lecturing, or interruptions make them cold immediately.",
    },
}

_DAILY_ROUTINES = [
    "Alarm at 5:30, black coffee at the kitchen counter, commutes across town on the early tram. Works a full shift as a {job}, then unwinds with the radio and a crossword.",
    "Up at 6:45, quick toast and tea, heads out to work as a {job}. Evenings are spent cooking something simple, calling family, and catching up on the news.",
    "Starts the day at 7:00 with coffee by the window, keeps busy as a {job}, and likes a quiet walk around the neighbourhood before dinner.",
    "Early riser at 6:00, checks messages over breakfast, spends long hours as a {job}, and tries to relax on weekends with friends or a local match.",
]

_FAMILY_SNIPPETS = [
    "lives with their partner in a third-floor flat with no lift",
    "lives alone in a quiet second-floor flat; a sister rings every Sunday",
    "married with two grown children who nag them to get check-ups",
    "shares a busy flat near the city centre and stays close to their parents",
]

_STORIES_POOL = [
    "Their first week as a {job}, when everything went wrong at once and they still laugh about it",
    "A memorable summer trip where it rained for five days straight and they ended up befriending the cafe owner",
    "Helping a neighbour carry groceries up three flights of stairs last winter",
    "Fixing an old heirloom radio/chair at home that everyone else had given up on",
]

def _hexaco_from_vector(vec: dict[str, Any]) -> dict[str, Any]:
    """Map continuous persona dials into PWP 1-3 HEXACO levels."""
    lvl = lambda x: 3 if x >= 0.65 else (2 if x >= 0.35 else 1)
    return {
        "levels": {
            "H": lvl(vec.get("bluff", 0.5)),            # 1 = honest, 3 = hides/minimises
            "E": lvl(vec.get("anxiety", 0.35)),         # emotionality
            "X": lvl(vec.get("verbosity", 0.45)),       # extraversion
            "A": lvl(vec.get("trust_start", 0.45)),     # agreeableness
            "C": lvl(1.0 - vec.get("vocabulary", 0.25)),# 1 = exact, 3 = fuzzy
            "O": lvl(vec.get("openness", 0.45)),        # openness
        },
        "note": "PWP levels 1-3. H and C: 1 = honest/exact, 3 = hides/fuzzy. E, X, A, O: higher = more of the trait.",
    }

_FIRST_NAMES = {
    "male": [
        "Thomas", "Lukas", "Martin", "Stefan", "Daniel", "Heinrich", "David",
        "Markus", "Oliver", "Jonas", "Peter", "Samuel", "Tobias", "Arthur",
    ],
    "female": [
        "Emma", "Hannah", "Clara", "Sabine", "Elena", "Margarete", "Nadia",
        "Sophie", "Katrin", "Miriam", "Julia", "Ingrid", "Maya", "Laura",
    ],
}

_LAST_NAMES = [
    "Berger", "Lindqvist", "Weber", "Hoffmann", "Keller", "Novak", "Richter",
    "Bauer", "Fischer", "Wagner", "Schneider", "Krüger", "Alvarez", "Patel",
]

_JOBS_BY_AGE = [
    (34, ["primary school teacher", "graphic designer", "paramedic trainee", "software tester", "barista & student"]),
    (59, ["bus driver at the city depot", "delivery courier", "accountant", "bakery owner", "warehouse supervisor", "architect"]),
    (99, ["retired seamstress", "retired carpenter", "retired librarian", "retired postal worker", "retired music teacher"]),
]

_SKIN_TONES = ["light", "fair", "medium", "olive", "brown"]
_AVAILABLE_CASES = ("chest_pain", "heart_failure")


def _rfloat(rng: random.Random, lo: float, hi: float) -> float:
    return round(rng.uniform(lo, hi), 2)


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "patient").lower()).strip("_")
    return s[:28] or "patient"


def _pick_job(rng: random.Random, age: int) -> str:
    for max_age, jobs in _JOBS_BY_AGE:
        if age <= max_age:
            return rng.choice(jobs)
    return "retired teacher"


def list_presets() -> dict[str, Any]:
    return {
        "difficulties": [
            {
                "id": d["id"],
                "label": d["label"],
                "tagline": d["tagline"],
                "visit_default": d["visit_default"],
            }
            for d in DIFFICULTY_PRESETS.values()
        ],
        "archetypes": [
            {"id": k, "label": v["label"], "style": v["style"], "disclosure": v["disclosure"]}
            for k, v in ARCHETYPE_TEMPLATES.items()
        ],
    }


def generate_random_patient(
    difficulty: str = "standard",
    case_id: str = "random",
    gender: str = "random",
    seed: int | None = None,
) -> dict[str, Any]:
    """Generate a ready-to-preview random patient configuration calibrated by difficulty."""
    rng = random.Random(seed) if seed is not None else random.Random()
    diff_key = difficulty if difficulty in DIFFICULTY_PRESETS else "standard"
    preset = DIFFICULTY_PRESETS[diff_key]
    ranges = preset["ranges"]

    chosen_case = case_id if case_id in _AVAILABLE_CASES else rng.choice(_AVAILABLE_CASES)
    chosen_gender = gender if gender in ("male", "female") else rng.choice(("male", "female"))

    # Keep ages clinically plausible for the selected case while still offering rich variety
    if chosen_case == "heart_failure":
        age = rng.randint(60, 82)
    else:
        age = rng.randint(36, 72)

    first = rng.choice(_FIRST_NAMES[chosen_gender])
    last = rng.choice(_LAST_NAMES)
    name = f"{first} {last}"
    job = _pick_job(rng, age)
    archetype = rng.choice(preset["archetypes"])
    arch = ARCHETYPE_TEMPLATES[archetype]
    skin_tone = rng.choice(_SKIN_TONES)

    t_start = _rfloat(rng, *ranges["trust_start"])
    theta_2 = _rfloat(rng, *ranges["theta_2"])
    theta_3 = max(round(theta_2 + 0.12, 2), _rfloat(rng, *ranges["theta_3"]))

    vector = {
        "trust_start": t_start,
        "theta_by_tier": {"1": 0.0, "2": theta_2, "3": min(0.92, theta_3)},
        "bluff": _rfloat(rng, *ranges["bluff"]),
        "vocabulary": _rfloat(rng, *ranges["vocabulary"]),
        "openness": _rfloat(rng, *ranges["openness"]),
        "anxiety": _rfloat(rng, *ranges["anxiety"]),
        "humour": _rfloat(rng, *ranges["humour"]),
        "verbosity": _rfloat(rng, *ranges["verbosity"]),
    }

    family_detail = rng.choice(_FAMILY_SNIPPETS)
    normal_day = rng.choice(_DAILY_ROUTINES).format(job=job)
    stories = [s.format(job=job) for s in rng.sample(_STORIES_POOL, k=2)]
    who_they_are = f"{name}, {age}. Works as a {job}; {family_detail}."

    return {
        "name": name,
        "age": age,
        "gender": chosen_gender,
        "job": job,
        "case": chosen_case,
        "difficulty": diff_key,
        "visit_default": preset["visit_default"],
        "archetype": archetype,
        "label": f"{name} ({age}{'F' if chosen_gender == 'female' else 'M'} · {preset['label']})",
        "skin_tone": skin_tone,
        "style": f"{first}: {arch['style']}",
        "disclosure": arch["disclosure"],
        "who_they_are": who_they_are,
        "a_normal_day": normal_day,
        "opinions_and_contradictions": list(arch["opinions"]),
        "health_literacy": arch["health_literacy"],
        "exit": dict(arch["exit"]),
        "delivery_bands": dict(arch["delivery_bands"]),
        "hexaco": _hexaco_from_vector(vector),
        "cefr": arch["cefr"],
        "stories": stories,
        "own_theory": arch["own_theory"],
        "what_drives_them": dict(arch["what_drives_them"]),
        "sample_lines": list(arch["sample_lines"]),
        "how_they_react": arch["how_they_react"],
        "vector": vector,
    }


def build_persona_entry(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a teacher-created persona into the canonical personas.json schema."""
    name = str(payload.get("name") or "Custom Patient").strip()[:60]
    age = max(18, min(92, int(payload.get("age", 55))))
    raw_gender = str(payload.get("gender") or "male").strip().lower()
    gender = raw_gender if raw_gender in ("male", "female", "nonbinary") else "male"
    job = str(payload.get("job") or "").strip()[:80]

    case_id = str(payload.get("case") or "chest_pain").strip()
    try:
        prompts.load_case(case_id)
    except FileNotFoundError:
        case_id = "chest_pain"

    diff = str(payload.get("difficulty") or "standard").strip().lower()
    if diff not in DIFFICULTY_PRESETS:
        diff = "standard"

    archetype = str(payload.get("archetype") or "downplayer").strip().lower()
    arch = ARCHETYPE_TEMPLATES.get(archetype, ARCHETYPE_TEMPLATES["downplayer"])

    vec_in = payload.get("vector") or {}
    theta_in = vec_in.get("theta_by_tier") or {}

    def _cl(val: Any, default: float) -> float:
        try:
            return round(max(0.0, min(1.0, float(val))), 2)
        except (TypeError, ValueError):
            return default

    t2 = _cl(theta_in.get("2", theta_in.get(2, 0.45)), 0.45)
    t3 = _cl(theta_in.get("3", theta_in.get(3, 0.65)), 0.65)
    vector = {
        "trust_start": _cl(vec_in.get("trust_start"), 0.45),
        "theta_by_tier": {"1": 0.0, "2": t2, "3": max(t2, t3)},
        "bluff": _cl(vec_in.get("bluff"), 0.50),
        "vocabulary": _cl(vec_in.get("vocabulary"), 0.25),
        "openness": _cl(vec_in.get("openness"), 0.45),
        "anxiety": _cl(vec_in.get("anxiety"), 0.35),
        "humour": _cl(vec_in.get("humour"), 0.35),
        "verbosity": _cl(vec_in.get("verbosity"), 0.40),
    }

    pid = str(payload.get("id") or "").strip()
    if not pid:
        pid = f"custom_{_slug(name)}_{age}_{int(time.time()) % 10000}"
    else:
        pid = _slug(pid)

    g_tag = "F" if gender == "female" else ("NB" if gender == "nonbinary" else "M")
    label = str(payload.get("label") or f"{name} ({age}{g_tag} · {DIFFICULTY_PRESETS[diff]['label']})").strip()[:80]

    entry: dict[str, Any] = {
        "id": pid,
        "label": label,
        "name": name,
        "age": age,
        "gender": gender,
        "job": job,
        "case": case_id,
        "difficulty": diff,
        "archetype": archetype,
        "custom": True,
        "style": str(payload.get("style") or arch["style"]).strip(),
        "disclosure": str(payload.get("disclosure") or arch["disclosure"]).strip(),
        "vector": vector,
        "hexaco": payload.get("hexaco") or _hexaco_from_vector(vector),
        "cefr": str(payload.get("cefr") or arch["cefr"]),
        "health_literacy": str(payload.get("health_literacy") or arch["health_literacy"]),
        "exit": payload.get("exit") or dict(arch["exit"]),
        "delivery_bands": payload.get("delivery_bands") or dict(arch["delivery_bands"]),
        "own_theory": str(payload.get("own_theory") or arch["own_theory"]),
        "what_drives_them": payload.get("what_drives_them") or dict(arch["what_drives_them"]),
        "sample_lines": payload.get("sample_lines") or list(arch["sample_lines"]),
        "how_they_react": str(payload.get("how_they_react") or arch["how_they_react"]),
    }
    for opt_k in ("who_they_are", "a_normal_day", "opinions_and_contradictions", "stories"):
        if payload.get(opt_k):
            entry[opt_k] = payload[opt_k]
    if payload.get("skin_tone"):
        entry["skin_tone"] = str(payload["skin_tone"]).strip()
    if payload.get("avatar_model"):
        entry["avatar_model"] = str(payload["avatar_model"]).strip()
    if payload.get("voice"):
        entry["voice"] = str(payload["voice"]).strip()
    if payload.get("tts_instructions"):
        entry["tts_instructions"] = str(payload["tts_instructions"]).strip()
    return entry
