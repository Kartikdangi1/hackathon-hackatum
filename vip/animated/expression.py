"""Psychological state -> the facial controls Ampixa TalkingHead actually supports. No model, no I/O: unit-testable.

What the renderer can do (verified in the upstream code, not assumed):
  * one of 8 emotion labels per clip: angry disgust fear happy neutral sad surprise contempt (no native intensity;
    `render.FastAvatar.motion` blends the label's motion toward neutral to get one),
  * head_motion strength, scripted head gestures (nod, double_nod, shake, tilt, look_left/right/up),
  * automatic blinks and small eye/gaze motion, mouth/jaw from the audio.
There are no FACS action units, no gaze target and no breathing, so e.g. "discomfort" is a low-intensity `fear`, never a
pain face. The persona engine (vip/avatar.py `emotion_weights`, vip/mood.py mood) stays the only source of the state.

Emotional continuity: `Tracker` smooths the 16 engine emotion weights over turns (exponential moving average), so
anxiety relaxes gradually when the doctor is empathic instead of snapping back, and a flash of anger does not vanish.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# engine emotion -> (ampixa label, gain, cap). The cap keeps every expression restrained.
MAP: dict[str, tuple[str, float, float]] = {
    "anxious": ("fear", 0.85, 0.75),
    "in_pain": ("fear", 0.55, 0.50),
    "vulnerable": ("sad", 0.70, 0.65),
    "tearful": ("sad", 1.00, 0.80),
    "exhausted": ("sad", 0.50, 0.50),
    "ashamed": ("sad", 0.50, 0.45),
    "puzzled": ("surprise", 0.55, 0.35),
    "surprised": ("surprise", 0.70, 0.60),
    "frustrated": ("angry", 0.60, 0.45),
    "skeptical": ("contempt", 0.50, 0.35),
    "wry_deflecting": ("contempt", 0.35, 0.25),
    "relieved": ("happy", 0.60, 0.45),
    "warm_laugh": ("happy", 0.80, 0.65),
    # no visible expression of their own: carried by posture/gaze, not by a label
    "guarded": ("neutral", 0.0, 0.0), "attentive": ("neutral", 0.0, 0.0), "thinking": ("neutral", 0.0, 0.0),
}
HEAD_MOTION = {"neutral": 0.8, "fear": 0.95, "sad": 0.55, "angry": 0.8, "happy": 1.0, "surprise": 0.9, "contempt": 0.7,
               "disgust": 0.8}
IDLE_CLIPS = {            # idle (listening/thinking) loop per label: name -> (label, intensity)
    "neutral": ("neutral", 1.0), "worried": ("fear", 0.45), "low": ("sad", 0.45), "tense": ("angry", 0.3),
}
VOICE_STYLE = {           # appended to the TTS instructions so the voice matches the face
    "fear": "Sound anxious and a little tense, slightly breathy, not dramatic.",
    "sad": "Sound quiet, tired and subdued.",
    "angry": "Sound curt and clipped with restrained irritation, never shouting.",
    "happy": "Sound a little relieved and lighter.",
    "surprise": "Sound puzzled, with a questioning lift.",
    "contempt": "Sound dry and sceptical.",
}
ALPHA = 0.55              # EMA weight of the new turn (0.55 = about two turns to move most of the way)
MOOD_BOOST = {"confused": ("puzzled", 0.5), "irritated": ("frustrated", 0.5), "angry": ("frustrated", 0.9)}


@dataclass
class Plan:
    emotion: str = "neutral"          # Ampixa label
    intensity: float = 0.0            # 0..1 blend toward the label's motion
    head_motion: float = 0.8
    gestures: list = field(default_factory=list)
    idle: str = "neutral"             # idle loop to show while listening / thinking
    voice_hint: str = ""
    weights: dict = field(default_factory=dict)   # smoothed engine weights (for the UI and tests)
    dominant: str = "attentive"       # dominant engine emotion (for the UI pill)

    def public(self) -> dict:
        return {"emotion": self.emotion, "intensity": round(self.intensity, 2), "head_motion": self.head_motion,
                "idle": self.idle, "dominant": self.dominant}


class Tracker:
    """One per consultation: remembers the smoothed emotion between turns."""

    def __init__(self) -> None:
        self.w: dict[str, float] = {}

    def reset(self) -> None:
        self.w = {}

    def update(self, weights: dict | None, mood: str | None = None) -> dict:
        target = {k: float(v) for k, v in (weights or {}).items()}
        if mood in MOOD_BOOST:
            k, b = MOOD_BOOST[mood]
            target[k] = max(target.get(k, 0.0), b)
        if not self.w:                                   # first turn: no history to blend with
            self.w = target
        else:
            self.w = {k: (1 - ALPHA) * self.w.get(k, 0.0) + ALPHA * target.get(k, 0.0) for k in set(self.w) | set(target)}
        return dict(self.w)


def choose(weights: dict) -> tuple[str, float, str]:
    """(ampixa label, intensity 0..1, dominant engine emotion) from smoothed engine weights."""
    score: dict[str, float] = {}
    cap: dict[str, float] = {}
    for emo, w in weights.items():
        lab, gain, c = MAP.get(emo, ("neutral", 0.0, 0.0))
        if gain <= 0:
            continue
        score[lab] = score.get(lab, 0.0) + w * gain
        cap[lab] = max(cap.get(lab, 0.0), c)
    dominant = max(weights, key=weights.get) if weights else "attentive"
    if not score:
        return "neutral", 0.0, dominant
    lab = max(score, key=score.get)
    inten = min(cap[lab], score[lab])
    if inten < 0.12:
        return "neutral", 0.0, dominant
    return lab, round(inten, 3), dominant


def gestures_for(weights: dict, label: str, duration_s: float) -> list[dict]:
    """Scripted head gestures from the state (small, a few degrees). Prosody nods are added by the caller."""
    g: list[dict] = []
    if weights.get("puzzled", 0) > 0.25 or weights.get("thinking", 0) > 0.5:
        g.append({"t": 0.15, "type": "tilt", "dur": min(1.4, max(0.8, duration_s * 0.6)), "amp": 4.5})
    if weights.get("relieved", 0) > 0.25:
        g.append({"t": 0.1, "type": "nod", "dur": 0.7, "amp": 3.0})
    if weights.get("ashamed", 0) > 0.3 or weights.get("guarded", 0) > 0.55:
        g.append({"t": max(0.2, duration_s * 0.5), "type": "look_left", "dur": 0.9, "amp": 3.0})
    if weights.get("frustrated", 0) > 0.4 and label == "angry":
        g.append({"t": max(0.3, duration_s * 0.4), "type": "shake", "dur": 0.7, "amp": 2.0})
    return [x for x in g if x["t"] < duration_s]


def idle_for(label: str, intensity: float) -> str:
    if intensity < 0.2:
        return "neutral"
    return {"fear": "worried", "surprise": "worried", "sad": "low", "angry": "tense", "contempt": "tense",
            "disgust": "tense"}.get(label, "neutral")


def plan(weights: dict, duration_s: float = 3.0) -> Plan:
    """Plan from already-smoothed weights."""
    label, inten, dominant = choose(weights)
    return Plan(emotion=label, intensity=inten, head_motion=HEAD_MOTION.get(label, 0.8) if inten else 0.8,
                gestures=gestures_for(weights, label, duration_s), idle=idle_for(label, inten),
                voice_hint=VOICE_STYLE.get(label, "") if inten >= 0.2 else "", weights=dict(weights),
                dominant=dominant)


def split_phrases(text: str, first_max: int = 11, max_words: int = 22) -> list[str]:
    """Phrase-level chunks so the first audio + frames start early: sentences, then clauses if long; the first chunk is kept
    short (<= first_max words when a clause break exists)."""
    import re
    text = " ".join((text or "").split())
    if not text:
        return []
    parts: list[str] = []
    for s in re.findall(r"[^.!?…]+[.!?…]*\s*", text):
        s = s.strip()
        if not s:
            continue
        w = s.split()
        if len(w) <= max_words:
            parts.append(s)
            continue
        cur: list[str] = []
        for clause in re.split(r"(?<=[,;:—–-])\s+", s):
            if cur and len(" ".join(cur + [clause]).split()) > max_words:
                parts.append(" ".join(cur))
                cur = []
            cur.append(clause)
        if cur:
            parts.append(" ".join(cur))
    if parts and len(parts[0].split()) > first_max:                  # split the first chunk at a clause break near first_max words
        cuts = [(len(parts[0][:m.end()].split()), m.end()) for m in re.finditer(r"[,;:—–]\s+", parts[0])]
        cuts = [c for c in cuts if c[0] >= 3]
        fit = [c for c in cuts if c[0] <= first_max]
        pick = max(fit) if fit else (min(cuts) if cuts else None)
        if pick:
            head, tail = parts[0][:pick[1]].strip(), parts[0][pick[1]:].strip()
            parts[0:1] = [head, tail] if tail else [head]
    # merge tiny fragments (< 3 words) into a neighbour: one-word TTS calls cost a round trip each
    out: list[str] = []
    for p in parts:
        if out and len(p.split()) < 3:
            out[-1] += " " + p
        else:
            out.append(p)
    if len(out) > 1 and len(out[0].split()) < 3:
        out[1] = out[0] + " " + out[1]
        out.pop(0)
    return out
