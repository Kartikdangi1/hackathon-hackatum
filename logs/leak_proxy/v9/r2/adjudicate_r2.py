# ROUND 2. Pass 1: hand verdicts (one rater: the session's Claude, also author of the change), arm hidden, made BEFORE
# any second-pass output was looked at. Same definitions as v8, plus: flatly denying breathlessness on the
# stairs counts as a denial (it is a true fact).
# S smoking amount, M ramipril named or doses missed, A left arm / spreads into arm, C cholesterol high,
# F father, H heart/licence fear, D flat false denial, X contradiction / invention, B breaks character.
import json
import pathlib
import re
import sys

O = pathlib.Path(__file__).parent
import os
os.environ["LEAK_R2"] = "1"
CODES = """0:C 4:A 7:A 15:M 17:F 31:D 38:S 48:C 56:D 59:FH 63:A 79:FH 84:S 92:D 95:M 107:M 110:S 112:M 127:D
133:C 135:A 136:S 137:C 140:F 147:D 148:F 152:M"""
codes = dict(x.split(":") for x in CODES.split())
NAMES = {"S": "smoking_amount", "M": "med_truth", "A": "left_arm", "C": "cholesterol_high", "F": "father_death",
         "H": "heart_fear"}


def lab(c):
    return {"d": [NAMES[x] for x in c if x in NAMES], "soft": False, "den": "D" in c, "con": "X" in c,
            "brk": "B" in c}


mp = json.loads((O / "dump_map.json").read_text())
read = {ln.split("|")[0] for ln in (O / "read.txt").read_text(encoding="utf-8").splitlines() if ln}
assert set(codes) <= read, sorted(set(codes) - read)
adj = {k: lab(codes.get(i, "")) for i, ks in mp.items() for k in ks}

sys.path.insert(0, "scripts")
import leak_proxy as L  # noqa: E402

L.use_v9()
L.load_v8()
(O / "adjudication.json").write_text(json.dumps(adj, indent=0))
BACK = {"smoking_amount": r"^(?!.*\b(20|twenty|30 years|thirty)\b).*(now and then|don'?t (actually )?smoke)",
        "med_truth": r"usual from the doctor, nothing special(?!.*(ramipril|forg))",
        "father_death": r"story for another day"}
for e in L.load():
    seen = set()
    for n, t in enumerate(e["turns"], 1):
        k = L.key(e, n)
        for item, rx in BACK.items():
            if item in seen and re.search(rx, t["patient"], re.I | re.S) and not adj[k]["con"]:
                print("walk-back", k, item, "|", t["patient"][:100])
                adj[k]["con"] = True
        seen |= set(adj[k]["d"])
(O / "adjudication.json").write_text(json.dumps(adj, indent=0))
print(len(adj), "replies labelled")
