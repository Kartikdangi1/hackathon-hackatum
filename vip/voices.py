"""Voice profiles: a distinct, stable voice per patient plus small per-reply variation.

Two layers, both data-driven (vip/data/voice_catalog.json + personas.json):

* **Identity (per persona, stable all visit):** base voice, base playback ``speed``, and written
  notes on age, accent and timbre. Chosen automatically from age, gender and traits, so a new
  patient needs no voice settings; any of them can be set by hand in personas.json.
* **Micro-variation (per reply):** pace, energy, pitch range, breath and voice quality, driven by
  arousal (anxiety rising), fatigue (late in the visit), trust, and a slow random drift, so that
  neighbouring replies differ a little but never jump.

No latency: identity goes into the session config once; variation rides in the delivery directive
that is already sent before each reply. Docs: docs/04-plan/voice-diversity.md.
"""

from __future__ import annotations

import hashlib
import json
import random
from functools import lru_cache
from pathlib import Path

from vip import prompts

DATA = Path(__file__).resolve().parent / "data"
API_SPEED = (0.25, 1.5)    # accepted by the realtime API (verified 2026-11-28)
BASE_SPEED = (0.90, 1.10)  # automatic range: speed changes playback only, so stay near 1
REPLY_SPEED = (0.88, 1.12)
IDENTITY_HEADER = "\n\nYOUR VOICE (the same for the whole visit; per-reply notes only shift it slightly)\n"


def _clamp(v: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, v))


@lru_cache(maxsize=1)
def catalog() -> dict:
    return json.loads((DATA / "voice_catalog.json").read_text(encoding="utf-8"))


def _hash(*parts: str) -> int:
    """Stable across processes (unlike hash()), so a patient keeps one voice."""
    return int.from_bytes(hashlib.sha256("|".join(parts).encode()).digest()[:8], "big")


def _gender(raw: str) -> str:
    g = str(raw).strip().lower()
    if g in ("female", "f", "woman"):
        return "female"
    return "male" if g in ("male", "m", "man") else "neutral"


def age_band(age: float) -> dict:
    return next(b for b in catalog()["age_bands"] if age <= b["max_age"])


@lru_cache(maxsize=1)
def _voice_traits_raw() -> dict:
    path = DATA / "voice_traits.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _dials(p: dict) -> dict:
    """The persona's traits as delivery sees them: voice_traits.json <- persona <- persona.vector."""
    base = _voice_traits_raw()
    return {"age": 58, "gender": "male", "anxiety": 0.3, "openness": 0.4,
            **base.get(p["id"], {}), **p, **p.get("vector", {})}


def choose_voice(d: dict, used: dict[str, int], avoid: set[str]) -> str:
    """Best-fitting voice of the right gender, preferring voices no other persona has."""
    voices, gender = catalog()["voices"], _gender(d["gender"])
    pool = [v for v, c in voices.items() if gender == "neutral" or c["gender"] == gender]

    def cost(v: str) -> tuple:
        c = voices[v]
        fit = (abs(c["age"] - d["age"]) / 20 + abs(c["energy"] - d["anxiety"])
               + 0.5 * abs(c["warmth"] - d["openness"]))
        # Reuse and clashing with the AI doctor's voice cost more than any fit difference.
        return (used.get(v, 0) * 10 + (5 if v in avoid else 0) + fit, _hash(d["id"], v))

    return min(pool, key=cost)


def _identity(d: dict, own: dict) -> dict:
    """Age, accent and timbre notes; picked by a hash of the id, any of them settable by hand."""
    pools = catalog()["timbre"]
    notes = {k: opts[_hash(d["id"], k) % len(opts)] for k, opts in pools.items()}
    accents = catalog().get("accents") or [catalog()["default_accent"]]
    notes["accent"] = accents[_hash(d["id"], "accent") % len(accents)]
    notes.update(own)
    noun = {"male": "man", "female": "woman"}.get(_gender(d["gender"]), "person")
    notes["who"] = f"A {int(d['age'])}-year-old {noun}"
    notes["age_note"] = own.get("age_note", age_band(d["age"])["note"])
    return notes


def identity_text(n: dict) -> str:
    return (f"{n['who']}: {n['age_note']}. Accent: {n['accent']}. Timbre: {n['texture']}; "
            f"{n['register']}; {n['habit']}.")


def base_speed(d: dict) -> float:
    if d.get("speed") is not None:
        return round(_clamp(float(d["speed"]), *API_SPEED), 2)
    own = (_hash(d["id"], "speed") % 7 - 3) / 100 * 0.5  # -0.015 .. +0.015, personal tempo
    v = 1.0 + 0.10 * (d["anxiety"] - 0.5) + age_band(d["age"])["speed"] + own
    return round(_clamp(v, *BASE_SPEED), 2)


def build_profiles(patients: list[dict], doctor_voices: set[str] = frozenset()) -> dict[str, dict]:
    """Profiles for all patients. Hand-set voices are reserved first; the rest are assigned in file
    order, so adding a patient at the end never changes the earlier ones."""
    used: dict[str, int] = {}
    for p in patients:
        if p.get("voice"):
            used[p["voice"]] = used.get(p["voice"], 0) + 1
    out = {}
    for p in patients:
        d = _dials(p)
        voice = p.get("voice")
        if not voice:
            voice = choose_voice(d, used, set(doctor_voices))
            used[voice] = used.get(voice, 0) + 1
        notes = _identity(d, p.get("voice_profile", {}))
        identity = identity_text(notes)
        out[p["id"]] = {"voice": voice, "speed": base_speed(d), "age": int(d["age"]),
                        "gender": _gender(d["gender"]), "identity": identity,
                        "tts_instructions": p.get("tts_instructions") or identity}
    return out


_PROFILES: dict = {"of": None, "data": {}}


def profiles() -> dict[str, dict]:
    data = prompts.personas()
    if _PROFILES["of"] is not data:
        _PROFILES["data"] = build_profiles(data["patients"], {d["voice"] for d in data.get("doctors", [])})
        _PROFILES["of"] = data
    return _PROFILES["data"]


def profile(patient: str) -> dict | None:
    return profiles().get(patient)


def hydrate() -> None:
    """Fill voice and tts_instructions into the loaded personas that leave them out, so code that
    reads p["voice"] works for a patient a teacher added with only age, gender and traits."""
    found = profiles()
    for p in prompts.personas()["patients"]:
        p.setdefault("voice", found[p["id"]]["voice"])
        p.setdefault("tts_instructions", found[p["id"]]["tts_instructions"])


def match(instructions: str, voice: str) -> dict | None:
    """Which patient are these session or TTS instructions for? They embed the persona's
    tts_instructions word for word; doctors and unknown text match nothing."""
    hits = [p for p in profiles().values() if p["voice"] == voice and p["tts_instructions"] in instructions]
    return max(hits, key=lambda p: len(p["tts_instructions"]), default=None)


def session_voice(instructions: str, voice: str) -> tuple[str, float | None]:
    """(instructions with the stable voice identity added, base speed or None) for a session."""
    p = match(instructions, voice)
    if not p:
        return instructions, None
    return instructions + IDENTITY_HEADER + p["identity"], p["speed"]


def tts_style(instructions: str, voice: str) -> str:
    p = match(instructions, voice)
    if not p or p["identity"] in instructions:
        return instructions
    return f"{instructions} {p['identity']}"


# ---------- per-reply micro-variation ----------

# (dimension, direction) -> phrasings. One is sampled each time, so even a repeated cue is not a
# repeated sentence.
CUES = {
    ("pace", 1): ["a touch quicker than your usual pace", "words come a little faster, pauses shorter"],
    ("pace", -1): ["a touch slower than your usual pace", "take your time, with one small pause between phrases"],
    ("energy", 1): ["a bit more energy and volume", "a little brighter and more present"],
    ("energy", -1): ["quieter than before, less push in the voice", "low energy, let the volume drop a little"],
    ("pitch", 1): ["pitch slightly higher and moving more", "more up and down in your tone"],
    ("pitch", -1): ["flatter, narrower tone, pitch a little lower", "keep the tone level and low"],
    ("breath", 1): ["shallow, quick breaths between phrases", "audibly catch a breath once"],
    ("breath", -1): ["a slow tired breath before you speak", "let a little breath out as you finish"],
    ("quality", "tense"): ["voice slightly tight, a faint wobble", "throat a bit tight"],
    ("quality", "tired"): ["a little creak in the voice at the end", "voice a bit rough and worn"],
    ("quality", "warm"): ["voice warmer and more open", "a faint smile in the voice"],
    ("quality", "guarded"): ["voice closed and matter-of-fact", "clipped, giving little away"],
}


def fatigue(turn: int, age: float) -> float:
    """0..1; sets in earlier for older patients (turn ~30 at 26, ~23 at 58, ~16 at 76)."""
    onset = 30 - 0.4 * max(0.0, age - 40)
    return round(_clamp((turn - onset) / 30, 0.0, 1.0), 3)


def vary(*, anxiety: float, trust: float, age: float, speed: float, turn: int, sensitive: bool,
         empathy: bool, memory: dict, rng: random.Random, skip: tuple = ()) -> dict:
    """Voice shading for one reply. ``memory`` is the previous result's ``memory`` (empty at the
    start); the client carries it inside the delivery state. ``skip`` names dimensions that another
    cue of this reply already sets."""
    before = float(memory.get("arousal", anxiety))
    target = anxiety + (0.05 + 0.30 * anxiety if sensitive else 0.0) - 0.15 * (trust - 0.5)
    target -= 0.08 if empathy else 0.0
    arousal = _clamp(0.6 * before + 0.4 * target, 0.0, 1.0)
    tired = fatigue(turn, age)
    rise = arousal - anxiety  # above or below this person's normal
    # Slow random walk (each reply keeps 60% of the last offset): variation without jumps.
    old = memory.get("drift") or [0.0, 0.0, 0.0]
    drift = [round(_clamp(0.6 * x + rng.gauss(0, 0.45), -1.0, 1.0), 3) for x in old]

    level = {"pace": 0.6 * drift[0] + 2.5 * rise - 0.8 * tired,
             "energy": 0.6 * drift[1] + 0.8 * (trust - 0.5) + 1.5 * rise - 0.9 * tired,
             "pitch": 0.6 * drift[2] + 2.0 * rise + 0.6 * (arousal - 0.5) - 0.5 * max(0.0, 0.4 - trust)}
    level = {k: round(_clamp(v, -1.0, 1.0), 3) for k, v in level.items()}

    options = {(k, 1 if v > 0 else -1): abs(v) for k, v in level.items()}
    if arousal > 0.65:
        options[("breath", 1)] = 2.0 * (arousal - 0.55)
        options[("quality", "tense")] = 1.8 * (arousal - 0.55)
    if tired > 0.2:
        options[("breath", -1)] = 0.2 + tired
        options[("quality", "tired")] = 0.15 + tired
    if trust > 0.65:
        options[("quality", "warm")] = 1.5 * (trust - 0.5)
    elif trust < 0.3:
        options[("quality", "guarded")] = 1.5 * (0.5 - trust)

    last = set(memory.get("last", []))
    weight = {k: v * (0.4 if f"{k[0]}:{k[1]}" in last else 1.0) * rng.uniform(0.7, 1.3)
              for k, v in options.items() if k[0] not in skip}
    ranked = sorted(weight, key=weight.get, reverse=True)
    picked, dims = [], set()
    for k in ranked:
        # Always one cue; a second one only if it is clearly audible.
        if k[0] not in dims and len(picked) < 2 and (not picked or weight[k] >= 0.3):
            picked.append(k)
            dims.add(k[0])

    reply_speed = speed * (1 + 0.025 * (0.0 if "pace" in skip else level["pace"]))
    return {"cues": [rng.choice(CUES[k]) for k in picked],
            "speed": round(_clamp(reply_speed, min(speed, REPLY_SPEED[0]), max(speed, REPLY_SPEED[1])), 2),
            "levels": {**level, "arousal": round(arousal, 3), "fatigue": tired},
            "memory": {"arousal": round(arousal, 3), "drift": drift,
                       "last": [f"{k[0]}:{k[1]}" for k in picked]}}


# ---------- emotion-dependent delivery and disfluency ----------

def emotion_of(levels: dict, sensitive: bool, trust: float, explicit: str = "") -> str:
    """Voice emotion key (catalog "emotions"). An explicit emotion (avatar or engine name) wins."""
    cat = catalog()
    if explicit:
        key = cat["avatar_emotions"].get(explicit, explicit)
        if key in cat["emotions"]:
            return key
    if levels.get("arousal", 0) > 0.65:
        return "anxious"
    if sensitive and trust < 0.35:
        return "guarded"
    if levels.get("fatigue", 0) > 0.5 and levels.get("energy", 0) < -0.4:
        return "sad"
    return ""


def disfluency_level(*, anxiety: float, trust: float, age: float, arousal: float) -> str:
    """How hesitant this person is right now: anxious, low-trust and old people stumble more."""
    score = 0.45 * max(anxiety, arousal) + 0.25 * (1 - trust) + (0.15 if age >= 65 else 0.0)
    return "lots" if score > 0.6 else "some" if score > 0.35 else "light"
