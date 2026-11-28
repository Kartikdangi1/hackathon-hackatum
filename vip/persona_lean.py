"""Generate a LEAN patient character for any case (Patient Constructor / generated cases): characters, not rulebooks.

The generator asks the text model for the lean fields (vip/persona_spec.py LEAN_KEYS), then CHECKS the result in code: format, no
rule pile, and the leak test (no case medical value in the persona text). It regenerates with the failures named, up to `tries` times.
Rules that must never fail are not asked of the model: the engine gate, the validator, the mood machine and the shared rules do that.
Wire it where a new patient is created:  persona = await persona_lean.generate(case, archetype="downplayer")
"""

from __future__ import annotations

import json

from vip import llm, persona_spec

ARCHETYPES = {
    "downplayer": "plays everything down, dry, short answers, jokes when it gets close to home",
    "anxious": "talks a lot, worries out loud, apologises, asks if it is serious",
    "defensive": "proud and guarded, suspicious of pills and jargon, softens when treated with respect",
    "sceptical": "has been dismissed before, tests the doctor, opens up once taken seriously",
    "stoic": "polite, understated, never wants to be a trouble, deflects with a dry remark",
    "overwhelmed": "stretched thin, apologises for everything, puts everyone else first",
}

PROMPT = """You write ONE patient character for a medical-school history-taking simulator. Write a person, not a rulebook.
The patient: {identity}. Archetype: {arch}.
Principles: specifics over adjectives (real first names, places, routines, small stories); motives over rules (WHY they hold back, what
they want, what they fear); examples over descriptions (sample lines, never explanatory). One short line on how they react to kindness
versus pressure. NO rules in the text: no sentence caps, no 'never ...' lists, no mention of tiers, facts or the simulation.
The persona text must contain NONE of these (they belong to the medical case, which reaches the patient another way): {forbidden}.
Do not state the hidden fear's details; keep fears general ("something that changes how he lives").
Return ONLY JSON with these keys: who_they_are (string, 2-4 sentences), a_normal_day (string), stories (3-4 short strings),
opinions_and_contradictions (4-5 strings), own_theory (string), health_literacy (string), what_drives_them {{wants, afraid_of,
will_ask (list of 3), hopes_doctor_wont, why_they_hold_back}}, sample_lines (5-6 short spoken lines), how_they_react (one line),
style (one line), disclosure (one line)."""


async def generate(case: dict, archetype: str = "downplayer", tries: int = 3) -> dict:
    """A lean persona dict for `case`, or raises ValueError with the last check failures."""
    i = case["identity"]
    system = PROMPT.format(identity=f'{i["name"]}, {i["age"]}, {i["sex"]}, {i["job"]}; {i.get("family", "")}; {i.get("home", "")}',
                           arch=ARCHETYPES.get(archetype, archetype), forbidden=", ".join(persona_spec.leak_terms(case)) or "(none)")
    problems: list[str] = []
    for _ in range(tries):
        msg = "Write the character." + (f" Your last draft failed these checks, fix them: {'; '.join(problems)}" if problems else "")
        p = await llm.chat_json(system, [{"role": "user", "content": msg}], temperature=0.9, max_tokens=1800)
        problems = persona_spec.check_lean(p, case)
        if not problems:
            return p
    raise ValueError("lean persona failed its checks: " + json.dumps(problems))
