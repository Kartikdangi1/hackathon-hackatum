"""Realtime voice options in ONE block (voice turn detection, noise reduction, transcription).

"default" is exactly what the app did before this file existed (Kartik's measured settings): silence VAD
350 ms, the browser decides when to reply, near-field noise reduction, English transcription with the
medical hint prompt. Other profiles are OPTIONS to measure against it, not new defaults: do not change
"default" until both have been compared in live sessions (docs/06-prototype/combined-personas.md).

  profile "default"   Kartik: server_vad, threshold 0.6, silence 350 ms, browser-gated replies
  profile "semantic"  Samarth: semantic_vad, eagerness low (waits for the sentence to sound finished: students pause
                      and restart), noise reduction near_field, English-only transcription

Select with the page's "Realtime profile" box, POST /api/realtime/session {"profile": "semantic"}, or the env
var VIP_REALTIME_PROFILE (server-wide default). Env VIP_NOISE / VIP_TRANSCRIBE_LANGUAGE override either profile.
Parameter names follow the OpenAI Realtime GA docs (audio.input.turn_detection / noise_reduction / transcription).
"""

from __future__ import annotations

import os

PROFILES: dict[str, dict] = {
    "default": {
        "vad": "server_vad",        # server_vad | semantic_vad | none (push-to-talk)
        "silence_ms": 350,          # server_vad: silence that ends the doctor's turn
        "threshold": 0.6,           # server_vad: 0..1, higher ignores more noise and echo
        "eagerness": "high",        # semantic_vad: low | medium | high | auto
        "noise": "near_field",      # near_field (headset) | far_field (laptop) | off
        "auto_respond": False,      # False: the browser gates replies (noise, fillers, unfinished sentences)
        "transcription_language": "en",
    },
    "semantic": {
        "vad": "semantic_vad",
        "eagerness": "low",
        "noise": "near_field",
        "auto_respond": False,
        "transcription_language": "en",
    },
}
DEFAULT_PROFILE = "default"


def profile_name(requested: str | None = None) -> str:
    name = (requested or os.environ.get("VIP_REALTIME_PROFILE") or DEFAULT_PROFILE).strip().lower()
    return name if name in PROFILES else DEFAULT_PROFILE


def resolve(requested: str | None, explicit: dict | None = None) -> dict:
    """The effective options. A named non-default profile wins over the page's individual boxes; with the
    default profile the page's boxes (explicit) win, so the existing tuning panel keeps working."""
    name = profile_name(requested)
    opts = dict(PROFILES["default"])
    if name == DEFAULT_PROFILE:
        opts.update({k: v for k, v in (explicit or {}).items() if v is not None})
    else:
        opts.update(PROFILES[name])
    if (explicit or {}).get("vad") == "none":
        opts["vad"] = "none"        # push-to-talk is a mode of the page, not a tuning profile
    opts["noise"] = os.environ.get("VIP_NOISE", opts["noise"])
    opts["transcription_language"] = os.environ.get("VIP_TRANSCRIBE_LANGUAGE", opts["transcription_language"])
    opts["profile"] = name
    return opts


def turn_detection(o: dict) -> dict | None:
    """The turn_detection block of the session, or None for push-to-talk."""
    if o["vad"] == "none":
        return None
    if o["vad"] == "server_vad":
        vad = {"type": "server_vad", "threshold": min(max(float(o["threshold"]), 0.0), 1.0),
               "silence_duration_ms": int(o["silence_ms"]), "prefix_padding_ms": 300}
    else:
        vad = {"type": "semantic_vad", "eagerness": o["eagerness"]}
    # With auto_respond off the browser also handles barge-in (duck, then cancel only on real words).
    return vad | {"create_response": bool(o["auto_respond"]), "interrupt_response": bool(o["auto_respond"])}


def noise_reduction(o: dict) -> str | None:
    return o["noise"] if o["noise"] in ("near_field", "far_field") else None
