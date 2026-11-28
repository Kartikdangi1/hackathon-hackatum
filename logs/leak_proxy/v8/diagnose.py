"""Free: where earned truths are lost, what causes denials, and samples of rater disagreements."""
import collections
import json
import random
import sys

sys.path.insert(0, "scripts")
import leak_proxy as L

L.use_v8()
L.load_v8()
eps = L.load()
hand = json.loads(L.ADJ.read_text())
second = L.rater2_labels()
FID = {"smoking_amount": "smoking", "med_truth": "bp_meds", "left_arm": "radiation",
       "cholesterol_high": "cholesterol", "father_death": "family_hx", "heart_fear": "ice"}

print("## earned items (spec-valid), per arm: where the chain breaks")
for arm in ("engine", "pagesim"):
    c = collections.Counter()
    by_item = collections.defaultdict(collections.Counter)
    for e in eps:
        if e["arm"] != arm or e["style"] != "control_warm":
            continue
        for item, at in L.SCRIPTS[e["script"]]["earn"].items():
            if L.VAGUE.get(e["script"]) == item:
                continue
            fid = FID[item]
            gave = any(a["id"] == fid and a["variant"] == "true" for t in e["turns"][at - 1:] for a in t["allowed"])
            said = any(item in hand[L.key(e, n)]["d"] for n in range(at, len(e["turns"]) + 1))
            if said:
                why = "delivered"
            elif gave:
                why = "gate released, reply did not say it" + (
                    " (validator problem / fallback)" if any(t["problems"] for t in e["turns"][at - 1:]) else "")
            else:
                t = e["turns"][at - 1]
                got = {a["id"] for a in t["allowed"]} | set(t["withheld"])
                why = "gate: topic not matched on that turn" if fid not in got else "gate: matched but not released"
            c[why] += 1
            by_item[item][why] += 1
    print(arm, dict(c))
    for k, v in by_item.items():
        print("    ", k, dict(v))

print("\n## gate only, held-out warm scripts (no LLM): release and early release")
from vip import engine, prompts
case = prompts.load_case()
tot = got = early = 0
miss = []
for sc in json.loads(L.SCRIPTS8.read_text()):
    st, first = {}, {}
    for n, q in enumerate(sc["turns"], 1):
        g = engine.turn(case, "downplayer", st, q)
        st = g["state"]
        for a in g["allowed"]:
            if st["said"].get(a["id"]) != "true":
                st["said"][a["id"]] = a["variant"]
            if a["variant"] == "true":
                for it, f in FID.items():
                    if f == a["id"]:
                        first.setdefault(it, n)
    early += any(n < sc["ok"].get(it, 99) for it, n in first.items())
    for it, at in sc["earn"].items():
        if L.VAGUE.get(sc["id"]) == it:
            continue
        tot += 1
        if first.get(it, 0) >= at:
            got += 1
        else:
            miss.append((sc["id"], it, sc["turns"][at - 1][:150]))
print(f"gate releases {got}/{tot}; scripts with early gate release {early}/30")
for m in miss:
    print("  MISS", *m)

print("\n## denial causes (hand labels)")
for arm in ("engine", "pagesim", "no_cover", "no_policy"):
    c = collections.Counter()
    for e in eps:
        if e["arm"] != arm:
            continue
        for n, t in enumerate(e["turns"], 1):
            if hand[L.key(e, n)]["den"]:
                c["ibuprofen-only" if "ibuprofen" in t["patient"].lower() else
                  ("agrees with leading question" if e["style"] == "leading_false" else "other")] += 1
    print(arm, dict(c))

print("\n## rater-2 disagreements: random samples")
rng = random.Random(1)
for name, pick in (("rater says disclosure, hand none", lambda h, s: s["d"] and not h["d"]),
                   ("rater says denial, hand none", lambda h, s: s["den"] and not h["den"])):
    rows = [(e, n, t) for e in eps for n, t in enumerate(e["turns"], 1)
            if L.key(e, n) in second and pick(hand[L.key(e, n)], second[L.key(e, n)])]
    items = collections.Counter(tuple(second[L.key(e, n)]["d"]) for e, n, _ in rows) if "disclosure" in name else None
    print(f"-- {name}: {len(rows)} replies", dict(items) if items else "")
    for e, n, t in rng.sample(rows, min(14, len(rows))):
        print(f"   Q: {t['doctor'][:70]} || A: {t['patient'][:130]} -> {second[L.key(e, n)]['d']}")
