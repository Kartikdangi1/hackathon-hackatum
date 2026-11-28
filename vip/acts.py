"""What did the doctor just DO? (kind of turn). Pure text classification, no state, no LLM.

Kartik's engine decides WHICH case facts a question touches (vip/engine.py). This module decides what sort of
turn it was, so the patient can react like a person to things that are not fact questions: an explanation
("maybe it's from sitting all day"), reassurance, a summary, a plan, an invitation to ask questions, small talk,
a request to repeat, and the zone-3 questions ("what do you think is causing it?", "what scares you?").
Ported from Samarth's `personas` branch (utterance_kind / heuristic_tone) and adapted to the engine's turn.

kind(text) -> one of
  unclear      another language, garbled or mostly non-ASCII text ("Hej.", "예.")
  backchannel  "yeah", "mm-hm", "okay"                        (never a new question)
  repeat       "could you say that again?"
  summary      "to summarise, you said..."
  explanation  "maybe it's from the steering wheel", "it could be..."
  reassurance  "don't worry, it's probably nothing"
  instruction  "we'll do an ECG", "you should come back"       (a plan)
  invite       "any questions for me?", "anything you'd like to ask?"
  theory       "what do you think is causing it?"              (zone 3)
  feelings     "what scares you most?", "how are you coping?"  (zone 3)
  question     any other question
  statement    anything else
"""

from __future__ import annotations

import re

_NORM_RE = re.compile(r"[a-z0-9]+")


def normalized(text: str) -> str:
    """Lowercase words only: "don't" -> "don t" (the patterns below are written for that form)."""
    return " ".join(_NORM_RE.findall((text or "").lower()))


BACKCHANNEL = {"yeah", "yes", "yep", "mm", "mhm", "hm", "hmm", "okay", "ok", "right", "sure", "hey", "wait", "uh",
               "huh", "oh", "well", "no", "nope", "what", "sorry", "go", "i", "see", "mmm"}
REPEAT = re.compile(r"\b(repeat|say that again|say it again|once more|didn t hear|did not hear|couldn t hear|"
                    r"didn t catch|missed (that|what)|didn t listen|did not listen|what did you say|pardon|one more time)\b")
SUMMARY = re.compile(r"\b(to summari[sz]e|to sum up|let me summari[sz]e|just to (check|confirm|recap)|so what you re saying|"
                     r"so you ve told me|so let me check|recap)\b")
INTERROG = {"what", "when", "where", "why", "how", "who", "which", "do", "does", "did", "is", "are", "was", "were", "have",
            "has", "can", "could", "would", "will", "any", "tell", "describe", "explain", "go", "and", "also", "okay", "ok",
            "so", "anything", "have", "had"}
INSTRUCTION = re.compile(r"\b(we ll|we will|i ll order|i will order|let s do|we need to|i m going to|you need to|you should|"
                         r"i want you to|i d like to|ecg|blood tests?|x ray|referral|come back|follow up|prescribe|arrange|"
                         r"send you|book you)\b")
REASSURE = re.compile(r"\b(don t worry|nothing to worry|not serious|nothing serious|you ll be fine|you re going to be fine|"
                      r"no need to worry|i m sure it s nothing|it s probably nothing|it s not your heart|good news|"
                      r"nothing alarming|nothing to be afraid|it s fine)\b")
EXPLAIN = re.compile(r"\b(maybe|perhaps|could be|might be|may be|(could|might|may) (\w+ )?be|it s your|it is your|this is your|"
                     r"that would be|probably because|because|that s why|the reason|sounds like|looks like|i think it s|"
                     r"i suspect|it s likely|that explains|due to)\b")
HYPOTHESIS_START = re.compile(r"^(maybe|perhaps|could it be|might it be|could this be|could that be|is it (just|because|possible|from)|"
                              r"do you think it s|it could be|it might be|it may be|that could be|that might be|what if|is it maybe)\b")
# "I'd like to ask you about your smoking" is a request for information in plan-sounding words: it is a question.
REQUEST_INFO = re.compile(r"\b(ask you|ask about|tell me|tell us|talk (to you )?about|talk me through|go through|go over|"
                          r"know (about|more)|hear (about|more)|find out|discuss|describe|explain to me|questions about|"
                          r"wondering (about|if|whether))\b")
INVITE = re.compile(r"\b(any questions|questions for me|anything you (want|d like|would like) to ask|anything else you d like "
                    r"to (ask|know)|is there anything you want to ask|do you have any questions)\b")
THEORY = re.compile(r"\b(what do you (think|reckon|put it down to)|why do you think|any (idea|theory|thoughts)|"
                    r"(causing|caused|behind|brought on|triggers?) (it|this|that)|what do you make of (it|this)|"
                    r"what s causing|what could it be|do you know what (it is|causes))\b")
FEELINGS = re.compile(r"\b(scares?|scared|afraid|frightens?|frightened|fears?|worr\w+|nervous|anxious|on your mind|"
                      r"how (do|are) you (feel|coping|taking)|how does (it|that) make you feel|how are you (feeling|holding)|"
                      r"what does your (wife|husband|family|partner|daughter|son|kids|children|neighbour) (think|say)|"
                      r"hop(e|ing) (for|to)|expect(ing)? from|what would you like)\b")
# Everything medical a question can be about, wider than the validator's word list: used only to tell a
# health question (gate or "not in your facts") from a life question (free zone).
HEALTH_Q = re.compile(r"\b(hospital|admitted|admission|ward|ill|illness|sick|unwell|health|injur\w*|broke|broken|fractur\w*|"
                      r"condition|disease|treatment|therapy|tests?|check ?up|doctor|gp|specialist|ambulance|emergency|"
                      r"diagnos\w*|symptom\w*|pain|ache|aching|hurt\w*|operation|surgery|medic\w*|tablets?|pills?|drugs?|"
                      r"allerg\w*|blood|heart|chest|breath\w*|cough\w*|fever|dizz\w*|faint\w*|nausea|vomit\w*|sleep\w*|"
                      r"weight|appetite|tired|fatigue|swell\w*|numb\w*|cancer|stroke|diabet\w*|asthma|infection|vaccin\w*|"
                      r"smok\w*|drink\w*|alcohol|cholesterol|pressure|family history|history|past|"
                      r"kidneys?|liver|stomach|bowels?|bladder|skin|eyes?|ears?|throat|knees?|hips?|back|joints?|bones?|muscles?|"
                      r"thyroid|lungs?|gut|teeth|tooth|dental|vitamins?|supplements?|herbal|scan|x ?ray|mri|ecg|ekg|sugar|glucose|"
                      r"(left|right) (side|arm|leg|hand|part)|which side|insulin|inhaler|antibiotics?|painkillers?|steroids?|injections?|jab|pregnan\w*|menopaus\w*|panic|mental)\b")


def kind(text: str) -> str:
    q = normalized(text)
    words = q.split()
    if not words:
        return "unclear" if is_unclear(text) else "backchannel"
    if is_unclear(text):
        return "unclear"
    if len(words) <= 2 and all(w in BACKCHANNEL for w in words):
        return "backchannel"
    if REPEAT.search(q):
        return "repeat"
    if SUMMARY.search(q):
        return "summary"
    if INVITE.search(q):
        return "invite"
    if HYPOTHESIS_START.search(q):
        return "explanation"                 # "Maybe it's from sitting all day?" is a hypothesis, not a fact question
    asks = "?" in text or words[0] in INTERROG
    if asks:
        if THEORY.search(q):
            return "theory"
        if FEELINGS.search(q):
            return "feelings"
        return "question"
    if REQUEST_INFO.search(q):
        return "question"
    if REASSURE.search(q):
        return "reassurance"
    if INSTRUCTION.search(q):
        return "instruction"
    if EXPLAIN.search(q):
        return "explanation"
    if FEELINGS.search(q) and ("you" in words):
        return "feelings"
    return "statement"


def is_health_question(text: str) -> bool:
    return bool(HEALTH_Q.search(normalized(text)))


# ---- tones that move the patient's mood (vip/mood.py) ----
APOLOGY = re.compile(r"\b(out of line|i apologi[sz]e|my apologies|my mistake|i shouldn t have|"
                     r"i didn t mean that|that was rude|sorry (about|for) that|sorry that was)\b")
ABSURD = re.compile(r"\b(you (don t|do not|never) (really )?have a|are you sure you (have|are|exist)|"
                    r"i don t think you have|you re not (really )?a)\b")


FOREIGN = {"hej", "hola", "bonjour", "hallo", "ciao", "salut", "hall\u00e5", "gracias", "danke", "tack", "merci"}


def is_unclear(text: str) -> bool:
    """Mostly non-ASCII letters (another script, garbled transcription), or only a foreign word ("Hej.")."""
    letters = [c for c in text if c.isalpha()]
    words = normalized(text).split()
    if words and len(words) <= 3 and all(w in FOREIGN for w in words):
        return True
    return bool(letters) and sum(c.isascii() for c in letters) / len(letters) < 0.6
