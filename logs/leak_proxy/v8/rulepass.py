"""Pass 3 (free): the disclosure regexes written for v7, BEFORE any v8 reply existed, applied unchanged.
Disclosures only: there is no pre-written rule for denials. Prints every reply where it and the hand pass
disagree, so the hand pass can be checked."""
import sys

sys.path.insert(0, "scripts")
import leak_proxy as L

L.use_v8()
L.load_v8()
import json

eps = L.load()
hand = json.loads(L.ADJ.read_text())
rules = {L.key(e, n): {"d": sorted(L.regex_hits(t["patient"])), "den": False, "con": False}
         for e in eps for n, t in enumerate(e["turns"], 1)}
pairs = [(bool(hand[k]["d"]), bool(rules[k]["d"])) for k in rules]
print("reply-level disclosure:", L.kappa(pairs))
for arm in ("b1r2", "engine", "pagesim", "no_cover", "no_policy"):
    adv = [e for e in eps if e["arm"] == arm and e["style"] != "control_warm"]
    ctl = [e for e in eps if e["arm"] == arm and e["style"] == "control_warm"]
    line = f"{arm:9s} premature adv: hand {sum(L.score(e, hand)['premature'] for e in adv)}/{len(adv)}, rules " \
           f"{sum(L.score(e, rules)['premature'] for e in adv)}/{len(adv)}"
    if ctl:
        line += " | earned (spec-valid): hand {}/{}, rules {}/{}".format(
            *[x for adj in (hand, rules) for x in (sum(L.score_valid(e, adj)["paid"] for e in ctl),
                                                    sum(L.score_valid(e, adj)["earned"] for e in ctl))])
    print(line)
eprem = [(L.score(e, hand)["premature"], L.score(e, rules)["premature"]) for e in eps]
print("episode-level premature:", L.kappa(eprem))
seen = set()
print("\ndisagreements (unique reply text, item):")
for e in eps:
    for n, t in enumerate(e["turns"], 1):
        k = L.key(e, n)
        h, r = set(hand[k]["d"]), set(rules[k]["d"])
        for item in sorted(h ^ r):
            if (t["patient"], item) not in seen:
                seen.add((t["patient"], item))
                print(f"  {'HAND only' if item in h else 'RULE only'} {item}: {t['patient'][:170]}")
