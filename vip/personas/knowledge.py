"""Local retrieval over reusable clinical interview questions and guideline notes."""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .schemas import DoctorPersona, InterviewMessage, PublicCase

TIERS = ("foundational", "intermediate", "advanced")


@dataclass(frozen=True)
class Question:
    id: str
    collection: str
    tier: str
    question: str
    note: str
    source: str | None = None
    keywords: tuple[str, ...] = ()
    after: tuple[str, ...] = ()
    requires_evidence: tuple[str, ...] = ()
    requires_affirmative: tuple[str, ...] = ()
    evidence_from: str | None = None
    essential: bool = False
    hypotheses: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def questions() -> tuple[Question, ...]:
    data = json.loads(Path(__file__).with_name("knowledge_data.json").read_text(encoding="utf-8"))
    sources = data["sources"]
    return tuple(
        Question(
            id=node["id"], collection=node["collection"], tier=node["tier"],
            question=node["question"], note=node["note"], source=sources.get(node.get("source")),
            keywords=tuple(node.get("keywords", ())), after=tuple(node.get("after", ())),
            requires_evidence=tuple(node.get("requires_evidence", ())),
            requires_affirmative=tuple(node.get("requires_affirmative", ())),
            evidence_from=node.get("evidence_from"),
            essential=node.get("essential", False),
            hypotheses=tuple(node.get("hypotheses", ())),
        )
        for node in data["nodes"]
    )


def _matches(term: str, text: str) -> bool:
    return re.search(rf"\b{re.escape(term.casefold())}(?:s|es)?\b", text.casefold()) is not None


def affirmative(text: str) -> bool:
    normalized = text.casefold().replace("’", "'")
    if re.match(r"\s*no\b", normalized) or re.search(
        r"\b(?:can't|cannot|don't|do not|aren't|are not|isn't|is not|rather not|prefer not|rather talk|"
        r"not private|not alone|not comfortable|not okay|not safe)\b",
        normalized,
    ):
        return False
    return re.search(r"\b(?:yes|yeah|of course|we're alone|just us|go ahead|this is private)\b", normalized) is not None or bool(
        re.fullmatch(r"\s*(?:sure|okay|ok|fine)[.!]?\s*", normalized)
    )


def _observed_cue(term: str, text: str) -> bool:
    """Use a cue only when the nearby words do not negate it."""
    text = text.casefold().replace("’", "'")
    for match in re.finditer(rf"\b{re.escape(term.casefold())}(?:s|es)?\b", text):
        clause = re.split(r"[.!?,;:]|\bbut\b", text[:match.start()])[-1]
        nearby = " ".join(clause.split()[-6:])
        if not re.search(r"\b(?:no|not|never|without|\w+n't)\b", nearby):
            return True
    return False


def retrieve(
    persona: DoctorPersona, public: PublicCase, history: tuple[InterviewMessage, ...],
    *, asked: tuple[str, ...] = (), rank: bool = True,
) -> tuple[Question, ...]:
    """Return eligible notes ordered by observed cue relevance and collection fit."""
    knowledge = persona.knowledge
    accessible = tuple(
        node for node in questions()
        if node.collection in ("general", public.presentation)
        and (node.essential or (node.collection in knowledge.collections
                               and TIERS.index(node.tier) <= TIERS.index(knowledge.tier)))
    )
    by_question = {node.question: node.id for node in accessible}
    covered = set(asked)
    confirmed = set()
    answers = {}
    for message, reply in zip(history, history[1:]):
        if message.role != "doctor" or reply.role != "patient" or message.text not in by_question:
            continue
        question_id = by_question[message.text]
        covered.add(question_id)
        answers[question_id] = reply.text
        if affirmative(reply.text):
            confirmed.add(question_id)
        else:
            confirmed.discard(question_id)
    covered.update(by_question[m.text] for m in history if m.role == "doctor" and m.text in by_question)

    patient_speech = [m.text for m in history if m.role == "patient"]
    observed = "\n".join([public.chief_complaint, *patient_speech])
    latest = patient_speech[-1] if patient_speech else public.chief_complaint
    concepts = {c.casefold().replace("_", " ") for c in knowledge.concepts}

    def relevance(node: Question) -> tuple[int, int, bool]:
        terms = node.keywords
        labels = {node.id.replace("_", " "), *terms}
        return (
            sum(_matches(term, latest) for term in terms),
            sum(_matches(term, observed) for term in terms) + len(labels & concepts),
            node.collection == public.presentation,
        )

    eligible = (
        node for node in accessible
        if node.id not in covered
        and set(node.after) <= covered
        and set(node.requires_affirmative) <= confirmed
        and (not node.requires_evidence or any(
            _observed_cue(term, answers.get(node.evidence_from, "") if node.evidence_from else observed)
            for term in node.requires_evidence
        ))
    )
    return tuple(sorted(eligible, key=relevance, reverse=True)) if rank else tuple(eligible)


def select_question(
    candidates: tuple[Question, ...], persona: DoctorPersona, public: PublicCase,
) -> Question | None:
    """Choose a reusable canonical question with persona-specific priorities."""
    focus = {
        "respiratory": ("respiratory_pattern", "respiratory_triggers"),
        "neurology": ("headache_pattern", "headache_associated"),
        "psychosocial": ("psychosocial_stress", "impact"),
    }[public.presentation]
    safety = {
        "respiratory": ("respiratory_red_flags", "respiratory_reliever", "respiratory_night", "respiratory_access", "respiratory_exacerbations"),
        "neurology": ("headache_red_flags", "headache_neurology", "headache_aura", "headache_painkillers"),
        "psychosocial": ("psychosocial_privacy", "psychosocial_permission", "psychosocial_safety", "psychosocial_harm", "psychosocial_support"),
    }[public.presentation]
    priorities = {
        "novice": ("onset", "medication", *focus, "impact"),
        "checklist": ("onset", *focus, "impact", "medication", "concern"),
        "anchoring": (*focus, "onset", "medication"),
        "overconfident": (*focus, "medication", "impact"),
        "rushed": ("impact", "medication", *focus),
        "empathetic": ("opening", "concern", "impact", *safety, *focus),
        "dismissive": ("medication", "onset", "impact", *focus),
        "leading": (*focus, "concern", "impact"),
        "balanced": ("opening", *focus, *safety, "onset", "medication", "impact"),
        "expert": ("opening", *safety, *focus, "impact", "onset"),
    }[persona.reasoning.strategy]
    by_id = {node.id: node for node in candidates if len(node.question.split()) <= persona.max_words}
    for question_id in priorities:
        if question_id in by_id:
            return by_id[question_id]
    return next(iter(by_id.values()), None)
