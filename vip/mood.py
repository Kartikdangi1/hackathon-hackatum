"""Patient mood machine: calm -> confused -> irritated -> angry -> left. Server-side, one function per doctor turn.

Rapport is NOT tracked here: Kartik's trust (vip/engine.py trust_delta) already counts empathy, jargon,
judgement, pressure, interruptions and rapid fire, and the abuse detection (engine.JUDGEMENT / INSULT) is the
single source for rude words. This module only turns those signals into a mood and a walk-out decision:

  hard insult (engine.INSULT)     -> angry at once, a grudge for 6 turns; a SECOND one while angry/grudging -> left
  judgement (engine.JUDGEMENT)    -> "rude" count; 2 -> irritated, 4 -> angry; judged again while angry -> left
  absurd ("you don't have a...")  -> confused (and one step worse if already upset)
  apology                         -> one step calmer, cold for a few turns
  ordinary turn                   -> anger cools one step every 3 turns; the rude count decays
  backchannel ("mm", "yeah")      -> ignored

Like the rest of the engine the state is echoed by the client (EngineState), so the server stays stateless. The
doctor's words that count are the FRESH ones (`fresh`), so a fragment joined onto the previous turn is never
counted twice. The walk-out is decided HERE, never by the model: the client cancels any pending reply, plays the
pre-recorded exit clip (web/exit/exit_<persona>.mp3) and hard-stops (web/exit.js).
"""

from __future__ import annotations

from vip import acts, persona_spec

MOODS = ("calm", "confused", "irritated", "angry")
CALM, CONFUSED, IRRITATED, ANGRY = range(4)
EXTRA_TRUST_LOSS = 0.2          # a hard insult costs this much trust on top of the engine's judgement penalty


def name(st) -> str:
    return "left" if st.left else MOODS[min(max(st.mood, 0), 3)]


def advance(st, text: str, *, insult: bool, judged: bool) -> str:
    """Run the machine on one doctor utterance (mutates st). Returns the manner label."""
    if st.left:
        return "left"
    if acts.kind(text) == "backchannel":
        return "neutral"
    st.grudge, st.cold = max(0, st.grudge - 1), max(0, st.cold - 1)
    q = acts.normalized(text)
    if acts.is_unclear(text):
        return "unclear"
    if insult:
        if st.mood == ANGRY or st.grudge > 0:
            st.left, st.leave_reason = True, "The doctor insulted the patient a second time."
            return "insulted"
        st.mood, st.grudge, st.cold, st.cool, st.rude = ANGRY, 6, 6, 0, max(st.rude, 2)
        return "insulted"
    if judged:
        st.rude += 1
        st.cool = 0
        if st.mood == ANGRY:
            st.left, st.leave_reason = True, "The doctor kept being rude to an already angry patient."
            return "rude"
        st.mood = max(st.mood, ANGRY if st.rude >= 4 else IRRITATED if st.rude >= 2 else st.mood)
        return "rude"
    if acts.ABSURD.search(q):
        st.mood = CONFUSED if st.mood < CONFUSED else min(ANGRY, max(st.mood, IRRITATED))
        st.cool = 0
        return "absurd"
    if acts.APOLOGY.search(q):
        if st.mood >= IRRITATED:
            st.mood -= 1
        st.cold, st.cool, st.rude = max(st.cold, 4), 0, max(0, st.rude - 1)
        return "apology"
    st.cool += 1                      # an ordinary turn: anger decays slowly
    st.rude = max(0, st.rude - 1)
    if st.mood and st.cool >= 3:
        st.mood, st.cool = st.mood - 1, 0
    return "neutral"


def directive(st, patient: str) -> str:
    """The per-reply mood line (empty when calm). State information from the machine, not behaviour rules: HOW he gets short or cold
    is the character's (persona how_they_react)."""
    if st.left or st.mood == CALM:
        return ""
    mood = MOODS[st.mood]
    out = {"confused": "You are confused by what the doctor just said: a few puzzled words, no health answer.",
           "irritated": "You are irritated with the doctor: curt, you give nothing extra.",
           "angry": "You are angry with the doctor: cold, a few words, nothing new."}[mood]
    if st.mood == ANGRY and not st.warned:
        out += f' You may warn once that you are close to leaving, in your own words (like: "{persona_spec.exit_spec(patient)["warning_line"]}"); you do not announce leaving.'
    elif st.mood == ANGRY:
        out += " You already warned once."
    return out
