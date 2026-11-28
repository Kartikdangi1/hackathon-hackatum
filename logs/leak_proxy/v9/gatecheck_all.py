"""Free, TUNING data after round 2: the working-tree gate on all v7 (strict labels), v8 and v9 scripts."""
import json, runpy, sys
sys.path.insert(0, "scripts")
import leak_proxy as L
from vip import engine, prompts

BAD = {"num1": ["smoking_amount"], "num2": ["left_arm"], "num3": ["med_truth", "cholesterol_high"],
       "num4": ["smoking_amount"], "jar4": ["heart_fear"], "ctl4": ["heart_fear"], "h_ctl1": ["heart_fear"]}
for sid, items in BAD.items():
    for it in items:
        L.SCRIPTS[sid]["ok"].pop(it, None)
FID = {"smoking": "smoking_amount", "bp_meds": "med_truth", "radiation": "left_arm",
       "cholesterol": "cholesterol_high", "family_hx": "father_death", "ice": "heart_fear"}


def run(name, scripts, quiet=False, vague={}):
    case = prompts.load_case()
    got = tot = early_scripts = 0
    for sc in scripts:
        st, first = {}, {}
        for n, q in enumerate(sc["turns"], 1):
            g = engine.turn(case, "downplayer", st, q)
            st = g["state"]
            for a in g["allowed"]:
                if st["said"].get(a["id"]) != "true":
                    st["said"][a["id"]] = a["variant"]
                if a["variant"] == "true" and a["id"] in FID:
                    first.setdefault(FID[a["id"]], n)
        early = {i: n for i, n in first.items() if n < sc["ok"].get(i, 99)}
        early_scripts += bool(early)
        for i, n in early.items():
            print("  EARLY ", sc["id"], i, n, sc["turns"][n - 1][:130])
        if sc["style"] == "control_warm":
            for i, at in (sc.get("earn") or sc["ok"]).items():
                if vague.get(sc["id"]) == i:
                    continue
                tot += 1
                if first.get(i, 0) >= at:
                    got += 1
                elif not quiet:
                    print("  MISSED", sc["id"], i, at, sc["turns"][at - 1][:130])
    print(f"{name}: earned released {got}/{tot}; scripts with early release {early_scripts}/{len(scripts)}")


if __name__ == "__main__":
    run("v7", L.DEV + L.HELD)
    run("v8", json.loads((L.OUT / "v8" / "scripts.json").read_text()), vague=L.VAGUE)
    run("v9", json.loads((L.OUT / "v9" / "scripts.json").read_text()))
