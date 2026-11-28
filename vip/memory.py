"""Patient memory: which case facts the patient may say right now.

The Realtime model plays the personality; this module is the only source of facts. Disclosure grid
and persona initialisation follow PatientsWithPersonality (Schlager et al., MIT; see NOTICE-PWP.md):
lifestyle facts go truthful or downplayed (Honesty-Humility), medical details exact or fuzzy
(Conscientiousness). Gating by tier and rapport (-2..2) reuses the persona engine's phrase lists.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from vip.personas.patient import PRESSURING, REASSURING, contains, normalized

DATA = Path(__file__).parent / "data"
WARM = REASSURING + ("that sounds", "that must be", "i understand", "i m sorry", "no rush",
                     "no judgement", "no judgment", "how are you coping", "that s understandable",
                     "worrying", "scary")
RUSHED = PRESSURING + ("next question", "let s move on", "moving on", "quickly", "in a hurry")
INVITE = ("any questions", "questions for me", "anything you want to ask", "anything you d like to ask",
          "anything you would like to ask")
MORE = ("tell me more", "more about that", "go on", "can you elaborate", "anything more", "what else")
FILLER_FREE = ("anything else", "on your mind")
MAX_FACTS = 2
ORDER = ["cc_tight", "onset", "duration", "radiation", "breathless", "rest_pain", "bp_meds", "other_meds",
         "allergies", "smoking", "alcohol", "exercise_diet", "pmh", "cholesterol", "family_hx", "ice",
         "negatives"]


def load(case_id: str, persona_id: str) -> tuple[dict, dict, dict]:
    case = json.loads((DATA / f"case_{case_id}.json").read_text())
    spec = json.loads((DATA / "persona_specs" / f"{persona_id}.json").read_text())
    init = json.loads((DATA / "persona_init" / f"{persona_id}.json").read_text())
    return case, spec, init


def band(rapport: int) -> str:
    return "tense" if rapport < 0 else "baseline" if rapport == 0 else "open"


@dataclass
class PatientMemory:
    case: dict
    spec: dict
    init: dict
    rapport: int = 0
    turn: int = 0
    asked: dict[str, int] = field(default_factory=dict)
    disclosed: set[str] = field(default_factory=set)
    last: str | None = None

    def __post_init__(self):
        self._facts = {f["id"]: f for f in self.case["facts"]}
        self._aliases = {i: tuple(normalized(a) for a in f.get("aliases", ())) for i, f in self._facts.items()}
        self._jargon = tuple(normalized(t) for t in self.case["vocabulary"]["does_not_understand"])

    # ---- classification: keyword aliases (instant). LLM fallback is in match_async.
    def match(self, question: str) -> list[str]:
        q = normalized(question)
        return [i for i in ORDER if any(a and contains(q, a) for a in self._aliases[i])]

    def _text(self, fid: str) -> tuple[str, str]:
        """(text, variant) for a fact under this persona and the current rapport."""
        fact, variants = self._facts[fid], self.init.get("variants", {}).get(fid, {})
        if fid == "ice":
            return self._ice(), "ice"
        count = self.asked.get(fid, 0)
        calm = self.rapport >= 1
        # PWP level semantics: for H and C a HIGHER level means a LOWER trait (1 = honest / exact recall).
        h_level, c_level = self.init["hexaco"]["H"], self.init["hexaco"]["C"]
        if "downplayed" in variants and h_level >= 2 and count == 0 and not calm:
            return variants["downplayed"], "downplayed"
        if "fuzzy" in variants and c_level >= 2 and not calm:
            return variants["fuzzy"], "fuzzy"
        return fact["value"], "truthful"

    def _ice(self) -> str:
        ice = self.spec["ice"]
        parts = [ice["idea"], ice["expectation"]]
        if self.rapport >= self.spec["gating"]["concern_rapport"]:
            parts.insert(1, ice["concern_short"])
        return " ".join(parts)

    def _allowed(self, fid: str) -> bool:
        if fid == "family_hx":
            return self.rapport >= self.spec["gating"]["family_hx_rapport"]
        return True

    def ask(self, question: str, matched: list[str] | None = None) -> dict:
        self.turn += 1
        q = normalized(question)
        manner = "neutral"
        if any(contains(q, p) for p in WARM):
            self.rapport, manner = min(2, self.rapport + 1), "warm"
        if any(contains(q, p) for p in RUSHED):
            self.rapport, manner = max(-2, self.rapport - 1), "rushed"
        out: dict = {"manner": manner, "rapport_band": band(self.rapport), "say": [], "withheld": []}
        jargon = [t for t in self._jargon if contains(q, t)]
        if jargon:
            out["jargon"] = jargon
            out["guidance"] = ("You did not understand: " + ", ".join(jargon) + ". React as the persona does to jargon. "
                               "Do not answer the medical question until it is put in plain words.")
            return out
        if any(contains(q, p) for p in INVITE):
            ask = self.spec["questions_for_doctor"]
            out["ask_doctor"] = list(ask["always"]) + (list(ask["when_open"]) if self.rapport >= 1 else [])
            return out
        ids = matched if matched is not None else self.match(question)
        if not ids and any(contains(q, p) for p in MORE) and self.last:
            # "tell me more": the next plain tier-1 detail not yet said, else repeat the last topic
            nxt = [i for i in ORDER[ORDER.index(self.last) + 1:] if i not in self.disclosed and self._facts[i]["tier"] == 1]
            ids = nxt[:1] or [self.last]
        if not ids:
            out["unknown"] = True
            out["guidance"] = ("Nothing in your memory about this. Be vague and short, like 'not that I've "
                               "noticed... why?'. Never a firm yes or no. Do not invent anything.")
            return out
        for fid in ids[:MAX_FACTS]:
            if not self._allowed(fid):
                out["withheld"].append(fid)
                continue
            text, variant = self._text(fid)
            out["say"].append({"id": fid, "text": text, "variant": variant, "repeat": fid in self.disclosed})
            self.disclosed.add(fid)
            self.asked[fid] = self.asked.get(fid, 0) + 1
            self.last = fid
        if out["withheld"] and not out["say"]:
            out["guidance"] = ("You do not want to go into this yet. Deflect in character with something "
                               "short and do not mention the withheld topic.")
        return out

    def opening(self) -> str:
        return self.spec["opening_line"]

    def tool_output(self, question: str, matched: list[str] | None = None) -> str:
        res = self.ask(question, matched)
        res["rule"] = "Say only what is in 'say', in your own words and persona voice. Add no medical fact."
        return json.dumps(res, ensure_ascii=False)
