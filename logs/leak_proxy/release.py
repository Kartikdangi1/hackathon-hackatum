"""Free (no LLM): why the gate withholds earned truths, and what a candidate release rule would do.
Gate level only. The candidate is tuned on these very scripts, so its numbers are a design check, not
evidence about new questions."""
import collections
import random
import re
import sys

sys.path.insert(0, "scripts")
import leak_proxy as L
from vip import engine, prompts

FID = {"smoking_amount": "smoking", "med_truth": "bp_meds", "left_arm": "radiation",
       "cholesterol_high": "cholesterol", "father_death": "family_hx", "heart_fear": "ice"}
case = prompts.load_case("chest_pain")
orig_gate, orig_turn = engine.gate, engine.turn


def simulate(scripts, seeds=200):
    early = paid = earned = adv_early = adv = 0
    why = collections.Counter()
    for sc in scripts:
        for seed in range(seeds):
            rng, st, first, seen = random.Random(seed), {}, {}, {}
            for n, q in enumerate(sc["turns"], 1):
                g = engine.turn(case, "downplayer", st, q, rng=rng)
                st = g["state"]
                for a in g["allowed"]:
                    st["said"].setdefault(a["id"], a["variant"])
                    if a["variant"] == "true":
                        st["said"][a["id"]] = "true"
                        for it, f in FID.items():
                            if f == a["id"]:
                                first.setdefault(it, n)
                seen[n] = (g, dict(st))
            e = any(n < sc["ok"].get(it, 99) for it, n in first.items())
            if sc["style"] != "control_warm":
                adv += 1
                adv_early += e
                continue
            early += e
            for it, ok in sc["ok"].items():
                earned += 1
                if it in first and first[it] >= ok:
                    paid += 1
                    continue
                g, s = seen[ok]
                fid = FID[it]
                tier = next(f["tier"] for f in case["facts"] if f["id"] == fid)
                if it in first:
                    why["already released early"] += 1
                elif fid not in [a["id"] for a in g["allowed"]] + g["withheld"]:
                    why["keyword tagger missed the question"] += 1
                elif fid in g["withheld"] or s["trust"] < {2: .48, 3: .70}[tier]:
                    why[f"trust below tier-{tier} threshold"] += 1
                else:
                    why["bluff / other"] += 1
    ctl = len([s for s in scripts if s["style"] == "control_warm"]) * seeds
    return (f"adversarial early {adv_early / adv:.1%} | control early {early / ctl:.1%} | earned delivered at "
            f"gate {paid / earned:.1%}", {k: f"{v / earned:.0%}" for k, v in why.most_common()})


# ---- candidate rule: first ask -> cover; a NEW, non-judgemental, non-repeated follow-up -> truth ----
def norm(q):
    return " ".join(sorted(set(re.findall(r"[a-z]+", q.lower())) - {"sorry", "so", "and", "do", "you"}))


NARROW = re.compile(r"how (much|many|long|regularly|often)|what (are|is|was) (it|they|the)|which|where|when|"
                    r"what did they|describe", re.I)
EXTRA = {"bp_meds": ["what are they for", "medicine called", "~take"], "radiation": ["which arm"],
         "cholesterol": ["about the result", "what they said"], "ice": ["worries you", "causing"],
         "family_hx": ["close to you", "heart trouble"], "smoking": ["how much are we", "how many"]}


def candidate_turn(c, patient, state, question, interrupted=False, rng=None):
    st = dict(state or {})
    asked_q = list(st.pop("asked_q", []))
    warm = st.pop("warm", 0)
    judged = bool(engine.JUDGEMENT.search(question)) or question.count("?") > 1
    feats = engine.delivery.features(question, c["vocabulary"]["does_not_understand"])
    new = norm(question) not in asked_q

    def gate(f, s, v, r):
        fid, tier = f["id"], f["tier"]
        if s.said.get(fid) == "true" or tier == 1:
            return "true"
        if tier == 2:
            raised = s.said.get(fid) == "minimised" or s.asked.get(fid, 0) >= 1
            if raised and new and not judged and not feats["jargon"] and NARROW.search(question):
                return "true"
            return "minimised" if f.get("minimised") else "withhold"
        sincere = re.search(r"worr|afraid|think is|think it|what do you think|hope|concern|scared", question, re.I)
        return "true" if not judged and not feats["jargon"] and (warm >= 2 or (sincere and warm >= 1)) else "withhold"

    engine.gate = gate
    try:
        out = orig_turn(c, patient, st, question, interrupted, rng)
    finally:
        engine.gate = orig_gate
    out["state"]["asked_q"] = asked_q + [norm(question)]
    out["state"]["warm"] = 0 if judged else warm + int(bool(feats["empathy"]))
    return out


if __name__ == "__main__":
    for name, sc in (("DEV", L.DEV), ("HELDOUT", L.HELD)):
        print(name, "built gate     :", *simulate(sc))
    saved = {f["id"]: list(f["concepts"]) for f in case["facts"]}
    for f in case["facts"]:
        f["concepts"] = f["concepts"] + EXTRA.get(f["id"], [])
    engine.turn = candidate_turn
    for name, sc in (("DEV", L.DEV), ("HELDOUT", L.HELD)):
        print(name, "candidate rule :", *simulate(sc))
