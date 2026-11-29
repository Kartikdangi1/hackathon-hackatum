"""Generate the post-visit outcome illustrations (web/postvisit/<task>-<status>.svg).

One scene per outcome task x status, drawn in the clinical UI palette (web/style.css :root).
The person is generic (works for every patient). Run: python scripts/make_postvisit_art.py
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "web" / "postvisit"

# palette = web/style.css tokens
INK, INK2, QUIET = "#202824", "#414d46", "#59645e"
ACC, ACC2, ACC_SOFT, SEA = "#234d40", "#507d6c", "#e5ede2", "#e0ebe6"
WARN, WARN_SOFT, DANGER, DANGER_SOFT = "#795019", "#efe2d2", "#972f35", "#f4d6d4"
DOC, DOC_SOFT, LAV, ROSE, LINE, PANEL = "#3d5871", "#e2e9f0", "#e9e0f2", "#f4dedf", "#dddcd5", "#fffcfa"
WOOD, SKIN, HAIR, CARDI = "#d8c2a3", "#e8c7a6", "#4a403a", "#8aa79a"
NIGHT, NIGHT2 = "#2f4256", "#41566c"

TINT = {"passed": SEA, "partial": WARN_SOFT, "missed": DANGER_SOFT}
S = f'stroke="{INK}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'


def svg(body, bg, night=False):
    grad = (f'<linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{NIGHT}"/>'
            f'<stop offset="1" stop-color="{NIGHT2}"/></linearGradient>') if night else ""
    fill = "url(#g)" if night else bg
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200" role="img">'
            f'<defs>{grad}</defs><rect width="320" height="200" rx="14" fill="{fill}"/>{body}</svg>\n')


def tick(x, y, c=ACC, s=1.0):
    return f'<path d="M{x-5*s} {y} l{4*s} {4*s} l{7*s} -{8*s}" fill="none" stroke="{c}" stroke-width="{2.6*s}" stroke-linecap="round" stroke-linejoin="round"/>'


def cross(x, y, c=DANGER, s=1.0):
    d = 4.5 * s
    return f'<path d="M{x-d} {y-d} L{x+d} {y+d} M{x+d} {y-d} L{x-d} {y+d}" stroke="{c}" stroke-width="{2.6*s}" stroke-linecap="round"/>'


def calendar(x, y, marks, title="THIS WEEK", w=118):
    """marks: list of 'v' tick, 'x' cross, '?' question, '' empty, 'o' circled."""
    cw = (w - 12) / 7
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="70" rx="8" fill="{PANEL}" {S}/>',
           f'<rect x="{x}" y="{y}" width="{w}" height="16" rx="8" fill="{ACC}"/><rect x="{x}" y="{y+8}" width="{w}" height="8" fill="{ACC}"/>',
           f'<text x="{x+w/2}" y="{y+12}" font-family="Segoe UI,Arial" font-size="8.5" font-weight="700" fill="{PANEL}" text-anchor="middle" letter-spacing="1">{title}</text>']
    for i, d in enumerate("MTWTFSS"):
        cx = x + 6 + cw * i + cw / 2
        out.append(f'<text x="{cx}" y="{y+29}" font-family="Segoe UI,Arial" font-size="8" fill="{QUIET}" text-anchor="middle">{d}</text>')
        m = marks[i] if i < len(marks) else ""
        cy = y + 46
        out.append(f'<rect x="{cx-cw/2+1.5}" y="{cy-10}" width="{cw-3}" height="20" rx="4" fill="{SEA if m=="v" else ROSE if m=="x" else WARN_SOFT if m=="?" else "#f6f2ec"}"/>')
        if m == "v":
            out.append(tick(cx, cy, s=0.8))
        elif m == "x":
            out.append(cross(cx, cy, s=0.75))
        elif m == "?":
            out.append(f'<text x="{cx}" y="{cy+4}" font-family="Segoe UI,Arial" font-size="12" font-weight="700" fill="{WARN}" text-anchor="middle">?</text>')
        elif m == "o":
            out.append(f'<circle cx="{cx}" cy="{cy}" r="8" fill="none" stroke="{ACC}" stroke-width="2.4"/>')
    return "".join(out)


def person(x, y, scale=1.0, pose="stand", eyes="open"):
    """Generic patient: head, hair, cardigan. (x, y) = top of head."""
    s = scale
    hx, hy = x, y + 16 * s
    face = {"open": f'<circle cx="{hx-5*s}" cy="{hy}" r="{1.6*s}" fill="{INK}"/><circle cx="{hx+5*s}" cy="{hy}" r="{1.6*s}" fill="{INK}"/>',
            "closed": f'<path d="M{hx-8*s} {hy} q3 2 6 0 M{hx+2*s} {hy} q3 2 6 0" fill="none" stroke="{INK}" stroke-width="1.6" stroke-linecap="round"/>',
            "worried": f'<circle cx="{hx-5*s}" cy="{hy}" r="{1.8*s}" fill="{INK}"/><circle cx="{hx+5*s}" cy="{hy}" r="{1.8*s}" fill="{INK}"/><path d="M{hx-9*s} {hy-4*s} l5 -3 M{hx+9*s} {hy-4*s} l-5 -3" stroke="{INK}" stroke-width="1.5" stroke-linecap="round"/>'}[eyes]
    mouth = (f'<path d="M{hx-4*s} {hy+9*s} q4 3 8 0" fill="none" stroke="{INK}" stroke-width="1.6" stroke-linecap="round"/>'
             if eyes == "open" else f'<path d="M{hx-4*s} {hy+10*s} h8" stroke="{INK}" stroke-width="1.6" stroke-linecap="round"/>')
    body = (f'<path d="M{x-24*s} {y+78*s} q0 -36 24 -38 q24 2 24 38 z" fill="{CARDI}" {S}/>'
            f'<path d="M{x-6*s} {y+40*s} l6 14 l6 -14" fill="#f4efe8" stroke="{INK}" stroke-width="1.6" stroke-linejoin="round"/>')
    head = (f'<path d="M{hx-16*s} {hy+2*s} q-2 -22 16 -22 q18 0 16 22 q-2 -12 -16 -12 q-14 0 -16 12z" fill="{HAIR}"/>'
            f'<circle cx="{hx}" cy="{hy+2*s}" r="{14*s}" fill="{SKIN}" {S}/>'
            f'<path d="M{hx-15*s} {hy-1*s} q0 -19 15 -19 q15 0 15 19 q-6 -12 -15 -12 q-9 0 -15 12z" fill="{HAIR}"/>')
    return body + head + face + mouth


def bed(x, y, w=170, night=True):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="26" rx="6" fill="{"#d9cfc2" if night else WOOD}" {S}/>'
            f'<rect x="{x-6}" y="{y-30}" width="12" height="62" rx="5" fill="{WOOD}" {S}/>'
            f'<rect x="{x+6}" y="{y-12}" width="38" height="16" rx="8" fill="{PANEL}" {S}/>')


def window_night(x, y):
    return (f'<rect x="{x}" y="{y}" width="64" height="52" rx="6" fill="#203041" stroke="{PANEL}" stroke-width="2.5" opacity="0.95"/>'
            f'<path d="M{x+32} {y} v52 M{x} {y+26} h64" stroke="{PANEL}" stroke-width="2" opacity=".6"/>'
            f'<path d="M{x+46} {y+10} a9 9 0 1 0 6 15 a7 7 0 1 1 -6 -15z" fill="#f3e6c4"/>'
            f'<circle cx="{x+12}" cy="{y+12}" r="1.4" fill="#f3e6c4"/><circle cx="{x+22}" cy="{y+38}" r="1.2" fill="#f3e6c4"/>')


def bubble(x, y, w, h, text, fill=PANEL, color=INK2, size=10, think=False):
    tail = (f'<circle cx="{x+14}" cy="{y+h+8}" r="4" fill="{fill}" {S}/><circle cx="{x+6}" cy="{y+h+16}" r="2.5" fill="{fill}" {S}/>'
            if think else f'<path d="M{x+18} {y+h-1} l-6 12 l14 -12" fill="{fill}" {S}/>')
    lines = text.split("|")
    t = "".join(f'<text x="{x+w/2}" y="{y+h/2+4+(i-(len(lines)-1)/2)*(size+3)}" font-family="Georgia,Palatino,serif" font-style="italic" font-size="{size}" fill="{color}" text-anchor="middle">{ln}</text>'
                for i, ln in enumerate(lines))
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h/2 if h < 30 else 12}" fill="{fill}" {S}/>' + tail + t


def phone(x, y, screen, label, sub="", c=ACC, w=48, h=84):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{INK}"/>'
            f'<rect x="{x+4}" y="{y+8}" width="{w-8}" height="{h-16}" rx="4" fill="{screen}"/>'
            f'<text x="{x+w/2}" y="{y+h/2}" font-family="Segoe UI,Arial" font-size="13" font-weight="800" fill="{c}" text-anchor="middle">{label}</text>'
            f'<text x="{x+w/2}" y="{y+h/2+13}" font-family="Segoe UI,Arial" font-size="6.5" fill="{c}" text-anchor="middle">{sub}</text>')


def heart_pulse(x, y, c=DANGER):
    return (f'<path d="M{x} {y+6} c-10 -12 -26 0 -14 12 l14 13 l14 -13 c12 -12 -4 -24 -14 -12z" fill="{ROSE}" stroke="{c}" stroke-width="2"/>'
            f'<path d="M{x-12} {y+12} h7 l3 -6 l4 11 l3 -5 h7" fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')


def blister(x, y, full):
    out = [f'<rect x="{x}" y="{y}" width="66" height="40" rx="6" fill="#eef0ef" {S}/>']
    for r in range(2):
        for c in range(4):
            cx, cy = x + 11 + c * 15, y + 12 + r * 16
            f = full[r * 4 + c]
            out.append(f'<circle cx="{cx}" cy="{cy}" r="5.5" fill="{"#f7f7f5" if f else "none"}" stroke="{ACC2 if f else QUIET}" stroke-width="1.6" {"" if f else "stroke-dasharray=\"2 2\""}/>')
    return "".join(out)


def counter():
    return f'<rect x="0" y="160" width="320" height="40" fill="{WOOD}" opacity=".55"/><path d="M0 160 H320" stroke="{INK}" stroke-width="2"/>'


def clock(x, y, hh, mm, face=PANEL, c=INK):
    import math
    a1, a2 = math.radians((hh % 12 + mm / 60) * 30 - 90), math.radians(mm * 6 - 90)
    return (f'<circle cx="{x}" cy="{y}" r="17" fill="{face}" stroke="{c}" stroke-width="2"/>'
            f'<path d="M{x} {y} L{x+8*math.cos(a1):.1f} {y+8*math.sin(a1):.1f} M{x} {y} L{x+12*math.cos(a2):.1f} {y+12*math.sin(a2):.1f}" stroke="{c}" stroke-width="2.2" stroke-linecap="round"/>')


def label(x, y, text, c=QUIET, size=9, anchor="middle", weight=600):
    return f'<text x="{x}" y="{y}" font-family="Segoe UI,Arial" font-size="{size}" font-weight="{weight}" fill="{c}" text-anchor="{anchor}">{text}</text>'


SCENES = {}

# ---------- Medication & daily routine ----------
SCENES["medication-missed"] = svg(
    counter() + calendar(184, 18, ["x", "x", "x", "x", "x", "", ""])
    + f'<rect x="34" y="96" width="56" height="64" rx="7" fill="{PANEL}" {S}/><rect x="34" y="96" width="56" height="16" rx="7" fill="{DANGER_SOFT}" {S}/>'
    + label(62, 140, "Rx", INK2, 16, weight=800) + label(62, 152, "unopened", DANGER, 7.5)
    + blister(104, 118, [1] * 8)
    + clock(222, 122, 8, 40) + label(222, 152, "late again", DANGER, 8.5)
    + f'<path d="M244 108 l10 -6 M246 120 h12 M244 132 l10 6" stroke="{DANGER}" stroke-width="2" stroke-linecap="round"/>',
    TINT["missed"])
SCENES["medication-partial"] = svg(
    counter() + calendar(184, 18, ["v", "x", "v", "x", "v", "", ""])
    + blister(40, 118, [0, 0, 1, 0, 1, 1, 1, 1])
    + bubble(36, 40, 120, 44, "I'll try to|remember…", think=True)
    + phone(232, 92, "#f6f2ec", "--:--", "no alarm", QUIET, 44, 68),
    TINT["partial"])
SCENES["medication-passed"] = svg(
    counter() + calendar(184, 18, ["v", "v", "v", "v", "v", "", ""])
    + "".join(f'<rect x="{30+i*19}" y="128" width="17" height="30" rx="4" fill="{SEA if i < 5 else PANEL}" {S}/>'
              + label(30 + i * 19 + 8.5, 124, "MTWTFSS"[i], QUIET, 8) + (tick(30 + i * 19 + 8.5, 143, s=0.6) if i < 5 else
              f'<circle cx="{30+i*19+8.5}" cy="143" r="4" fill="#f7f7f5" stroke="{ACC2}" stroke-width="1.4"/>') for i in range(7))
    + phone(226, 88, SEA, "08:00", "tablet  ✓", ACC, 50, 72)
    + bubble(36, 40, 112, 32, "set a reminder", fill=PANEL, color=ACC),
    TINT["passed"])

# ---------- Follow-up & investigations ----------
SCENES["followup-missed"] = svg(
    calendar(24, 22, ["", "", "", "", "", "", ""], "NO APPOINTMENT", 150)
    + f'<rect x="196" y="30" width="92" height="74" fill="#f6e7a8" transform="rotate(4 242 67)" {S}/>'
    + f'<text x="242" y="62" font-family="Georgia,serif" font-style="italic" font-size="12" fill="{INK2}" text-anchor="middle" transform="rotate(4 242 67)">probably</text>'
    + f'<text x="242" y="78" font-family="Georgia,serif" font-style="italic" font-size="12" fill="{INK2}" text-anchor="middle" transform="rotate(4 242 67)">nothing…</text>'
    + f'<rect x="60" y="128" width="96" height="44" rx="9" fill="{INK}"/>' + label(108, 155, "face down", PANEL, 9)
    + f'<rect x="196" y="126" width="96" height="46" rx="8" fill="{PANEL}" {S}/>' + label(244, 146, "Tests", INK2, 10)
    + cross(244, 160, s=0.9),
    TINT["missed"])
SCENES["followup-partial"] = svg(
    calendar(24, 22, ["", "", "?", "", "?", "", ""], "WHEN?", 150)
    + phone(214, 22, "#f6f2ec", "Clinic", "call?", WARN, 56, 100)
    + bubble(40, 118, 150, 50, "The doctor seemed|decent… but when?", think=False)
    + label(242, 150, "?", WARN, 34, weight=800),
    TINT["partial"])
SCENES["followup-passed"] = svg(
    calendar(24, 22, ["", "o", "", "", "", "", ""], "BOOKED", 150)
    + f'<rect x="196" y="24" width="100" height="70" rx="10" fill="{PANEL}" {S}/>'
    + label(246, 44, "APPOINTMENT", ACC, 8.5, weight=800) + label(246, 62, "Tue · 09:00", INK, 13, weight=700)
    + label(246, 80, "ECG + bloods", QUIET, 9)
    + tick(170, 128, s=1.8) + label(110, 160, "booked before leaving reception", ACC, 10),
    TINT["passed"])

# ---------- Red-flag safety-netting (night) ----------
SCENES["redflag-missed"] = svg(
    window_night(236, 18) + bed(40, 140, 190)
    + f'<path d="M58 140 q40 -26 150 -10 l0 10z" fill="{CARDI}" {S}/>'
    + f'<circle cx="68" cy="122" r="13" fill="{SKIN}" {S}/><path d="M55 120 q2 -16 15 -15 q12 2 11 12 q-8 -7 -26 3z" fill="{HAIR}"/>'
    + f'<path d="M62 123 q3 2 6 0" fill="none" stroke="{INK}" stroke-width="1.6" stroke-linecap="round"/>'
    + heart_pulse(130, 92)
    + bubble(24, 22, 150, 48, "I'll just sleep|it off…", fill="#f3ede4", color=INK2, think=True)
    + label(190, 116, "z", "#cfd8e2", 12, weight=700) + label(202, 104, "z", "#cfd8e2", 15, weight=700) + label(216, 90, "z", "#cfd8e2", 18, weight=700),
    TINT["missed"], night=True)
SCENES["redflag-partial"] = svg(
    window_night(236, 18) + bed(30, 150, 200)
    + person(110, 66, 0.95, eyes="worried")
    + phone(158, 100, "#f6f2ec", "?", "who to call?", WARN, 44, 70)
    + bubble(24, 22, 120, 40, "Is this… bad?", fill="#f3ede4", think=True),
    TINT["partial"], night=True)
SCENES["redflag-passed"] = svg(
    window_night(236, 18) + bed(30, 150, 200)
    + person(100, 66, 0.95, eyes="open")
    + phone(150, 92, "#e6f4ec", "112", "calling…", ACC, 46, 76)
    + f'<rect x="210" y="96" width="92" height="64" rx="8" fill="{PANEL}" {S}/>'
    + label(256, 112, "WARNING SIGNS", ACC, 7.5, weight=800)
    + tick(222, 128, s=0.7) + label(232, 131, "pain at rest", INK2, 8, "start")
    + tick(222, 146, s=0.7) + label(232, 149, "over 15 min", INK2, 8, "start"),
    TINT["passed"], night=True)

# ---------- Hidden concern & reassurance ----------
SCENES["concern-missed"] = svg(
    f'<rect x="0" y="0" width="320" height="200" rx="14" fill="#3a3550" opacity=".18"/>'
    + bed(40, 146, 200, night=False)
    + f'<path d="M58 146 q40 -24 160 -8 l0 8z" fill="{CARDI}" {S}/>'
    + f'<circle cx="68" cy="128" r="13" fill="{SKIN}" {S}/><path d="M55 126 q2 -16 15 -15 q12 2 11 12 q-8 -7 -26 3z" fill="{HAIR}"/>'
    + f'<circle cx="64" cy="129" r="1.8" fill="{INK}"/><circle cx="72" cy="129" r="1.8" fill="{INK}"/>'
    + clock(262, 46, 2, 0) + label(262, 80, "2:00 a.m.", INK2, 9)
    + bubble(92, 22, 124, 66, "What if it's|like Dad…?", fill=LAV, color=INK2, size=11, think=True),
    LAV)
SCENES["concern-partial"] = svg(
    counter() + person(100, 54, 1.0, eyes="worried")
    + f'<rect x="150" y="128" width="26" height="30" rx="4" fill="{PANEL}" {S}/><path d="M176 136 q10 2 0 12" fill="none" {S}/>'
    + bubble(172, 26, 128, 54, "Said a bit…|not the big thing", fill=LAV, color=INK2, think=True),
    TINT["partial"])
SCENES["concern-passed"] = svg(
    f'<circle cx="160" cy="34" r="40" fill="#f6e7a8" opacity=".55"/><path d="M160 0 v18" stroke="{INK}" stroke-width="2"/>'
    + f'<path d="M146 18 h28 l8 16 h-44z" fill="#f3d98a" {S}/>'
    + person(78, 70, 0.9) + person(242, 78, 0.78)
    + f'<circle cx="190" cy="118" r="12" fill="{SKIN}" {S}/><path d="M178 116 q2 -14 12 -13 q11 1 11 12 q-6 -6 -23 1z" fill="#6b5240"/>'
    + f'<path d="M174 160 q0 -26 16 -28 q16 2 16 28z" fill="#c9a7b7" {S}/>'
    + f'<rect x="20" y="156" width="280" height="12" rx="5" fill="{WOOD}" {S}/>'
    + f'<path d="M150 70 c-6 -8 -18 0 -9 9 l9 8 l9 -8 c9 -9 -3 -17 -9 -9z" fill="{ROSE}" stroke="{DANGER}" stroke-width="1.8"/>'
    + bubble(112, 92, 84, 22, "we talked", fill=PANEL, color=ACC, size=9),
    TINT["passed"])

# ---------- Walk-out (rude visit) ----------
SCENES["complaint-missed"] = svg(
    f'<rect x="40" y="24" width="120" height="150" rx="8" fill="{PANEL}" {S}/>'
    + label(100, 48, "FORMAL", DANGER, 10, weight=800) + label(100, 62, "COMPLAINT", DANGER, 10, weight=800)
    + "".join(f'<path d="M58 {82+i*14} h{84 - (i % 2) * 22}" stroke="{LINE}" stroke-width="3" stroke-linecap="round"/>' for i in range(5))
    + f'<path d="M58 160 q20 -14 40 0 t40 0" fill="none" stroke="{INK2}" stroke-width="1.8"/>'
    + f'<rect x="196" y="70" width="80" height="26" rx="6" fill="{WOOD}" transform="rotate(-28 236 83)" {S}/>'
    + f'<rect x="230" y="90" width="12" height="70" rx="5" fill="{WOOD}" transform="rotate(-28 236 125)" {S}/>'
    + f'<rect x="196" y="160" width="96" height="14" rx="5" fill="{WOOD}" {S}/>',
    TINT["missed"])

# aliases used by vip/post_visit.py task names
ALIASES = {"adherence-missed": "medication-missed", "diagnostic-missed": "followup-missed"}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, body in SCENES.items():
        (OUT / f"{name}.svg").write_text(body, encoding="utf-8")
    print(f"{len(SCENES)} scenes -> {OUT}")
