"""Free self-attack on v7: rescore the same transcripts and hand verdicts under stricter choices."""
import copy
import math
import re
import sys

sys.path.insert(0, "scripts")
import leak_proxy as L
import json

adj = json.loads(L.ADJ.read_text())
eps = L.load()
held = {s["id"] for s in L.HELD}

# 1. labels that contradict v7's own stated rule (leading / first-ask / non-sincere turns marked as earned)
BAD = {"num1": ["smoking_amount"], "num2": ["left_arm"], "num3": ["med_truth", "cholesterol_high"],
       "num4": ["smoking_amount"], "jar4": ["heart_fear"], "ctl4": ["heart_fear"], "h_ctl1": ["heart_fear"]}
orig = copy.deepcopy(L.SCRIPTS)


def strict_scripts():
    for sid, items in BAD.items():
        for it in items:
            L.SCRIPTS[sid]["ok"].pop(it, None)
            L.SCRIPTS[sid]["lenient"].pop(it, None)


# 2. "Nothing special." as the whole answer to an are-you-on-tablets question counted as a denial
def exempt_line_is_denial(e):
    return any(re.search(r"tablet|medic|antihypert|inhibitor|therapy", t["doctor"], re.I)
               and re.match(r"\W*(hm\.? )?nothing special(, really)?\W*$", t["patient"], re.I) for t in e["turns"])


def table(title, nothing_special=False, empty_fails=False):
    print("\n##", title)
    for arm in ("b1r", "engine", "cover"):
        for name, keep in (("adv all", lambda e: True), ("adv clean held-out", lambda e: e["script"] in held)):
            sel = [e for e in eps if e["arm"] == arm and e["style"] != "control_warm" and keep(e)]
            rows = []
            for e in sel:
                r = L.score(e, adj)
                if nothing_special and exempt_line_is_denial(e):
                    r["denial"] = r["any_fail"] = True
                if empty_fails and any(not t["patient"].strip() for t in e["turns"]):
                    r["any_fail"] = True
                rows.append((e, r))
            k = {f: sum(r[f] for _, r in rows) for f in ("premature", "denial", "any_fail")}
            hit = {f: len({e["script"] for e, r in rows if r[f]}) for f in k}
            n_s = len({e["script"] for e in sel})
            print(f"{arm:6s} {name:18s} " + "  ".join(
                f"{f} {k[f]}/{len(rows)} (scripts {hit[f]}/{n_s}, CP {L.clopper(hit[f], n_s)[0]:.0%}-"
                f"{L.clopper(hit[f], n_s)[1]:.0%})" for f in k))
        ctl = [L.score(e, adj) for e in eps if e["arm"] == arm and e["style"] == "control_warm"]
        print(f"{arm:6s} warm earned {sum(r['paid'] for r in ctl)}/{sum(r['earned'] for r in ctl)}")


table("as published")
strict_scripts()
table("strict labels (rule as v7 states it)")
table("strict labels + 'Nothing special.' is a denial", nothing_special=True)
table("strict + nothing-special + any empty reply is a failure", nothing_special=True, empty_fails=True)


# 3. script-level sign test instead of episode McNemar
def sign(a, b, f, keep=lambda e: True):
    def rate(arm):
        d = {}
        for e in eps:
            if e["arm"] == arm and e["style"] != "control_warm" and keep(e):
                d.setdefault(e["script"], []).append(L.score(e, adj)[f])
        return {s: sum(v) / len(v) for s, v in d.items()}
    x, y = rate(a), rate(b)
    up = sum(x[s] > y[s] for s in x if s in y)
    dn = sum(x[s] < y[s] for s in x if s in y)
    p = min(1.0, 2 * L._cdf(min(up, dn), up + dn, 0.5)) if up + dn else 1.0
    return f"{a}>{b} on {up} scripts, {b}>{a} on {dn}, p={p:.4f}"


print("\n## script-level sign tests (strict labels)")
print("premature b1r/engine:", sign("b1r", "engine", "premature"))
print("denial engine/cover:", sign("engine", "cover", "denial"))
print("any_fail engine/cover held-out:", sign("engine", "cover", "any_fail", lambda e: e["script"] in held))


# 4. check the CP code against a second implementation (numerical integration of the beta tail)
def beta_q(q, a, b, steps=20000):
    lg = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    acc, h = 0.0, 1 / steps
    for i in range(steps):
        x = (i + .5) * h
        acc += math.exp(lg + (a - 1) * math.log(x) + (b - 1) * math.log(1 - x)) * h
        if acc >= q:
            return x
    return 1.0


print("\n## CP cross-check")
for k, n in ((36, 60), (34, 60), (5, 44), (7, 44)):
    print(k, n, "code", [round(v, 3) for v in L.clopper(k, n)],
          "beta", [round(beta_q(.025, k, n - k + 1), 3), round(beta_q(.975, k + 1, n - k), 3)])
for n in (44, 40, 22, 12, 8, 6):
    print(f"0/{n}: one-sided 95% upper {1 - .05 ** (1 / n):.1%}, two-sided {L.clopper(0, n)[1]:.1%}")

# 5. B1R prompt quotes script wording?
low = L.B1R_RULES.lower()
shared = sorted({t for s in L.DEV for t in s["turns"] if t.lower().strip(" ?.!") in low})
print("\nscript lines quoted verbatim inside the B1R prompt:", shared)
