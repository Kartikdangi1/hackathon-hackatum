"""All Realtime voice tuning in one place. Parameter names follow the OpenAI Realtime GA docs
(guides/realtime-vad, api-reference session.update): audio.input.turn_detection / noise_reduction,
audio.output.voice / speed, tools / tool_choice. Change values here, restart the server."""

import os

TUNING = {
    # semantic_vad waits for the sentence to sound finished; eagerness low = most patience
    # (students pause and restart). Fallback: set VIP_VAD=server_vad (then silence_duration_ms/threshold apply).
    "vad": os.environ.get("VIP_VAD", "semantic_vad"),
    "semantic": {"eagerness": os.environ.get("VIP_EAGERNESS", "low")},       # low | medium | high | auto
    "server": {"silence_duration_ms": int(os.environ.get("VIP_SILENCE_MS", "900")),  # API default 500
               "threshold": float(os.environ.get("VIP_VAD_THRESHOLD", "0.6")),       # API default 0.5; higher = noisy hall
               "prefix_padding_ms": 300},
    "interrupt_response": True,       # barge-in: student talking stops the patient
    "create_response": True,
    # near_field = headset / close-talking mic; far_field = laptop mic. strength 0..1 (API default 1).
    "noise_reduction": {"type": os.environ.get("VIP_NOISE", "near_field"), "strength": 1},
    "max_output_tokens": int(os.environ.get("VIP_MAX_VOICE_TOKENS", "300")),
    # English only, with context, so a short "yeah" is not transcribed as Korean or Swedish (fields: model, language
    # in ISO-639-1, prompt). Noise or echo can still be mis-transcribed; the memory tool ignores such lines.
    "transcription": {"model": os.environ.get("VIP_TRANSCRIBE_MODEL", "gpt-4o-mini-transcribe"), "language": "en",
                      "prompt": "A medical consultation in English between a doctor and a patient."},
    "tool_name": "ask_patient_memory",
}


def turn_detection(overrides: dict | None = None) -> dict:
    t = TUNING | (overrides or {})
    base = {"create_response": t["create_response"], "interrupt_response": t["interrupt_response"]}
    if t["vad"] == "server_vad":
        return {"type": "server_vad", **t["server"], **base}
    return {"type": "semantic_vad", **t["semantic"], **base}
