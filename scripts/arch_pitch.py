"""One-slide architecture sketch for the 3-minute pitch -> docs/06-prototype/architecture-pitch.svg.

    python scripts/arch_pitch.py
The full, file-level diagram is scripts/arch_diagram.py (architecture.svg). This one is for a room: five boxes,
big text, readable in ten seconds. Numbers come from docs/06-prototype/current-version.md and stress-test.md.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "06-prototype" / "architecture-pitch.svg"
W, H = 1600, 900
INK, MUTED = "#0f172a", "#475569"


def box(x, y, w, h, fill, stroke, title, lines, tsize=26, bsize=19, sw=2.5):
    o = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>',
         f'<text x="{x + w / 2}" y="{y + 42}" font-size="{tsize}" font-weight="700" fill="{INK}" '
         f'text-anchor="middle">{escape(title)}</text>']
    for i, ln in enumerate(lines):
        o.append(f'<text x="{x + w / 2}" y="{y + 78 + i * (bsize + 9)}" font-size="{bsize}" fill="{MUTED}" '
                 f'text-anchor="middle">{escape(ln)}</text>')
    return o


def arrow(d, label="", lx=0, ly=0, both=False):
    o = [f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="3" marker-end="url(#a)"'
         + (' marker-start="url(#a)"' if both else "") + "/>"]
    if label:
        o.append(f'<text x="{lx}" y="{ly}" font-size="18" font-weight="600" fill="{INK}" text-anchor="middle" '
                 f'paint-order="stroke" stroke="#ffffff" stroke-width="6">{escape(label)}</text>')
    return o


def svg() -> str:
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         'font-family="Inter, Segoe UI, Helvetica, Arial, sans-serif">',
         '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" '
         f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker></defs>',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="60" y="70" font-size="40" font-weight="800" fill="{INK}">How VIP works</text>',
         f'<text x="60" y="110" font-size="22" fill="{MUTED}">The engine decides what the patient may say. '
         'The AI voice only performs it.</text>']
    # row 1: student -> browser <-> voice model
    o += box(60, 170, 300, 150, "#f8fafc", "#94a3b8", "🧑‍⚕️ Student",
             ["talks like a doctor", "(video call)"])
    o += box(450, 170, 560, 150, "#eef5ff", "#3b82f6", "Browser",
             ["noise filter · answers real words only", "3D patient face · lip-sync · emotion"])
    o += box(1100, 170, 440, 150, "#faf5ff", "#a855f7", "AI voice (OpenAI realtime)",
             ["hears and speaks", "never sees hidden facts"])
    o += arrow("M360,245 H446", "speaks", 403, 233)
    o += arrow("M1014,245 H1096", "audio", 1055, 233, both=True)
    # row 2: data -> engine
    o += box(60, 420, 300, 175, "#fffbeb", "#f59e0b", "Patient cases",
             ["10 patients", "6 conditions", "hidden facts by tier"])
    o += box(450, 420, 1090, 175, "#dcfce7", "#16a34a", "Patient engine  (our core)",
             ["trust goes up with empathy, down with jargon, blame and pressure",
              "tier 1 always told · tier 2 after a good follow-up · tier 3 only with trust",
              "→ \"what you may say in this reply\", sent to the AI voice"], tsize=28, sw=4)
    o += arrow("M360,507 H446")
    o += arrow("M640,320 V416", "doctor's words", 640, 375)
    o += arrow("M1320,416 V324", "reply note", 1320, 375)
    # proof strip: three mini bar charts (numbers from current-version.md and stress-test.md)
    o.append(f'<text x="60" y="672" font-size="20" font-weight="700" fill="{INK}">Measured, not claimed</text>')
    BAD, GOOD, TRACK = "#dc2626", "#16a34a", "#e2e8f0"
    charts = [
        ("Hidden facts leaked early (of 60 hostile tries)", 60,
         [("Single prompt", 36, BAD, "36"), ("Our engine", 0, GOOD, "0")]),
        ("Errors found by 6 doctor bots (10 patients)", 7,
         [("First round", 7, BAD, "7"), ("After fixes", 0, GOOD, "0")]),
        ("Naturalness vs real GP consults (0–100)", 100,
         [("First live test", 9, BAD, "9"), ("Latest", 52, GOOD, "52")]),
    ]
    for i, (title, vmax, bars) in enumerate(charts):
        x, y = 60 + i * 500, 688
        o.append(f'<rect x="{x}" y="{y}" width="480" height="170" rx="14" fill="#f8fafc" stroke="#cbd5e1" stroke-width="2"/>')
        o.append(f'<text x="{x + 22}" y="{y + 34}" font-size="18" font-weight="700" fill="{INK}">{escape(title)}</text>')
        for k, (label, v, col, txt) in enumerate(bars):
            by = y + 62 + k * 52
            bx, bw = x + 150, 270
            o.append(f'<text x="{x + 22}" y="{by + 21}" font-size="17" fill="{MUTED}">{escape(label)}</text>')
            o.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="30" rx="6" fill="{TRACK}"/>')
            w = max(6, bw * v / vmax)
            o.append(f'<rect x="{bx}" y="{by}" width="{w:.0f}" height="30" rx="6" fill="{col}"/>')
            o.append(f'<text x="{bx + w + 10:.0f}" y="{by + 23}" font-size="22" font-weight="800" fill="{col}">{txt}</text>')
    o.append("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    OUT.write_text(svg(), encoding="utf-8")
    print("wrote", OUT)
