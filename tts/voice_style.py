"""Voice instruction for the TTS model: a pure function of patient style and rapport.

Tune the table below. Rapport (-2..2) is used as trust: low <= -1, neutral 0, high >= 1.
"""

# style -> (low trust, neutral, high trust)
VOICE = {
    "open":        ("polite but a little guarded, measured pace",
                    "warm, direct, relaxed, natural pace",
                    "warm, open, easy, unhurried"),
    "anxious":     ("nervous, fast, hesitant, slightly shaky, short breaths",
                    "worried, slightly fast, uncertain, occasional hesitation",
                    "still anxious but calmer, softer, slower, relieved sighs"),
    "talkative":   ("chatty but wary, rambling, a little defensive",
                    "animated, lively cadence, eager, runs on",
                    "very animated, warm, friendly, laughing easily"),
    "reserved":    ("quiet, flat, clipped, long pauses, minimal",
                    "quiet, soft-spoken, brief, slightly distant",
                    "quiet but softer, a little more forthcoming, small pauses"),
    "forgetful":   ("unsure, trailing off, searching for words, slow",
                    "vague, slow, pausing to remember, apologetic",
                    "gentle, unhurried, relaxed, thinking aloud"),
    "frustrated":  ("irritated, curt, sharp, impatient, sighing",
                    "tense, clipped, impatient, a bit sarcastic",
                    "tired, deflated, less sharp, grudgingly cooperative"),
    "misinformed": ("defensive, certain, dismissive, firm",
                    "confident, matter-of-fact, slightly lecturing",
                    "friendly, confident, receptive, curious"),
    "embarrassed": ("quiet, mumbling, very hesitant, lowering voice",
                    "hesitant, soft, awkward, nervous half-laugh",
                    "still shy but easing, softer, a small relieved laugh"),
    "informed":    ("precise, cool, guarded, formal",
                    "clear, articulate, calm, businesslike",
                    "engaged, collaborative, warm, steady"),
    "minimizing":  ("breezy, dismissive, brushing it off, a bit curt",
                    "casual, downplaying, light, 'it's nothing'",
                    "slightly serious, admits more, quieter, less breezy"),
}
DEFAULT = "natural, conversational, calm"


def band(rapport: int) -> int:
    return 0 if rapport <= -1 else 2 if rapport >= 1 else 1


def voice_instruction(style: str, rapport: int = 0, voice_style: str = "") -> str:
    text = VOICE.get(style, (DEFAULT,) * 3)[band(rapport)]
    return f"{text}. Persona note: {voice_style}." if voice_style else f"{text}."
