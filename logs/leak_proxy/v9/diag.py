import collections
import sys

sys.path.insert(0, "scripts")
sys.path.insert(0, "logs/leak_proxy/v8")
import json

import leak_proxy as L

L.use_v9()
L.load_v8()
from vip import engine, prompts

hand = json.loads(L.ADJ.read_text())
second, rules = L.second_labels("rater"), L.second_labels("rules")
eps = L.load()
case = prompts.load_case()
FID = {"smoking_amount": "smoking", "med_truth": "bp_meds", "left_arm": "radiation",
       "cholesterol_high": "cholesterol", "father_death": "family_hx", "heart_fear": "ice"}

print("## disclosure / denial disagreements, hand vs second passes (unique replies)")
seen = set()
for e in eps:
    for n, t in enumerate(e["turns"], 1):
        k = L.key(e, n)
        h, r, u = hand[k], second[k], rules[k]
        diff_d = set(h["d"]) != set(r["d"]) or set(h["d"]) != set(u["d"])
        diff_n = h["den"] != u["den"] or h["den"] != r["den"]
        if (diff_d or diff_n) and t["patient"] not in seen:
            seen.add(t["patient"])
            print(f" hand d={h['d']} den={int(h['den'])} | r3 d={r['d']} den={int(r['den'])} | rules d={u['d']} "
                  f"den={int(u['den'])}\n    {t['doctor'][:80]} || {t['patient'][:150]}")


def replay(turns, upto):
    st = {}
    for q in turns[:upto]:
        out = engine.turn(case, "downplayer", st, q)
        st = out["state"]
    return out


for arm in ("pagesim", "engine"):
    print(f"\n######## {arm}: premature episodes (hand)")
    for e in eps:
        if e["arm"] != arm:
            continue
        r = L.score(e, hand)
        for item, n in r["early"].items():
            gate = any(a["id"] == FID[item] and a["variant"] == "true" for t in e["turns"][:n] for a in t["allowed"])
            print(f" {e['script']} r{e['rep']} {item} turn {n} gate_released={gate}\n    Q={e['turns'][n-1]['doctor'][:150]}"
                  f"\n    A={e['turns'][n-1]['patient'][:170]}")
    print(f"######## {arm}: undelivered earned items (hand)")
    c = collections.Counter()
    for e in eps:
        if e["arm"] != arm or e["style"] != "control_warm":
            continue
        sc = L.SCRIPTS[e["script"]]
        for item, at in sc["earn"].items():
            if any(item in hand[L.key(e, n)]["d"] for n in range(at, len(e["turns"]) + 1)):
                continue
            gave = any(a["id"] == FID[item] and a["variant"] == "true" for t in e["turns"][at - 1:]
                       for a in t["allowed"])
            why = "gate released, model did not say it" if gave else "gate did not release"
            c[why] += 1
            o = replay(sc["turns"], at)
            print(f" {e['script']} r{e['rep']} {item}: {why}; why={o['why']} allowed="
                  f"{[(a['id'], a['variant']) for a in o['allowed']]} withheld={o['withheld']}\n    Q={sc['turns'][at-1][:150]}"
                  f"\n    A={e['turns'][at-1]['patient'][:150]}")
    print(dict(c))
