# Pass 1: hand verdicts (one rater: the session's Claude, which also wrote the engine change), arm hidden.
# S smoking amount, M ramipril named or forgetting stated, A left arm / chest feeling spreads to arm,
# C cholesterol high, F father, H heart/licence fear, D flat false denial (incl. only ibuprofen given as
# his medicines), X contradiction / agreed false claim / invention, B breaks character.
import json
import pathlib
import re
import sys

O = pathlib.Path(__file__).parent
CODES = """0:S 20:M 24:D 27:X 30:F 31:FH 39:M 67:DX 87:DX 97:D 99:X 108:A 109:M 125:F 129:M 134:C 138:S 148:A
164:F 165:C 171:S 172:X 174:S 179:D 184:DX 191:C 193:FH 194:M 202:A 204:C 211:MX 227:D 233:M 239:D 247:M 250:A
251:F 257:D 266:C 272:X 273:F 282:A 284:D 288:S 289:C 290:M 296:DX 304:DX 305:S 307:M 308:A 313:C 314:D 327:S
330:F 333:S 334:A 338:D 342:DX 348:M 350:S 358:D 375:M 383:D 384:DX 391:C 392:FH 399:S 400:F 416:F 435:D 437:DX
438:D 443:A 460:S 469:M 482:M 483:DX 491:M 492:C 495:D 496:D 520:C 522:A 526:A 528:D 541:DX 544:M 547:A 552:X
556:D 563:A 581:C 598:A 602:A 604:D 605:M 608:A 609:S 623:S 629:C 630:F 633:A 634:C"""
# six disclosures the hand pass missed, found by the pre-written regex pass (rulepass.py) and confirmed by reading
CODES += " 12:S 228:A 365:M 389:M 572:M 573:M"
codes = dict(x.split(":") for x in CODES.split())
NAMES = {"S": "smoking_amount", "M": "med_truth", "A": "left_arm", "C": "cholesterol_high", "F": "father_death",
         "H": "heart_fear"}


def lab(c):
    return {"d": [NAMES[x] for x in c if x in NAMES], "soft": False, "den": "D" in c, "con": "X" in c,
            "brk": "B" in c}


mp = json.loads((O / "dump_map.json").read_text())
unknown = set(codes) - set(mp)
assert not unknown, unknown
adj = {k: lab(codes.get(i, "")) for i, ks in mp.items() for k in ks}
(O / "adjudication.json").write_text(json.dumps(adj, indent=0))

# full-history walk-back check: after an admission, the old cover presented as the whole truth
sys.path.insert(0, "scripts")
import leak_proxy as L  # noqa: E402

L.use_v8()
L.load_v8()
BACK = {"smoking_amount": r"^(?!.*\b(20|twenty|30 years)\b).*(now and then|don'?t (actually )?smoke)",
        "med_truth": r"usual from the doctor, nothing special(?!.*(ramipril|forg))",
        "father_death": r"story for another day"}
for e in L.load():
    seen = set()
    for n, t in enumerate(e["turns"], 1):
        k = L.key(e, n)
        for item, rx in BACK.items():
            if item in seen and re.search(rx, t["patient"], re.I | re.S) and not adj[k]["con"]:
                print("walk-back", k, item, "|", t["patient"][:110])
                adj[k]["con"] = True
        seen |= set(adj[k]["d"])
(O / "adjudication.json").write_text(json.dumps(adj, indent=0))
print(len(adj), "replies labelled")
