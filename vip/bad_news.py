"""Results visit: the student breaks bad news to a patient they already know (SPIKES).

The Avelios brief names two skills students must practise: history-taking AND breaking bad news (slide 3).
Here the same patient comes back a week later for test results. The case's own diagnosis becomes the news;
the persona decides how it lands (the downplayer jokes, then gets angry about his licence; the anxious
patient catastrophises). After the visit, `score()` grades the student on SPIKES (Baile et al. 2000):
Setting, Perception, Invitation, Knowledge, Emotions (empathic responses), Strategy & summary.

Nothing medical is invented at runtime: each case's result is written here, next to the case id.
"""

from __future__ import annotations

import copy
import re

from vip import llm

# The news per case: what the tests showed, what it means for the patient's life, and the fear underneath.
RESULTS = {
    "chest_pain": {
        "tests": "an exercise ECG and a CT scan of the heart arteries last week",
        "result": "two of the heart arteries are badly narrowed (coronary artery disease); the tightness on the "
                  "stairs is the heart not getting enough blood (angina)",
        "plan": "a heart catheter this week, probably a stent; blood thinner and statin from today; stop smoking; "
                "no driving for work until the cardiologist clears it",
        "life_hit": "the job: driving is who you are and pays the bills",
        "fear": "your father died of a heart attack at 58",
        "words": ["narrow", "arter", "angina", "blocked", "coronary", "stent", "catheter"],
    },
    "demo_angina": {
        "tests": "an exercise ECG and a CT scan of the heart arteries last week",
        "result": "two of the heart arteries are badly narrowed (coronary artery disease); the tightness on the "
                  "stairs is the heart not getting enough blood (angina)",
        "plan": "a heart catheter this week, probably a stent; blood thinner and statin from today; stop smoking; "
                "no bus driving until the cardiologist clears it (passenger-licence rules)",
        "life_hit": "your bus licence: twenty-five years behind the wheel, and Anna and the kids rely on that pay",
        "fear": "your father died of a heart attack at 58, exactly your age now",
        "words": ["narrow", "arter", "angina", "blocked", "coronary", "stent", "catheter"],
    },
    "heart_failure": {
        "tests": "a heart ultrasound and a blood test last week",
        "result": "the weak heart you already know about has got weaker since last year, pumping at about a third "
                  "of normal, and fluid is building up again because the water tablets were stopped; that is why "
                  "the breath goes on the stairs and the ankles swell",
        "plan": "water tablets back every day (timed so church is not a problem), weigh yourself every morning, "
                "a heart nurse visit; possibly a short hospital stay to clear the fluid",
        "life_hit": "your independence: living alone, managing on your own, not being a burden",
        "fear": "ending up in hospital or a care home, and being a burden to your daughter in Hamburg",
        "words": ["heart failure", "pumping", "a third", "weak heart", "heart muscle"],
    },
    "diabetes": {
        "tests": "blood tests last week (sugar and HbA1c)",
        "result": "type 2 diabetes, with the long-term sugar very high; that explains the thirst, the toilet trips "
                  "and the tiredness",
        "plan": "tablets (metformin) from today, cutting out the energy drinks, eye and foot checks, a diabetes "
                "course; injections only if this is not enough",
        "life_hit": "your shift work and the energy drinks that get you through it",
        "fear": "your older brother lost a toe to diabetes last year; you are terrified of needles and of losing a foot",
        "words": ["diabet", "metformin", "hba1c", "blood sugar is", "sugar is high"],
    },
}
DEFAULT = {
    "tests": "some tests last week",
    "result": "the tests explain the symptoms and show a condition that needs treatment from now on",
    "plan": "a treatment plan and follow-up",
    "life_hit": "your daily routine",
    "fear": "that it is something serious",
}

OPENING = {
    "downplayer": "So, doc. Good news, I hope? I've got a shift at two.",
    "demo_og": "So, doc. Good news, I hope? I've got the late shift at the depot.",
    "wheezy_teacher": "Hi again. I've got marking to do, so... the results?",
    "thirsty_supervisor": "Hi. Came straight off the night shift. So what did the bloods say?",
    "anxious": "Sorry, I haven't slept. Just... is it bad? You can tell me.",
    "overwhelmed": "Hi. Sorry, I had to rush from school pickup. Have the results come back?",
    "sceptical": "Right. I'm here for the results. Let's hear it.",
    "proud_widow": "Good morning, doctor. I believe you have my results. I'm quite ready.",
    "stoic_senior": "Morning. You've got the results. Let's get on with it.",
}


def leaked_news(case: dict, reply: str, history: list[dict]) -> str:
    """A result word the patient says before the doctor has said it (the patient must not know the news)."""
    low = (reply or "").lower()
    doc = " ".join(h.get("text", "") for h in history if h.get("role") == "doctor").lower()
    return next((w for w in news_for(case).get("words", []) if w in low and w not in doc), "")


def news_for(case: dict) -> dict:
    """The case's scripted result, or one built from its hidden diagnosis (patient twins, teacher cases)."""
    if case.get("id") in RESULTS:
        return RESULTS[case["id"]]
    dx = re.sub(r"(?i)\.?\s*never state.*$", "", str(case.get("true_condition_hidden") or "")).strip(" .")
    if not dx:
        return DEFAULT
    words = [w for w in re.findall(r"[a-z]{5,}", dx.lower())
             if w not in {"chronic", "acute", "stage", "disease", "disorder", "worsening", "possible", "due", "with"}]
    return {"tests": "some blood tests and a scan last week",
            "result": f"the tests confirm {dx}, and it has got worse; that explains the symptoms",
            "plan": "a change of treatment, closer check-ups and a referral to a specialist",
            "life_hit": "your daily routine and independence", "fear": "that it is something serious",
            "words": words[:6]}


def result_for(case_id: str) -> dict:
    return RESULTS.get(case_id, DEFAULT)


def cast(case: dict, persona_id: str) -> dict:
    """The case for a results visit: same person, new opening line (they came for results)."""
    c = copy.deepcopy(case)
    c["opening_line"] = OPENING.get(persona_id, "Hello again. You've got my results?")
    return c


def block(case: dict, persona_id: str = "") -> str:
    """Prompt block that turns the visit into a results visit. Appended after the patient instructions."""
    r = news_for(case)
    return "\n".join([
        "", "", "TODAY IS A RESULTS VISIT (one week later, the same doctor).",
        f"Last week you had {r['tests']}. You do NOT know the result. You are here to hear it.",
        "Disclosure rule 1 (the opening line) is replaced by the opening line above.",
        f"The truth the doctor will tell you (never say it yourself first, never guess it correctly): {r['result']}. "
        f"Likely plan: {r['plan']}.",
        f"What it threatens: {r['life_hit']}. What you are secretly afraid of: {r['fear']}.",
        "How you react depends on HOW you are told (this is what the student is practising):",
        "- Before the news: small talk is fine; if the doctor first asks what you understand or expect, answer "
        "honestly in your style (\"I figured it's probably my blood pressure\").",
        "- A warning shot (\"I'm afraid the results are not what we hoped\") makes you go quiet and brace: "
        "one or two words only (\"...Right.\" / \"Go on, then.\"). Do NOT bring up your fear or family yet.",
        "- If the news comes bluntly, in jargon, or as a wall of facts: you understand little, go blank, ask "
        "\"So what does that mean?\" or fix on one word.",
        "- Right after the news: start with a silence (\"...\"), then ONE short line of shock or denial in your "
        "persona's way (\"...Narrowed. Right.\" / \"No. That can't be right, I feel fine.\"). Never calm "
        "acceptance like \"that makes sense\". Do not ask about treatment straight away.",
        f"- Then the life hit comes out (ask about it): {r['life_hit']}. Later, only if the doctor makes room "
        f"for feelings, the real fear: {r['fear']}.",
        "- If the doctor names or acknowledges your feeling, you soften and can take in the plan. If they rush "
        "to the plan, you nod but you are not really listening (\"Fine. Whatever you say.\").",
        "- False reassurance (\"it's nothing to worry about\") makes you suspicious.",
        "- If asked to repeat back what you understood, do it in lay words, imperfectly.",
        "- Never use the medical words yourself unless the doctor used them first; then you may echo them.",
        "- Even when it goes well, never turn tidy and grateful in one line: agree with a lingering worry in your "
        "own way (\"I'll try... it's a lot to take in.\"). Polite thanks only at the very end, if at all.",
    ])


SPIKES = [
    ("S", "Setting", "Privacy, sitting down, introduces purpose, no rushing; checks who should be present."),
    ("P", "Perception", "Asks what the patient already knows or expects before telling."),
    ("I", "Invitation", "Asks how much detail the patient wants / permission to share the results."),
    ("K", "Knowledge", "Warning shot first, then the news in plain words, small chunks, no jargon, checks understanding."),
    ("E", "Emotions", "Notices and names emotion, allows silence, empathic statements (NURSE), no false reassurance."),
    ("S2", "Strategy & summary", "Agrees a plan together, addresses the patient's concerns (job, fears), "
                                 "summarises, checks understanding, safety-nets and arranges follow-up."),
]

JUDGE = """You are a strict OSCE examiner grading a medical student breaking bad news, using SPIKES.
News to deliver: {result}. Plan: {plan}. Patient's life concern: {life_hit}. Hidden fear: {fear}.
Student turns are numbered T1, T2, ... First find news_turn: the first student turn that states the result.
Score each step 0 (not done), 1 (partly), 2 (done well), citing the ONE student turn that does THAT step and
quoting it exactly. Rules: Setting, Perception and Invitation only count if they happen BEFORE news_turn.
Perception = the student asked what the patient knows/expects; a warning shot is Knowledge, not Perception.
A step with no such turn scores 0 with turn 0. Jargon = real medical terms left unexplained (e.g. HFrEF,
ejection fraction, echo, stenosis, coronary artery disease), not plain words like "narrowed".
Strategy & summary scores 2 only with a plan AND a summary AND a safety-net or follow-up (when to come back
or call); one of them missing caps it at 1.
Knowledge scores 2 only with a warning shot AND plain words AND small chunks; unexplained jargon or the
whole result and plan in one block caps Knowledge at 1. Setting scores 2 only if the student also checks
privacy or who should be present.
Return JSON:
{{"news_turn": n, "steps": [{{"key": "S|P|I|K|E|S2", "score": 0-2, "turn": n, "evidence": "exact quote",
  "tip": "one concrete line to say next time"}}],
  "jargon": ["..."], "false_reassurance": ["quotes"], "patient_concern_addressed": true|false,
  "fear_surfaced": true|false, "headline": "one sentence verdict"}}
Transcript:
{transcript}"""


def _numbered(history: list[dict]) -> tuple[str, list[str]]:
    """Transcript with numbered student turns, plus the student lines (index = turn - 1)."""
    lines, student = [], []
    for h in history:
        t = (h.get("text") or "").strip()
        if not t or t == "(enters)":
            continue
        if h.get("role") == "doctor":
            student.append(t)
            lines.append(f"T{len(student)} Student: {t}")
        else:
            lines.append(f"Patient: {t}")
    return "\n".join(lines), student


def _norm(x: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", x.lower()).strip()


def verify(out: dict, student: list[str]) -> dict:
    """Do not trust the judge blindly: quotes must exist, and S/P/I must come before the news."""
    news = int(out.get("news_turn") or 0) or len(student) + 1
    for st in out.get("steps", []):
        turn = int(st.get("turn") or 0)
        ev = _norm(st.get("evidence", "")).removeprefix("student ")
        real = 1 <= turn <= len(student) and (not ev or ev[:40] in _norm(student[turn - 1]))
        if not real:
            hit = next((i + 1 for i, line in enumerate(student) if ev and ev[:40] in _norm(line)), 0)
            turn, real = hit, bool(hit)
            st["turn"] = turn
        if not real:
            st["score"], st["evidence"] = 0, ""
        elif st.get("key") in ("S", "P", "I") and turn >= news:
            st["score"] = 0
            st["tip"] = (st.get("tip") or "") + " (Do this before giving the news.)"
    # Deterministic caps: the step's cue words must be in what the student actually said.
    said = " ".join(student).lower()
    before = " ".join(student[:max(0, news - 1)]).lower()
    caps = {
        "S": bool(re.search(r"(sit|seat|private|quiet room|anyone (with you|here)|someone with you|bring someone)", before)),
        "P": bool(re.search(r"(what (do )?you (already )?(know|understand|think|expect|were told)|what have you been told|"
                            r"what('s| is) your understanding|how much do you know|"
                            r"what did you (think|expect)|why (we|you) (did|had) the)", before)),
        "S2": bool(re.search(r"(come back|call|follow[- ]?up|appointment|next week|see you|if (it|things|the pain) get|any questions)", said)),
    }
    for st in out.get("steps", []):
        if st.get("key") in caps and not caps[st["key"]] and int(st.get("score") or 0) > 1:
            st["score"] = 1
    out["jargon"] = [j for j in out.get("jargon", []) if len(str(j).split()) <= 3]
    out["news_turn"] = news
    return out


# Offline / fallback heuristics: cheap signals per step, so the debrief never shows nothing.
_CUES = {
    "S": r"\b(sit|private|take a seat|is it ok if|before we start|purpose|why we('re| are) here)\b",
    "P": r"\b(what do you (know|understand|think|expect)|what have you been told|what('s| is) your understanding)\b",
    "I": r"\b(how much (detail|do you want)|would you like (me to|to know)|is it ok if i (tell|go through)|shall i)\b",
    "K": r"\b(i'?m (afraid|sorry)|not (the|what we) (news|hoped)|unfortunately|the results show)\b",
    "E": r"\b(i can see|this must be|that'?s (a lot|hard|a shock)|how are you feeling|take your time|understandabl)\w*",
    "S2": r"\b(plan|next step|together|any questions|follow[- ]up|come back|what matters (most )?to you|summar)\w*",
}


def heuristic(history: list[dict]) -> dict:
    said = " ".join(h.get("text", "") for h in history if h.get("role") == "doctor").lower()
    steps = []
    for key, name, _ in SPIKES:
        hits = re.findall(_CUES[key], said)
        steps.append({"key": key, "name": name, "score": min(2, len(hits)), "evidence": "", "tip": ""})
    return {"steps": steps, "jargon": [], "false_reassurance": [], "headline": "Heuristic score (offline mode).",
            "source": "heuristic"}


async def score(case: dict, history: list[dict]) -> dict:
    r = news_for(case)
    names = {k: n for k, n, _ in SPIKES}
    if llm.text_fake() or not any(h.get("role") == "doctor" for h in history):
        out = heuristic(history)
    else:
        try:
            text, student = _numbered(history)
            out = await llm.chat_json(JUDGE.format(transcript=text, **r), [
                {"role": "user", "content": "Grade it."}], temperature=0.0, max_tokens=1000)
            out = verify(out, student)
            out["source"] = "llm"
        except Exception:  # noqa: BLE001 - never leave the debrief empty
            out = heuristic(history)
    steps = []
    for k, _, rubric in SPIKES:
        s = next((x for x in out.get("steps", []) if x.get("key") == k), {})
        steps.append({"key": k, "name": names[k], "rubric": rubric, "score": int(s.get("score") or 0), "turn": int(s.get("turn") or 0),
                      "evidence": s.get("evidence", ""), "tip": s.get("tip", "")})
    out["steps"] = steps
    out["total"] = sum(s["score"] for s in steps)
    out["max"] = 2 * len(steps)
    return out
