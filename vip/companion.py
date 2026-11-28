"""A companion in the room: the spouse (or daughter) came along and knows the patient's real habits.

Real consultations are rarely one-to-one, and collateral history is a core skill: a good student brings the
companion in ("Anna, what have you noticed?"). With one voice, the companion speaks through the patient as
reported speech ("Anna's giving me a look... she says it's every day."), which sounds natural on audio.

It is wired into the disclosure gate, not around it: the companion may only correct a fact the gate already
lets the patient talk about in its downplayed form (tier 2, `minimised`), and only when the student earns it:
by addressing the companion directly, or by coming back to the same topic. Tier-3 fears stay the patient's
own; the companion never volunteers them.
"""

from __future__ import annotations

import re

ADDRESS = re.compile(r"\b(your (wife|husband|partner|daughter|son)|has (she|he) noticed|does (she|he) (think|say)|"
                     r"what do you think|you've noticed|would you agree|from your side)\b", re.I)


def who(case: dict) -> dict:
    """Name and relation of the companion, from the case's family line."""
    fam = str(case.get("identity", {}).get("family", ""))
    sex = str(case.get("identity", {}).get("sex", "")).lower()
    m = re.search(r"married to (\w+)", fam)
    if m:
        rel = "wife" if sex.startswith("m") else "husband"
        return {"name": m.group(1), "relation": rel, "pronoun": "she" if rel == "wife" else "he"}
    m = re.search(r"a daughter(?: in \w+)?", fam)
    if m or "daughter" in fam:
        return {"name": "my daughter", "relation": "daughter", "pronoun": "she"}
    rel = "partner"
    return {"name": "my partner", "relation": rel, "pronoun": "they"}


def block(case: dict) -> str:
    c = who(case)
    name, pr = c["name"], c["pronoun"]
    return "\n".join([
        "", "", f"TODAY YOUR {c['relation'].upper()} CAME WITH YOU ({name}) and sits next to you.",
        f"You are the only voice: when {name} reacts or speaks, you report it in your own words, e.g. "
        f"\"{name}'s giving me a look.\" / \"{pr.capitalize()} says I should tell you properly.\" (only your FACTS may "
        f"be in what {pr} says; never invent how often or how much)",
        f"{name} wants you to tell the doctor the truth, but only speaks when the CASE FACTS line says so.",
        f"If the doctor talks to {name} directly, answer with what {pr} says, as reported speech, about what "
        f"{pr} has noticed at home; {pr} knows nothing medical beyond your facts.",
        "Your deepest fear stays yours: never let the companion tell it.",
    ])


def note(case: dict, allowed: list[dict], facts: dict, asked: dict, question: str,
         said: dict | None = None) -> tuple[str, list[str]]:
    """Per-turn line: which downplayed facts the companion corrects now. Returns (note, fact ids made true)."""
    c = who(case)
    earned = bool(ADDRESS.search(question or "")) or c["name"].lower() in (question or "").lower()
    lines, ids = [], []
    for a in allowed:
        f = facts.get(a["id"], {})
        if f.get("tier") != 2:
            continue
        first_truth = a["variant"] == "true" and (said or {}).get(a["id"]) != "true"
        if a["variant"] == "minimised" and (earned or asked.get(a["id"], 0) >= 2) or (earned and first_truth):
            lines.append(f"- [{a['id']}] {c['name']} cuts in with the truth. START your reply by reporting what "
                         f"{c['pronoun']} says (\"{c['name']}'s shaking {'her' if c['pronoun'] == 'she' else 'his' if c['pronoun'] == 'he' else 'their'} "
                         f"head... {c['pronoun']} says ...\"), then grudgingly confirm it yourself. The truth: {f['value']}")
            ids.append(a["id"])
    return "\n".join(lines), ids
