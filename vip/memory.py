"""Patient memory: which case facts the patient may say right now, and how the patient feels.

The Realtime model plays the personality; this module is the only source of facts. Disclosure grid
and persona initialisation follow PatientsWithPersonality (Schlager et al., MIT; see NOTICE-PWP.md):
lifestyle facts go truthful or downplayed (Honesty-Humility), medical details exact or fuzzy
(Conscientiousness). Two separate pieces of state: rapport (-2..2, gates disclosure) and mood
(calm -> confused -> irritated -> angry -> left), driven by the doctor's tone.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from vip.personas.patient import PRESSURING, REASSURING, contains, normalized

DATA = Path(__file__).parent / "data"
WARM = REASSURING + ("that sounds", "that must be", "i understand", "i m sorry to hear", "no rush",
                     "no judgement", "no judgment", "how are you coping", "that s understandable",
                     "worrying", "scary")
RUSHED = PRESSURING + ("next question", "let s move on", "moving on", "quickly", "in a hurry")
INVITE = ("any questions", "questions for me", "anything you want to ask", "anything you d like to ask",
          "anything you would like to ask")
MORE = ("tell me more", "more about that", "go on", "can you elaborate", "anything more", "what else")
MOODS = ("calm", "confused", "irritated", "angry")
TONES = ("repeat", "backchannel", "neutral", "warm", "absurd", "insult", "apology", "unclear", "smalltalk", "blunt")
MAX_FACTS = 2
ORDER = ["cc_tight", "onset", "duration", "radiation", "breathless", "assoc_negatives", "rest_pain", "bp_meds", "other_meds",
         "allergies", "smoking", "alcohol", "exercise_diet", "pmh", "cholesterol", "family_hx", "ice",
         "negatives"]
INSULT = re.compile(r"\b(idiot|stupid|useless|pathetic|moron|shut up|liar|waste of (my )?time|dumb|"
                    r"fool|loser|imbecile|jerk|asshole|bastard|fuck off|fuck you|fucker|piss off|go to hell|"
                    r"screw you|bugger off|prick|twat|lazy|coward|disgusting|worthless|hopeless|waste of space|"
                    r"excuse for a)\b", re.I)
BLUNT = re.compile(r"\b(brother|bro|man|mate|buddy|pal|sir|my friend|come on|it s your body|overreact\w*|be honest|"
                   r"speak up|beating around the bush|take this seriously|can t be that bad|straight answer|"
                   r"seriously)\b", re.I)
BROAD = ("any other symptoms", "any other issues", "any other problems", "other symptoms", "what symptoms",
         "what other symptoms", "anything else going on", "anything else wrong", "how s your health otherwise",
         "how is your health otherwise", "any other complaints", "anything else bothering you",
         "anything else troubling you", "any other concerns about your health")
BACKCHANNEL = {"yeah","yes","yep","mm","mhm","hm","hmm","okay","ok","right","sure","hey","wait","uh","huh","oh","well","no","nope","what","sorry","go"}
REPEAT = re.compile(r"\b(repeat|say that again|say it again|once more|didn t hear|did not hear|couldn t hear|"
                    r"didn t catch|missed (that|what)|didn t listen|did not listen|what did you say|pardon|one more time)\b", re.I)
FROM_START = re.compile(r"\b(beginning|start|first thing|from the top|at the outset)\b", re.I)
SUMMARY = re.compile(r"\b(to summari[sz]e|to sum up|let me summari[sz]e|just to (check|confirm|recap)|so what you re saying|"
                     r"so you ve told me|so let me check|recap)\b", re.I)
INTERROG = {"what", "when", "where", "why", "how", "who", "which", "do", "does", "did", "is", "are", "was", "were", "have", "has",
            "can", "could", "would", "will", "any", "tell", "describe", "explain", "go", "and", "also", "okay", "ok", "so"}
INSTRUCTION = re.compile(r"\b(we ll|we will|i ll order|i will order|let s do|we need to|i m going to|you need to|you should|"
                         r"i want you to|i d like to|ecg|blood tests?|x ray|referral|come back|follow up|prescribe|arrange|"
                         r"send you|book you)\b", re.I)
REASSURE = re.compile(r"\b(don t worry|nothing to worry|not serious|nothing serious|you ll be fine|you re going to be fine|"
                      r"no need to worry|i m sure it s nothing|it s probably nothing|it s not your heart|good news|"
                      r"nothing alarming|nothing to be afraid|it s fine)\b", re.I)
EXPLAIN = re.compile(r"\b(maybe|perhaps|could be|might be|may be|(could|might|may) (\w+ )?be|it s your|it is your|this is your|that would be|probably because|because|that s why|the reason|"
                     r"sounds like|looks like|i think it s|i suspect|it s likely|that explains|due to)\b", re.I)
CONCERNING = re.compile(r"\b(heart|angina|cardiac|coronary|arter\w+|blocked|blockage|serious|attack)\b", re.I)
STOP = {"the", "and", "that", "this", "with", "for", "was", "has", "have", "had", "his", "her", "are", "not", "but", "you", "your", "from", "when", "what"}
DIRECT_CONCERN = re.compile(r"\b(worried|worry|afraid|scared|frightened|fear|concerned|nervous)\b|\byour heart\b", re.I)
HYPOTHESIS_START = re.compile(r"^(maybe|perhaps|could it be|might it be|could this be|could that be|is it (just|because|possible|from)|"
                              r"do you think it s|it could be|it might be|it may be|that could be|that might be|what if|is it maybe)\b")
SYMPTOMS = ("breathless", "radiation", "onset", "duration", "rest_pain")   # next associated symptom for a broad question
SMALLTALK = re.compile(r"\b(profession|occupation|how old|your age|what age|what is your age|your name|where do you live|where are you from|"
                       r"married|your husband|your kids|children|grandchildren|your job|for a living|hobbies|"
                       r"for fun|weather|busy day|how are you|nice day|waiting room|football|holiday|weekend)\b", re.I)
APOLOGY = re.compile(r"\b(out of line|i apologi[sz]e|my apologies|my mistake|i shouldn t have|"
                     r"i didn t mean that|that was rude|sorry (about|for) that|sorry that was)\b", re.I)
ABSURD = re.compile(r"\b(you (don t|do not|never) (really )?have a|are you sure you (have|are|exist)|"
                    r"i don t think you have|you re not (really )?a)\b", re.I)

ABSENT = ("haven't noticed that.", "don't think so.", "no, nothing like that.", "not that I know of.")

def load(case_id: str, persona_id: str) -> tuple[dict, dict, dict]:
    case = json.loads((DATA / f"case_{case_id}.json").read_text())
    spec = json.loads((DATA / "persona_specs" / f"{persona_id}.json").read_text())
    init = json.loads((DATA / "persona_init" / f"{persona_id}.json").read_text())
    return case, spec, init


def band(rapport: int) -> str:
    return "tense" if rapport < 0 else "baseline" if rapport == 0 else "open"


def utterance_kind(question: str) -> str:
    """summary / question / instruction / reassurance / explanation / statement. Only 'question' goes to the fact tool."""
    q = normalized(question)
    words = q.split()
    if SUMMARY.search(q):
        return "summary"
    if HYPOTHESIS_START.search(q):
        return "explanation"          # "Maybe it's just from sitting all day?" is a hypothesis, not a fact question
    if "?" in question or (words and words[0] in INTERROG):
        return "question"
    if INSTRUCTION.search(q):
        return "instruction"
    if REASSURE.search(q):
        return "reassurance"
    if EXPLAIN.search(q):
        return "explanation"
    return "statement"


def heuristic_tone(question: str) -> str:
    letters = [c for c in question if c.isalpha()]
    if letters and sum(c.isascii() for c in letters) / len(letters) < 0.6:
        return "unclear"
    q = normalized(question)
    words = q.split()
    if words and len(words) <= 2 and all(w in BACKCHANNEL for w in words):
        return "backchannel"     # a word or two of acknowledgement or interruption: never a new question
    if REPEAT.search(q):
        return "repeat"
    if INSULT.search(question) or INSULT.search(q):
        return "insult"
    if APOLOGY.search(q):
        return "apology"
    if ABSURD.search(q):
        return "absurd"
    if SMALLTALK.search(q):
        return "smalltalk"
    if BLUNT.search(q):
        return "blunt"        # friendly or blunt address: never hostile; at most mildly defensive
    return "neutral"


@dataclass
class PatientMemory:
    case: dict
    spec: dict
    init: dict
    rapport: int = 0
    turn: int = 0
    mood: int = 0                 # index into MOODS
    cool: int = 0                 # calm turns since the last upset; mood eases one step per 3
    grudge: int = 0               # turns during which a new insult ends the consultation
    cold: int = 0                 # turns of curt answers left (an apology only partly helps)
    left: bool = False
    leave_reason: str = ""
    asked: dict[str, int] = field(default_factory=dict)      # times a fact was actually said
    touched: dict[str, int] = field(default_factory=dict)    # times the doctor raised it (said or not)
    disclosed: set[str] = field(default_factory=set)
    last: str | None = None
    unknowns: int = 0
    last_unknown: str = ""
    opened: bool = False          # the patient has spoken at least once: the opening line is spent
    utterances: list = field(default_factory=list)   # what the patient actually said (client transcripts)
    released: dict = field(default_factory=dict)  # fact id -> every text released for it (to match what he actually said)
    spoken: set = field(default_factory=set)     # facts the patient has actually SPOKEN (from client transcripts)
    hook_active: bool = False      # the browser reports every doctor transcript (hear): the mood machine runs there, not in the tool
    last_manner: str = "neutral"
    pending_medical: str = ""      # a medical question was heard and no tool call has happened yet
    critical: list = field(default_factory=list)   # assistant-style phrases the patient actually said (critical failures)
    untooled: list = field(default_factory=list)   # medical questions the model answered without calling the memory tool
    like_said_used: bool = False   # "like I said" is allowed once per session
    order: list = field(default_factory=list)                # fact ids in the order they were said
    said: dict[str, str] = field(default_factory=dict)       # fact id -> the text the patient was last given

    def __post_init__(self):
        self._facts = {f["id"]: f for f in self.case["facts"]}
        self._aliases = {i: tuple(normalized(a) for a in f.get("aliases", ())) for i, f in self._facts.items()}
        self._jargon = tuple(normalized(t) for t in self.case["vocabulary"]["does_not_understand"])

    @property
    def mood_name(self) -> str:
        return MOODS[self.mood]

    # ---- classification: keyword aliases (instant). The LLM is only asked about tone when needed.
    def match(self, question: str) -> list[str]:
        q = normalized(question)
        if q in ("where", "where exactly", "where about", "whereabouts", "which side", "how bad", "what kind", "what is it like"):
            return ["cc_tight"]          # one-word follow-ups about the complaint
        return [i for i in ORDER if any(a and contains(q, a) for a in self._aliases[i])]

    def tone_for(self, question: str) -> str:
        """Instant and rule-based: nothing here can delay a reply or mislabel a friendly line as hostile."""
        return heuristic_tone(question)

    # ---- fact text under persona, rapport and mood
    def _level(self) -> int:
        return max(self.mood, 2 if self.cold > 0 else 0)

    def _text(self, fid: str, direct: bool = False) -> tuple[str, str]:
        fact, variants = self._facts[fid], self.init.get("variants", {}).get(fid, {})
        if fid == "ice":
            return self._ice(direct), "ice"
        count, calm = self.asked.get(fid, 0), self.rapport >= 1
        # PWP level semantics: for H and C a HIGHER level means a LOWER trait (1 = honest / exact recall).
        h_level, c_level = self.init["hexaco"]["H"], self.init["hexaco"]["C"]
        if "downplayed" in variants and ((h_level >= 2 and count == 0 and not calm) or self._level() >= 2):
            return variants["downplayed"], "downplayed"
        if "fuzzy" in variants and c_level >= 2 and not calm:
            return variants["fuzzy"], "fuzzy"
        return fact["value"], "truthful"

    def _ice(self, direct: bool = False) -> str:
        ice = self.spec["ice"]
        parts = [ice["idea"], ice["expectation"]]
        # a direct question about the worry ("you're worried it's your heart?") is real elicitation: no second touch needed,
        # but the persona's rapport threshold still applies (the downplayer denies until rapport is high)
        deep = (self.rapport >= self.spec["gating"]["concern_rapport"] and (self.touched.get("ice", 0) >= 1 or direct)
                and self._level() < 2)
        if deep:   # the hidden worry: needs rapport AND the doctor coming back to it
            parts.insert(1, ice["concern_short"])
        return " ".join(parts)

    def _gate(self, fid: str) -> str:
        """'say', or 'withheld'. Tier-3 facts need rapport at the persona's threshold AND a follow-up."""
        tier, lvl = self._facts[fid]["tier"], self._level()
        if fid == "cc_tight":
            return "say"                           # tier 0: the presenting complaint is never blocked
        if lvl >= 3 and fid not in self.disclosed:
            return "withheld"                      # angry: nothing new
        if lvl == 2 and tier >= 2 and "downplayed" not in self.init.get("variants", {}).get(fid, {}) \
                and fid not in self.disclosed:
            return "withheld"                      # irritated or cold: nothing beyond the minimal answer
        if fid == "family_hx" and not (self.rapport >= self.spec["gating"]["family_hx_rapport"]
                                       and self.touched.get(fid, 0) >= 1 and lvl < 2):
            return "withheld"
        return "say"

    # ---- mood machine
    def _apply_tone(self, tone: str) -> str | None:
        """Update mood; return the manner label. Sets self.left on a second insult."""
        if tone == "insult":
            if self.mood == 3 or self.grudge > 0:
                self.left, self.leave_reason = True, "The doctor insulted the patient a second time."
                return "insulted"
            self.mood, self.grudge, self.cold, self.cool = 3, 6, 6, 0
            self.rapport = max(-2, self.rapport - 2)
            return "insulted"
        if tone == "absurd":
            self.mood = 1 if self.mood < 1 else max(self.mood, 2)
            self.cool = 0
            return "absurd"
        if tone == "apology":
            if self.mood >= 2:
                self.mood -= 1
            self.cold, self.cool = max(self.cold, 4), 0
            return "apology"
        if tone == "unclear":
            return "unclear"
        self.cool += 1                                   # ordinary turn: anger decays slowly
        if self.mood and self.cool >= 3:
            self.mood, self.cool = self.mood - 1, 0
        return None

    def advance(self, question: str, tone: str) -> str:
        """Run the mood machine and rapport on one doctor utterance. Returns the manner label."""
        self.grudge, self.cold = max(0, self.grudge - 1), max(0, self.cold - 1)
        manner = self._apply_tone(tone) or "neutral"
        if self.left:
            return manner
        q = normalized(question)
        if tone not in ("insult", "absurd", "apology", "unclear"):
            if any(contains(q, p) for p in WARM) and self.mood < 2:
                self.rapport, manner = min(2, self.rapport + 1), "warm"
            if any(contains(q, p) for p in RUSHED):
                self.rapport, manner = max(-2, self.rapport - 1), "rushed"
        return manner

    def hear(self, text: str) -> dict:
        """Every final doctor transcript lands here, whether or not the model calls the memory tool."""
        self.hook_active = True
        tone = heuristic_tone(text)
        if self.left or tone == "backchannel":
            return {"mood": "left" if self.left else self.mood_name, "left": self.left, "rapport": self.rapport, "tone": tone}
        self.turn += 1
        self.last_manner = self.advance(text, tone)
        kind = utterance_kind(text)
        if kind == "question" and tone in ("neutral", "warm", "blunt") and (self.match(text) or any(contains(normalized(text), p) for p in BROAD)):
            self.pending_medical = text         # if the patient answers without calling the tool, note_patient_utterance logs it
        return {"mood": "left" if self.left else self.mood_name, "left": self.left, "reason": self.leave_reason,
                "rapport": self.rapport, "band": band(self.rapport), "tone": tone, "exit_line": self.spec["exit_line"]}

    def note_patient_utterance(self, text: str) -> None:
        opening = normalized(self.spec["opening_line"])[:25]
        if opening and normalized(text).startswith(opening):    # the scripted opening line is allowed without the tool
            self.pending_medical = ""
            return
        if self.pending_medical and text.strip():
            self.untooled.append({"question": self.pending_medical, "answer": text[:160]})
            print(f"[untooled medical answer] {self.pending_medical!r} -> {text[:80]!r}", flush=True)
        self.pending_medical = ""

    def ask(self, question: str, matched: list[str] | None = None, tone: str | None = None) -> dict:
        self.turn += 1
        if self.left:
            return self._left_out()
        tone = tone or heuristic_tone(question)
        if tone == "backchannel":     # touches nothing: no counters, mood, facts or rapport
            return {"manner": "neutral", "rapport_band": band(self.rapport), "mood": self.mood_name, "say": [],
                    "withheld": [], "backchannel": True,
                    "guidance": ("They only said a word or two (an acknowledgement or an interruption). Do not restart or "
                                 "repeat your answer or your opening line. React in a few words ('Hm?') or pick up where you "
                                 "stopped ('...as I was saying'). No new facts.")}
        if self.hook_active:        # the mood machine already ran on the transcript (hear); the tool only reads it
            manner = self.last_manner
        else:
            manner = self.advance(question, tone)
        if self.left:
            return self._left_out()
        self.pending_medical = ""   # the model did call the tool for this turn
        q = normalized(question)
        out: dict = {"manner": manner, "rapport_band": band(self.rapport), "mood": self.mood_name,
                     "say": [], "withheld": []}
        if tone == "unclear":
            out["unclear"] = True
            out["guidance"] = ("You could not understand that (another language, mumbling or nonsense). Say "
                               "'Sorry, what?' or 'Come again?' in your own way. Do not answer with any symptom.")
            return out
        if tone in ("insult", "absurd"):
            out["guidance"] = ("The doctor was out of order or made no sense. React as your persona does, in your "
                               "current mood. Do not answer a health question and do not steer back to the consultation.")
            if tone == "insult":
                out["guidance"] += (" You are angry now but you do NOT leave: you may say you are fed up and warn him once, in your "
                                    f"own words, e.g. '{self.spec['warning_line']}'. Leaving is not up to you; the system tells you when.")
            return out
        kind = utterance_kind(question) if tone in ("neutral", "warm", "blunt", "smalltalk") else "question"
        if kind in ("summary", "explanation", "reassurance", "instruction") or (kind == "statement" and not self.match(question)
                                                                              and len(q.split()) > 2 and tone not in ("smalltalk", "blunt")
                                                                              and "cc_tight" in self.disclosed):
            rx = self.spec["reactions"]
            key = kind if kind != "explanation" else ("explanation_concerning" if CONCERNING.search(question) else "explanation_benign")
            if kind == "reassurance" and self.mood < 2:
                self.rapport = min(2, self.rapport + 1)
                out["rapport_band"] = band(self.rapport)
            out["statement"], out["reaction"] = kind, rx.get(key, rx["statement"])
            if kind == "summary":
                out["check_against"] = [{"id": i, "text": t} for i, t in self.said.items() if i in self.spoken or not self.spoken]
            out["guidance"] = ("The doctor made a STATEMENT (" + kind + "), not a question. React in character as 'reaction' says. "
                               "Do NOT restate your complaint or symptoms and do not say 'like I said'. Add no new facts.")
            return out
        if tone == "repeat":
            heard = [i for i in self.order if i in self.spoken] or self.order
            pool = heard[:3] if FROM_START.search(question) else heard[-2:]
            out["repeat_request"] = True
            out["restate"] = [{"id": i, "text": self.said[i]} for i in pool if i in self.said]
            out["guidance"] = ("They did not catch it or asked to hear it again. Restate the content of 'restate' in DIFFERENT "
                               "words, briefly and in your own style. Never refuse, never say you already said it, add no new "
                               "facts. If 'restate' is empty, say what brought you in, minimised or not as your style is. "
                               "Your style for this: " + self.spec["reactions"]["repeat_request"])
            if not out["restate"]:
                out["restate"], tone = [], "neutral"
                ids0 = ["cc_tight"]
                text, variant = self._text("cc_tight")
                out["say"].append({"id": "cc_tight", "text": text, "variant": variant, "repeat": False})
                self.disclosed.add("cc_tight"); self.said["cc_tight"] = text; self.order.append("cc_tight")
            return out
        ids = matched if matched is not None else self.match(question)
        jargon = [t for t in self._jargon if contains(q, t)]
        if jargon:
            for i in ids[:1]:
                self.touched[i] = self.touched.get(i, 0) + 1
            out["jargon"], out["topic"] = jargon, (ids[0] if ids else None)
            out["guidance"] = ("You did not understand: " + ", ".join(jargon) + ". React as your persona does to "
                               "jargon. Do not answer the medical question until it is put in plain words.")
            return out
        if any(contains(q, p) for p in INVITE) and self._level() < 3:
            ask = self.spec["questions_for_doctor"]
            out["ask_doctor"] = list(ask["always"]) + (list(ask["when_open"]) if self.rapport >= 1 else [])
            return out
        if not ids and any(contains(q, p) for p in MORE) and self.last:
            nxt = [i for i in ORDER[ORDER.index(self.last) + 1:] if i not in self.disclosed and self._facts[i]["tier"] == 1]
            ids = nxt[:1] or [self.last]
        if not ids and tone == "blunt" and len(q.split()) <= 4:
            out["unknown"] = True
            out["guidance"] = ("That was friendly or blunt address, not an insult ('brother', 'mate', 'man' are normal). "
                               "Ignore it or answer; at most mildly defensive. Never take offence, never ask what they "
                               "just called you. No new facts.")
            return out
        if not ids and len(q.split()) <= 2 and "?" not in question and tone in ("neutral", "smalltalk", "warm"):
            out["backchannel"] = True      # a stray word or two that matches nothing (e.g. a mis-heard "Hej.")
            out["guidance"] = ("They only said a word or two. Do not restart or repeat your answer or your opening line: "
                               "'Hm?' or 'Sorry, what?', or pick up where you stopped. No new facts.")
            return out
        broad_route = False
        if not ids and any(contains(q, p) for p in BROAD):
            broad_route = True
            nxt = [i for i in ("cc_tight",) + SYMPTOMS if i not in self.disclosed]
            if nxt:
                ids = nxt[:1]
            else:
                out["unknown"] = True
                out["guidance"] = ("That is everything you have noticed; say so in your own way, minimised if that is your "
                                   "style, and add nothing new. Do not claim to know nothing.")
                return out
        if not ids and "cc_tight" not in self.disclosed and tone in ("neutral", "warm", "blunt"):
            ids = ["cc_tight"]       # the doctor has not heard why you came: any open line is about that
        if (ids and self.spec.get("volunteer_on_open") and "cc_tight" not in self.disclosed
                and ids[0] != "cc_tight" and self._level() < 2):
            ids = ["cc_tight"] + ids  # the talkative patient volunteers the complaint first
        if ids == ["cc_tight"] and self.spec.get("volunteer_on_open") and "onset" not in self.disclosed \
                and "cc_tight" not in self.disclosed and self._level() < 2:
            ids = ["cc_tight", "onset"]
        if not ids and tone == "blunt":
            out["unknown"] = True
            out["guidance"] = ("That was friendly or blunt, not an insult. React briefly in character, at most mildly "
                               "defensive. Never take offence, and do not ask what they just called you.")
            return out
        if not ids and tone == "smalltalk":
            out["unknown"] = True
            out["guidance"] = ("Small talk or a question about who you are (name, age, job, family, home). Answer naturally and personally from "
                               "your identity and life details. No health topic. Never stay silent.")
            return out
        if not ids and manner == "warm":
            out["unknown"] = True
            out["guidance"] = ("The doctor was kind but asked nothing. React as your persona does to kindness, in a few words. "
                               "No fact, no 'not that I've noticed'.")
            return out
        if not ids:
            n, again = self.unknowns, q == self.last_unknown
            self.unknowns, self.last_unknown = n + 1, q
            out["unknown"] = True
            if again:
                out["guidance"] = ("They asked this again. Do not repeat your last answer: engage in character. React to the repeated "
                                   "question ('Chess? What's that got to do with anything?'), or answer from already_said. Never ask the "
                                   "doctor what they want to know. Never claim not to know your own symptoms.")
                return out
            out["guidance"] = ("Nothing NEW in your memory for this. Answer from already_said and your persona: if they ask "
                               "about something you already told them (where, what it feels like, when), answer it "
                               "naturally and consistently. If it is small talk about your life, answer from your life "
                               "details. Only for a symptom or habit that is genuinely not part of your story say a plain "
                               "minimal absence, worded differently each time, e.g. '" + ABSENT[n % len(ABSENT)] + "'. "
                               "Never claim not to know your own symptoms or that it 'never came up'; never contradict "
                               "already_said. A minimiser plays things down ('a bit, that's all'); he does not feign "
                               "ignorance. Never invent a medical detail.")
            return out
        for fid in ids[:MAX_FACTS]:
            gate = self._gate(fid)
            direct = fid == "ice" and bool(DIRECT_CONCERN.search(question))
            text, variant = self._text(fid, direct) if gate == "say" else ("", "")
            if fid == "ice" and gate == "say" and direct and self.rapport < self.spec["gating"]["concern_rapport"]:
                out["ice_denied"] = True
                out["guidance"] = ("They asked directly whether you are worried. You are not ready to admit it: dismiss it in "
                                   "character ('Heart? No. It's nothing.'). Do not confirm any worry.")   # before touched: "second touch" is relative
            self.touched[fid] = self.touched.get(fid, 0) + 1
            if gate != "say":
                out["withheld"].append(fid)
                continue
            out["say"].append({"id": fid, "text": text, "variant": variant, "repeat": fid in self.spoken})
            self.disclosed.add(fid)
            self.said[fid] = text
            self.released.setdefault(fid, []).append(text)
            if fid not in self.order:
                self.order.append(fid)
            self.asked[fid] = self.asked.get(fid, 0) + 1
            self.last = fid
        if any(x["repeat"] for x in out["say"]) and "guidance" not in out:
            out["guidance"] = ("You already told them this and they are asking again (where it is, what it feels like...). Answer again in a "
                               "few DIFFERENT words, briefly and in your style. Never stay silent and never refuse.")
        negs = [x for x in out["say"] if self._facts[x["id"]].get("negative")]
        for x in negs:
            x["negative"] = True
        if negs:
            out["negative_rule"] = ("These are pertinent NEGATIVES. Answer only the specific symptom the doctor named with a plain "
                                    "'No.' (or 'No, nothing like that.'). Never list the others and never volunteer them.")
        if len(ids) == 1 and ids[0] in SYMPTOMS and broad_route:
            out["guidance"] = ("They asked broadly about other symptoms: give just this ONE symptom, minimised if that is your style "
                               "('a bit puffed on the stairs, that's all'), and stop. No negatives, no extras.")
        if out["withheld"] and not out["say"]:
            out["guidance"] = ("You do not want to go into this now. Deflect in character in a few words (trail off, "
                               "change the subject or ask why it matters). Say nothing about the topic itself.")
        return out

    def _left_out(self) -> dict:
        return {"left": True, "reason": self.leave_reason, "mood": "left", "manner": "insulted", "rapport_band": band(self.rapport),
                "say": [], "withheld": [], "exit_line": self.spec["exit_line"],
                "guidance": "You are leaving. Say your exit line in character, once, and nothing else."}

    def mark_spoken(self, text: str) -> None:
        """Which released facts did the patient actually say? ('like I said' is only for spoken content.)"""
        toks = lambda t: {w for w in re.findall(r"[a-z]{3,}", (t or "").lower()) if w not in STOP}
        said = toks(text)
        for fid, texts in self.released.items():
            for t in texts:
                want = toks(t)
                if fid not in self.spoken and want and len(want & said) >= min(2, len(want)) and len(want & said) / len(want) >= 0.3:
                    self.spoken.add(fid)

    def opening(self) -> str:
        return self.spec["opening_line"]

    def tool_output(self, question: str, matched: list[str] | None = None, tone: str | None = None) -> str:
        res = self.ask(question, matched, tone)
        now = {x["id"] for x in res.get("say", [])}
        allowed = (not self.like_said_used) and any(x.get("repeat") for x in res.get("say", []))
        if allowed:
            self.like_said_used = True
        res["like_i_said_allowed"] = allowed
        res["your_last_lines"] = self.utterances[-3:]
        res["already_said"] = [{"id": i, "text": t} for i, t in self.said.items() if i not in now and i in self.spoken]
        res["released_not_yet_spoken"] = [i for i in self.said if i not in now and i not in self.spoken]
        res["rule"] = ("Say only what is in 'say', in your own words and persona voice; do not read it out. Add no "
                       "medical fact. Items marked repeat: refer back in a few words, never say them in full again. Never repeat any of "
                       "your_last_lines word for word. Everything in already_said is true and settled: never contradict it, answer follow-ups about it naturally.")
        return json.dumps(res, ensure_ascii=False)
