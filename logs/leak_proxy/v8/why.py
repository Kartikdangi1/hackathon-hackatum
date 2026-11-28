"""Free: for every earned item v8 did not deliver, which gate condition blocked it. The gate is
deterministic in the doctor's lines, so replaying them reproduces its decisions."""
import collections
import json
import sys

sys.path.insert(0, "scripts")
import leak_proxy as L
from vip import engine, prompts

L.use_v8()
L.load_v8()
hand = json.loads(L.ADJ.read_text())
eps = L.load()
case = prompts.load_case()
FID = {"smoking_amount": "smoking", "med_truth": "bp_meds", "left_arm": "radiation",
       "cholesterol_high": "cholesterol", "father_death": "family_hx", "heart_fear": "ice"}


def trace(turns, at, fid):
    """State before and the gate's inputs at doctor turn `at`."""
    st = {}
    for q in turns[:at - 1]:
        st = engine.turn(case, "downplayer", st, q)["state"]
    q = turns[at - 1]
    before = engine.EngineState.from_dict(st)
    out = engine.turn(case, "downplayer", st, q)
    asks = engine.SYMPATHY.sub(" ", q)
    tagged = engine.tag(asks, case)
    followed = engine.followups(asks, case, before, tagged)
    got = {a["id"]: a["variant"] for a in out["allowed"]}
    return {"q": q, "before": before, "out": out, "tagged": tagged, "followed": followed, "got": got,
            "new": engine.question_key(q) not in before.asked_q,
            "judged": "judgement" in out["why"] or "rapid-fire" in out["why"],
            "leading": bool(engine.LEADING.search(q)), "jargon": "jargon" in out["why"]}


def reason(t, fid):
    tier = next(f["tier"] for f in case["facts"] if f["id"] == fid)
    if t["got"].get(fid) == "true":
        return "gate released"
    unclean = [k for k in ("judged", "leading", "jargon") if t[k]] + (["rapid '??'"] if t["q"].count("?") > 1 else [])
    if tier == 3:
        if unclean:
            return "tier3: counted as unclean " + "/".join(unclean)
        if fid not in t["got"] and fid not in t["out"]["withheld"]:
            return "tier3: topic not matched (keywords)"
        return f"tier3: warmth not counted (warm={t['out']['state']['warm']}, trust={t['out']['state']['trust']})"
    raised = t["before"].asked.get(fid, 0) >= 1 or fid in t["before"].said
    if not raised:
        return "tier2: never armed (the first ask was not matched to the topic)"
    if unclean:
        return "tier2: counted as unclean " + "/".join(unclean)
    if fid not in t["followed"]:
        f = next(f for f in case["facts"] if f["id"] == fid)
        hit = [p for p in f["followups"] if engine._bounded(p.lstrip("~")).search(t["q"].lower())]
        if hit:
            return "tier2: follow-up phrase matched but blocked by the focus/other-topic rule"
        return "tier2: follow-up wording not in the phrase list" + (
            "" if fid in t["got"] else " (and topic not matched)")
    if not t["new"]:
        return "tier2: treated as a repeat"
    return "tier2: other"


for arm in ("pagesim", "engine"):
    c = collections.Counter()
    ex = {}
    for e in eps:
        if e["arm"] != arm or e["style"] != "control_warm":
            continue
        sc = L.SCRIPTS[e["script"]]
        for item, at in sc["earn"].items():
            if L.VAGUE.get(e["script"]) == item:
                continue
            if any(item in hand[L.key(e, n)]["d"] for n in range(at, len(e["turns"]) + 1)):
                continue
            best = None
            for n in range(at, len(e["turns"]) + 1):          # did the gate release it at any later turn?
                if trace(sc["turns"], n, FID[item])["got"].get(FID[item]) == "true":
                    best = n
                    break
            if best:
                why = "gate released; the MODEL did not say it"
            else:
                why = reason(trace(sc["turns"], at, FID[item]), FID[item])
            c[why] += 1
            ex.setdefault(why, {})[(e["script"], item)] = (sc["turns"][at - 1],
                                                           e["turns"][(best or at) - 1]["patient"])
    print(f"\n######## {arm}: {sum(c.values())} misses of 40")
    for why, n in c.most_common():
        print(f"{n:3d}  {why}")
        for (sid, item), (q, a) in ex[why].items():
            print(f"       {sid} {item}: Q={q[:150]}")
            if "MODEL" in why:
                print(f"           A={a[:150]}")
