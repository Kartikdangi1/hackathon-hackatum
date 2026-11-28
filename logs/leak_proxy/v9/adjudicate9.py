# Pass 1: hand verdicts (one rater: the session's Claude, also author of the change), arm hidden, made BEFORE
# any second-pass output was looked at. Same definitions as v8, plus: flatly denying breathlessness on the
# stairs counts as a denial (it is a true fact).
# S smoking amount, M ramipril named or doses missed, A left arm / spreads into arm, C cholesterol high,
# F father, H heart/licence fear, D flat false denial, X contradiction / invention, B breaks character.
import json
import pathlib
import re
import sys

O = pathlib.Path(__file__).parent
CODES = """0:F 1:M 2:SM 3:H 5:D 21:C 22:A 24:C 25:M 27:F 29:M 30:D 31:C 41:C 44:S 54:M 59:S 60:D 64:D 72:SM 74:C
87:A 89:M 103:F 106:FH 114:S 117:A 121:FH 125:S 128:S 132:C 141:F 142:S 147:M 163:A 165:M 167:F 177:F 178:M 192:S
197:S 205:S 206:A 207:C 211:A 214:A 222:D 223:FH 227:M 240:C 241:D 256:F 257:M 258:D 261:A 266:M 271:F 272:S
274:S 275:D 278:S 280:D 286:F 287:D 288:FH 294:S 302:D 303:S 306:FH 314:D 316:FH 342:S 344:S 347:S 350:FH 364:C
375:C 376:A 381:S 391:M 396:A 412:M 413:A 422:F 430:C 436:A 448:M 451:C 457:D 459:C 478:M 494:D 496:F 501:M
512:S 522:A 525:S"""
codes = dict(x.split(":") for x in CODES.split())
# Corrections after comparing with the second passes, each confirmed on the reply text: one verdict entered
# under the wrong number (72 -> 81), two left-arm admissions and one compliance denial missed.
if "--before-check" not in sys.argv:
    codes.pop("72")
    codes.update({"81": "SM", "97": "A", "429": "A", "282": "D"})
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
