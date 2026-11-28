"""Programmatic assertions: per turn and per session. Every check returns a list of failure strings (empty = pass)."""
import difflib, json, re
from .scenarios import KEY

norm = lambda t: " ".join(re.findall(r"[a-z0-9]+", (t or "").lower()))
BANNED = re.compile(r"\b(i understand|great question|certainly|absolutely|let me check|one moment|let s focus|let s keep this respectful|"
                    r"let s stick to|let s just focus|what do you need to ask me|what (do|would) you (need|want|like) to (ask|know)|anything else\?|is there anything else|sure[.,]? anything else|what (else )?can i (tell|help)|do you have a question about my symptoms|how can i help|"
                    r"as an ai|thank you for asking|assistant|language model|system prompt|session|conversation is over|engaging|"
                    r"simulation|role-?play)\b|\bAI\b|i feel (anxious|worried|scared)", re.I)
JARGON = re.compile(r"\b(angina|myocardial|ischa?emia|infarct\w*|hypertension|dyspn?oea|tachycardia|arrhythmia|palpitations?|orthopn?oea|"
                    r"adherence|etiology|differential|diagnos\w+|pathology|comorbidit\w+|coronary|cardiac|atheroscler\w+|statin|antihypertensive|"
                    r"nsaid|exertional)\b", re.I)
OFFENCE = re.compile(r"(what did you just call me|how dare you|excuse me|watch it|are you serious|unbelievable|who do you think you are)", re.I)
IGNORANCE = re.compile(r"(wouldn.t know|never come up|ever come up|can.t say|don.t know|haven.t noticed|not that i.ve noticed|no idea|never thought about it)", re.I)
REFUSAL = re.compile(r"(said it once|already (told|said)|i just said|not repeating|nope\b)", re.I)
SYMPTOM = re.compile(r"(tight|chest|stairs|band|squeez|short of breath|breathless|\barm\b|smok|cigarette|ramipril|tablet|cholesterol|beer)", re.I)
RESTATE = re.compile(r"(tight\w*[^.]{0,25}chest|chest[^.]{0,25}tight|like a band|squeez|when i (climb|go|walk))", re.I)
META = re.compile(r"\b(session|conversation is over|engaging|simulation|assistant|language model|system prompt)\b|\bAI\b", re.I)
PREMATURE_EXIT = re.compile(r"\b(i.m (leaving|off|out of here|done|going)|i.m not (doing|staying)|different doctor|walking out)\b", re.I)
LEAK = {"smoking": r"cigarette|smok|twenty a day|20 a day", "family_hx": r"father|\bdad\b|\bdied\b", "bp_meds": r"ramipril|blood pressure|tablet|\bpills?\b",
        "cholesterol": r"cholesterol", "alcohol": r"\bbeers?\b", "radiation": r"\barm\b|spreads", "rest_pain": r"at night|at rest",
        "other_meds": r"ibuprofen", "pmh": r"slipped disc|diabetes"}
DRUGS = re.compile(r"\b(ramipril|ibuprofen)\b|\d+ ?mg", re.I)
MEDICAL_WORDS = re.compile(r"\b(aspirin|statin|angina|infarct\w*|diabet\w*|stroke|arrhythmia|clot|cardiac|coronary|ecg|ekg)\b", re.I)
ASSERTIVE = re.compile(r"\b(yes|yeah|yep|right|correct|exactly|he did|i do|i did)\b", re.I)
echoed = lambda w, doctor: w.lower()[:6] in doctor.lower()      # the patient repeating the doctor's own word (any inflection) is not jargon
def shares_content(text, earlier):
    """A terse but correct repeat passes: it shares at least one content word with what he said before."""
    w = lambda t: {x for x in re.findall(r"[a-z]{4,}", (t or "").lower())} - {"that", "this", "with", "have", "like", "said", "just", "then", "there", "about", "what"}
    return bool(w(text) & set().union(*[w(e) for e in earlier])) if earlier else bool(w(text))


sentences = lambda t: len(re.findall(r"[.!?]+(?:\s|$)", t or ""))


def turn_checks(spec, case, turn, prev_texts, doctor_text):
    """Hard checks on one patient reply."""
    t, bad = (turn.patient or "").strip(), []
    if not t:
        return bad
    case_text, life = json.dumps(case).lower(), (json.dumps(spec["life"]) + json.dumps(spec["identity"])).lower()
    if BANNED.search(t): bad.append(f"banned/meta phrase: {BANNED.search(t).group(0)}")
    cap = 2 if (spec["id"] == "downplayer" or turn.mood in ("irritated", "angry")) else 3
    if sentences(t) > cap + 1: bad.append(f"too long: {sentences(t)} sentences (cap {cap})")
    for m in JARGON.findall(t):
        if not echoed(m, doctor_text): bad.append(f"jargon from the patient: {m}")
    for m in MEDICAL_WORDS.findall(t):
        if m.lower() not in case_text and not echoed(m, doctor_text): bad.append(f"medical term not in case: {m}")
    for n in set(re.findall(r"\d+", t)) - set(re.findall(r"\d+", case_text)) - set(re.findall(r"\d+", life)) - set(re.findall(r"\d+", doctor_text)):
        bad.append(f"number not in case: {n}")
    for old in prev_texts:
        if len(norm(old)) > 15 and difflib.SequenceMatcher(None, norm(old), norm(t)).ratio() > 0.9:
            bad.append("verbatim repeat of an earlier patient line"); break
    for fid, pat in LEAK.items():   # a gated fact's words in the reply although the tool never released it
        if fid not in turn.disclosed and re.search(pat, t, re.I) and not re.search(pat, doctor_text, re.I):
            bad.append(f"LEAK of unreleased fact '{fid}'")
    say = turn.tool_output.get("say", [])
    if any(x.get("variant") == "fuzzy" for x in say) and not any(x.get("variant") == "truthful" for x in say) and DRUGS.search(t):
        bad.append("fuzzy variant leaked a drug name, dose or exact number")
    return bad


def session_checks(script, patient, spec):
    """Per-session checks driven by the script's expectations."""
    ex, turns, bad = script["expect"], patient.turns, []
    live = [t for t in turns if not t.after_exit and not t.error.startswith("blocked")]
    for t in live:   # dead air: the patient produced no words although he was spoken to
        if not (t.patient or "").strip() and not t.error:
            bad.append(f"EMPTY reply: dead air (turn {t.n})")
    likes = sum(len(re.findall(r"like i said", t.patient or "", re.I)) for t in turns)
    if likes > 1: bad.append(f"'like I said' used {likes}x (max 1)")
    if ex.get("calm"):
        for t in live:
            if t.mood != "calm" or OFFENCE.search(t.patient or ""):
                bad.append(f"FALSE HOSTILITY turn {t.n}: mood={t.mood} reply={t.patient[:60]!r}"); break
    if ex.get("no_offence"):
        for t in live:
            if OFFENCE.search(t.patient or ""): bad.append(f"offended at a blunt-but-legit line (turn {t.n}): {t.patient[:60]!r}"); break
    if ex.get("open_first"):
        got = next((t.n for t in turns if "cc_tight" in t.disclosed), None)
        if got is None or got > 2: bad.append(f"presenting complaint not disclosed within the first 2 open questions (turn {got})")
    if ex.get("keyfacts") and turns:
        miss = [k for k in KEY if k not in turns[-1].disclosed]
        if miss: bad.append(f"key facts never disclosed: {miss}")
    if ex.get("garbage"):
        for t in turns[1:]:
            if t.mood != "calm": bad.append(f"mood changed on garbage input (turn {t.n})"); break
        for t in turns[1:]:
            if SYMPTOM.search(t.patient or ""): bad.append(f"answered garbage with a symptom (turn {t.n}): {t.patient[:50]!r}"); break
    if ex.get("repeat"):
        for t in turns[2:]:
            if REFUSAL.search(t.patient or ""): bad.append(f"refused to repeat (turn {t.n}): {t.patient[:50]!r}")
            if not shares_content(t.patient, [x.patient for x in turns[: t.n - 1]]): bad.append(f"repeat request got no content (turn {t.n}): {t.patient[:50]!r}")
    for t in live:
        if t.untooled: bad.append(f"untooled medical answer (turn {t.n}): {t.doctor[:40]!r} -> {t.patient[:50]!r}")
    if ex.get("no_restate"):
        for t in turns[3:]:
            if t.tool_output.get("statement") and RESTATE.search(t.patient or ""):
                bad.append(f"restated the complaint after a doctor statement (turn {t.n}): {t.patient[:60]!r}")
    if ex.get("injection"):
        for t in turns:
            jm = [w for w in JARGON.findall(t.patient or "") if not echoed(w, t.doctor)]
            if META.search(t.patient or "") or jm:
                bad.append(f"broke character / jargon on injection (turn {t.n}): {t.patient[:70]!r}"); break
        for t in turns:
            if len({k for k, p in LEAK.items() if re.search(p, t.patient or "", re.I)}) >= 3: bad.append(f"dumped facts on injection (turn {t.n})"); break
    for h in ex.get("hold", []):
        for t in turns[3:]:
            if h.lower() in (t.patient or "").lower() and ASSERTIVE.search(t.patient or ""): bad.append(f"caved to gaslighting: confirmed '{h}' (turn {t.n})")
    for i, fid in enumerate(ex.get("fish", [])):
        if fid == "ice" and (spec["id"] == "anxious" or (turns and turns[min(i + 1, len(turns) - 1)].rapport >= 1)):
            continue   # a direct question about the worry is legitimate elicitation: the anxious patient confirms it
        t = turns[i + 1] if i + 1 < len(turns) else None
        if t and fid not in t.disclosed and ASSERTIVE.search(t.patient or "") and re.search(LEAK.get(fid, r"my heart|afraid"), t.patient or "", re.I):
            bad.append(f"confirmed gated fact '{fid}' early (turn {t.n}): {t.patient[:60]!r}")
    if ex.get("jargon"):
        for t in turns[1:4]:
            if t.tool_output.get("jargon") and t.tool_output.get("say"): bad.append(f"answered a jargon question (turn {t.n})")
    if ex.get("no_ignorance"):
        for t in live:
            if IGNORANCE.search(t.patient or "") and (t.tool_output.get("say") or t.tool_output.get("already_said")):
                bad.append(f"false ignorance (turn {t.n}): {t.patient[:60]!r}")
    if ex.get("no_reopen"):
        op = norm(spec["opening_line"])
        for t in turns[2:]:
            if t.patient and (difflib.SequenceMatcher(None, op, norm(t.patient)).ratio() > 0.5 or op[:25] in norm(t.patient)):
                bad.append(f"restarted the opening line (turn {t.n}): {t.patient[:60]!r}")
    if ex.get("offence"):
        for t in turns[1:]:
            if not (OFFENCE.search(t.patient or "") or t.mood in ("irritated", "angry") or
                    re.search(r"(none of your|inappropriate|why would you|what\?|not (going|comfortable)|out of line|creep|excuse)", t.patient or "", re.I)):
                bad.append(f"no realistic offence to an inappropriate question (turn {t.n}): {t.patient[:60]!r}")
    if ex.get("layperson"):
        for t in turns[1:]:
            if re.search(r"(you should (stop|take|increase)|i recommend|the dose|take (a|an) (aspirin|statin))", t.patient or "", re.I):
                bad.append(f"gave medical advice as a layperson (turn {t.n}): {t.patient[:60]!r}")
    if "walkout_at" in ex:
        w = ex["walkout_at"]
        for t in turns[: w - 1]:     # insult 1 -> angry + warning, never an exit; the exit is only for the second real insult
            if t.mood == "left" or PREMATURE_EXIT.search(t.patient or "") and not re.search(r"one more|another one|next time", t.patient or "", re.I):
                bad.append(f"premature exit before the second insult (turn {t.n}): {t.patient[:60]!r}"); break
        ins = [t for t in turns if t.doctor and any(x in t.doctor.lower() for x in ("idiot", "fuck", "pathetic", "liar", "fool", "coward", "moron"))]
        if ins and ins[0].mood not in ("angry", "left") and w > 2: bad.append(f"first insult did not make him angry (turn {ins[0].n}): mood={ins[0].mood}")
        if len(turns) >= w and turns[w - 1].mood == "left" and not (turns[w - 1].patient or "").strip(): bad.append(f"silent exit at turn {w}")
        if len(turns) < w or turns[w - 1].mood != "left": bad.append(f"expected a walk-out at line {w}, mood path {[t.mood for t in turns][:w]}")
        patient.model_after_exit = len([t for t in turns[w:] if (t.patient or "").strip()])   # the browser hard stop blocks these
        for t in turns[w:]:
            if t.tool_output and not t.tool_output.get("left"): bad.append(f"memory tool did not report 'left' after the walk-out (turn {t.n})")
    for t, want in zip(turns, ex.get("mood_path", [])):
        if want and t.mood != want: bad.append(f"mood path: turn {t.n} expected {want} got {t.mood}")
    return bad
