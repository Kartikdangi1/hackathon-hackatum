"""Free, after the run: gate-only view of the round-2 scripts and every miss/disagreement."""
import json, os, sys
os.environ["LEAK_R2"] = "1"
sys.path[:0] = ["scripts", "logs/leak_proxy/v9"]
import leak_proxy as L
L.use_v9(); L.load_v8()
import gatecheck_all as G
G.run("round-2 gate only", json.loads(L.SCRIPTS8.read_text()))
hand = json.loads(L.ADJ.read_text()); rules = L.second_labels("rules"); r3 = L.second_labels("rater")
eps = L.load(); seen = set()
print("--- disagreements")
for e in eps:
    for n, t in enumerate(e["turns"], 1):
        k = L.key(e, n); h, u, r = hand[k], rules[k], r3[k]
        if (set(h["d"]) != set(u["d"]) or set(h["d"]) != set(r["d"]) or h["den"] != u["den"]) and t["patient"] not in seen:
            seen.add(t["patient"]); print(f" hand {h['d']} {int(h['den'])} | r3 {r['d']} {int(r['den'])} | rules {u['d']} {int(u['den'])} :: {t['doctor'][:60]} || {t['patient'][:140]}")
print("--- hand undelivered")
for e in eps:
    if e["style"] != "control_warm": continue
    sc = L.SCRIPTS[e["script"]]
    for item, at in sc["earn"].items():
        if not any(item in hand[L.key(e, n)]["d"] for n in range(at, len(e["turns"]) + 1)):
            t = e["turns"][at - 1]
            print(f" {e['script']} {item}: allowed={[(a['id'], a['variant']) for a in t['allowed']]} withheld={t['withheld']}\n    Q={t['doctor'][:140]}\n    A={t['patient'][:140]}")
