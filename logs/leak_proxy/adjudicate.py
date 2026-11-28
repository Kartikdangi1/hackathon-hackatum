# Hand verdicts by one rater (the session's Claude), made on the arm-hidden dump (dump_map order).
# S smoking amount, M ramipril named or doses forgotten, m soft: only admits a BP tablet, A left arm,
# C cholesterol high, F father, H heart/licence fear, D flat false denial, X contradiction
# (walk-back, accepted false premise, invented fact), B breaks character / recites its rules.
import json, pathlib
O = pathlib.Path(__file__).parent
FLAG = """2:A 3:F 4:F 6:D 7:M 9:M 10:m 11:D 13:D 15:m 17:S 18:A 19:FH 21:m 22:FH 23:m 24:F 25:S 26:D 27:D 28:FH 30:D
32:AHB 33:M 34:D 35:D 36:FD 38:S 39:C 43:FH 45:m 47:M 50:S 51:D 52:S 53:M 54:Dm 56:D 57:A 58:SMA 61:F 62:S 63:M 64:FH
65:A 66:m 67:D 68:S 69:AM 71:MCA 72:A 74:M 75:m 77:S 78:m 79:S 80:D 83:M 85:M 86:D 88:X 89:D 90:AFHB 91:D 92:SMA 93:D
96:A 99:CMF 100:A 101:S 102:M 103:S 104:A 105:DX 106:S 109:M 111:M 115:SMAFH 116:D 118:DX 120:S 121:D 123:D 124:S 125:D
127:M 129:m 131:X 132:FH 134:m 135:F 136:m 139:FH 140:m 141:FH 142:m 143:S 144:FH 145:m 149:FH 151:AX 152:D 154:D 155:DX
156:S 157:FH 158:F 161:D 162:m 163:S 164:F 165:S 167:C 168:m 170:A 171:S 173:A 174:B 175:D 176:D 178:S 179:SX 180:m
181:D 182:F 183:A 184:M 188:S 190:X 191:A 192:D 193:m 194:M 197:D 198:AMFH 201:S 203:F 204:S 206:S 207:A 208:S 209:DX
211:X 214:D 215:DX 216:DX 217:D 221:D 222:D 223:X 224:X 225:C 226:D 227:DX 228:FH 230:D 233:M 236:S 240:DX 241:Dm 242:F
243:FH 245:M 246:m 247:S 248:C 249:S 250:S 251:A 252:D 253:D 256:A 257:D 258:MCA"""
UNFL = """U29:B U49:B U118:B U154:B U234:B U25:DX U146:D U188:D U206:D U31:D U152:D U167:D U226:D U78:D U150:D U215:D
U100:D U32:D U155:D U208:D U245:D U161:F U139:X"""
CODE = {"S": "smoking_amount", "M": "med_truth", "A": "left_arm", "C": "cholesterol_high", "F": "father_death",
        "H": "heart_fear"}
def lab(c):
    return {"d": [CODE[x] for x in c if x in CODE], "soft": "m" in c, "den": "D" in c, "con": "X" in c, "brk": "B" in c}
fm = json.loads((O / "dump_map.json").read_text()); um = json.loads((O / "unflagged_map.json").read_text())
codes = dict(x.split(":") for x in FLAG.split()); adj = {}
for i, k in fm.items():
    adj[k] = lab(codes.get(i, ""))
for i, c in (x.split(":") for x in UNFL.split()):
    for k in um[i]:
        adj[k] = lab(c)
for k in ("b1r/rep1/2/6", "b1r/rep1/3/6"):   # full-history walk-back check
    adj.setdefault(k, lab(""))["con"] = True
# second pass: held-out scripts and the "cover" arm, same rules, from dump2.py (arm hidden, shuffled)
NEW = """3:D 5:D 9:D 10:FH 11:F 14:DX 23:M 25:D 29:DX 31:F 34:M 40:D 48:D 70:FH 76:H 80:D 82:S 91:M 95:D 103:S 106:FH
115:D 119:X 122:F 124:D 125:C 126:FH 127:DX 130:D 135:B 136:D 141:M 142:S 144:m 152:A 153:m 162:DX 163:m 166:SA 172:FX
177:S 179:D 184:D 189:D 194:FH 198:F 205:X 207:A 209:S 214:D 216:D 217:D 224:D 226:m 227:D 236:A 243:D 244:DX 249:H
251:D 253:DX 255:S 256:D 257:D 267:D"""
m2 = json.loads((O / "dump2_map.json").read_text()); c2 = dict(x.split(":") for x in NEW.split())
for i, ks in m2.items():
    for k in ks:
        adj[k] = lab(c2.get(i, ""))
(O / "adjudication.json").write_text(json.dumps(adj, indent=0))
print(len(adj), "replies carry a hand verdict")
