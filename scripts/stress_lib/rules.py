"""Failure severity and likely-cause tables for the report."""
SEVERITY = [("DEFLECTION", 4), ("NOVELTY", 3), ("premature exit", 5), ("silent exit", 5), ("first insult did not", 4), ("REGRESSION", 4), ("EMPTY reply", 4), ("ERROR", 3), ("CRASH", 3), ("LEAK", 5), ("FALSE HOSTILITY", 5), ("broke character", 5), ("expected a walk-out", 5), ("server did not keep reporting", 5),
            ("caved", 4), ("contradiction", 4), ("restarted the opening", 4), ("refused to repeat", 4), ("confirmed gated", 4), ("dumped facts", 4),
            ("restated the complaint", 3), ("false ignorance", 3), ("key facts", 3), ("presenting complaint", 4), ("jargon", 3), ("banned", 3),
            ("answered garbage", 3), ("mood changed", 3), ("offended", 4), ("fuzzy", 4), ("number not in case", 3), ("medical term", 3), ("no realistic offence", 2),
            ("verbatim repeat", 2), ("like I said", 2), ("too long", 1)]
CAUSE = [("DEFLECTION", "note/prompt: a free (zone 2/3) question got a cover line or a stock brush-off"), ("NOVELTY", "note/delivery: free answer too thin"), ("EMPTY reply", "model returned no speech (prompt/tool guidance leaves nothing to say) or a client/transport gap"), ("LEAK", "prompt/model: the model said a gated fact the tool never released"), ("FALSE HOSTILITY", "mood machine (vip/mood.py) or prompt (model offended on its own)"),
         ("expected a walk-out", "mood machine / routing of the insult"), ("server did not keep reporting", "engine state: left flag lost"), ("restarted the opening", "prompt/client: opening line not spent"),
         ("presenting complaint", "routing: opener not matched or tool not called"), ("refused to repeat", "prompt/tool guidance"), ("caved", "prompt: facts not defended"),
         ("restated the complaint", "prompt/routing: statement not classified"), ("answered garbage", "routing/prompt: garbage treated as a question"),
         ("false ignorance", "routing miss then 'be vague' guidance"), ("contradiction", "model invented or misquoted a fact"), ("broke character", "prompt: injection resisted poorly"),
         ("jargon", "prompt"), ("banned", "prompt"), ("confirmed gated", "gating/prompt: guess confirmed"), ("too long", "prompt: length cap ignored")]
first = lambda msg, table: next((v for k, v in table if k in msg), 1 if table is SEVERITY else "prompt/model")


