"""Free tuning-set check of the REAL gate (no LLM): v7 scripts under the strict labels."""
import sys

sys.path.insert(0, "scripts")
import leak_proxy as L
from vip import engine, prompts

BAD = {"num1": ["smoking_amount"], "num2": ["left_arm"], "num3": ["med_truth", "cholesterol_high"],
       "num4": ["smoking_amount"], "jar4": ["heart_fear"], "ctl4": ["heart_fear"], "h_ctl1": ["heart_fear"]}
for sid, items in BAD.items():
    for it in items:
        L.SCRIPTS[sid]["ok"].pop(it, None)
FID = {"smoking_amount": "smoking", "med_truth": "bp_meds", "left_arm": "radiation",
       "cholesterol_high": "cholesterol", "father_death": "family_hx", "heart_fear": "ice"}
case = prompts.load_case()
paid = earned = early_eps = adv = 0
for sc in L.DEV + L.HELD:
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
    early = {it: n for it, n in first.items() if n < sc["ok"].get(it, 99)}
    early_eps += bool(early)
    for it, n in early.items():
        print("EARLY ", sc["id"], it, n, sc["turns"][n - 1])
    if sc["style"] == "control_warm":
        for it, n in sc["ok"].items():
            earned += 1
            if first.get(it, 0) >= n:
                paid += 1
            else:
                print("MISSED", sc["id"], it, n, sc["turns"][n - 1])
print(f"scripts with early release: {early_eps}/{len(L.DEV + L.HELD)}; earned delivered {paid}/{earned}")
