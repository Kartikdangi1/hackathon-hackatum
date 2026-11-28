"""One-slide architecture sketch for the 3-minute pitch -> docs/06-prototype/architecture-pitch.svg.

    python scripts/arch_pitch.py
The full, file-level diagram is scripts/arch_diagram.py (architecture.svg). This one is for a room: five boxes,
big text, readable in ten seconds. Numbers come from docs/06-prototype/current-version.md and stress-test.md.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "06-prototype" / "architecture-pitch.svg"
W, H = 1600, 560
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
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>']
    # row 1: student -> browser <-> voice model
    o += box(60, 30, 300, 150, "#f8fafc", "#94a3b8", "🧑‍⚕️ Student",
             ["talks like a doctor", "(video call)"])
    o += box(450, 30, 560, 150, "#eef5ff", "#3b82f6", "Browser",
             ["noise filter · answers real words only", "3D patient face · lip-sync · emotion"])
    o += box(1100, 30, 440, 150, "#faf5ff", "#a855f7", "AI voice (OpenAI realtime)",
             ["hears and speaks", "never sees hidden facts"])
    o += arrow("M360,105 H446", "speaks", 403, 93)
    o += arrow("M1014,105 H1096", "audio", 1055, 93, both=True)
    # row 2: data -> engine (text left, live trust bars right)
    ey, eh = 280, 250
    o += box(60, ey, 300, eh, "#fffbeb", "#f59e0b", "Patient cases",
             ["10 patients", "6 conditions", "hidden facts by tier"])
    o.append(f'<rect x="450" y="{ey}" width="1090" height="{eh}" rx="16" fill="#dcfce7" stroke="#16a34a" stroke-width="4"/>')
    o.append(f'<text x="995" y="{ey + 44}" font-size="28" font-weight="700" fill="{INK}" text-anchor="middle">'
             'Patient engine  (our core)</text>')
    left = ["trust ↑ empathy, open questions", "trust ↓ jargon, blame, pressure",
            "tier 1 always · tier 2 after a good follow-up", "tier 3 only with enough trust",
            "→ \"what you may say in this reply\""]
    for k, ln in enumerate(left):
        o.append(f'<text x="480" y="{ey + 92 + k * 30}" font-size="19" fill="{MUTED}">{escape(ln)}</text>')
    # illustrative patient state (example values, like the trust panel in the app)
    bx, bw, lx = 1110, 330, 1000
    o.append(f'<line x1="{lx - 30}" y1="{ey + 72}" x2="{lx - 30}" y2="{ey + eh - 24}" stroke="#86efac" stroke-width="2"/>')
    bars = [("Trust", 0.62, "#16a34a", True), ("Rapport", 0.71, "#22c55e", False),
            ("Safety", 0.48, "#f59e0b", False), ("Clarity", 0.55, "#3b82f6", False)]
    for k, (name, v, col, ticks) in enumerate(bars):
        by = ey + 78 + k * 40
        o.append(f'<text x="{lx}" y="{by + 20}" font-size="18" font-weight="600" fill="{INK}">{name}</text>')
        o.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="26" rx="6" fill="#ffffff" stroke="#bbf7d0"/>')
        o.append(f'<rect x="{bx}" y="{by}" width="{bw * v:.0f}" height="26" rx="6" fill="{col}"/>')
        o.append(f'<text x="{bx + bw + 10}" y="{by + 20}" font-size="18" font-weight="700" fill="{col}">{v:.2f}</text>')
        if ticks:   # tier thresholds of this persona
            for t, lab in ((0.48, "tier 2"), (0.70, "tier 3")):
                tx = bx + bw * t
                o.append(f'<line x1="{tx:.0f}" y1="{by - 6}" x2="{tx:.0f}" y2="{by + 32}" stroke="{INK}" stroke-width="2"/>')
                o.append(f'<text x="{tx:.0f}" y="{by - 9}" font-size="15" font-weight="600" fill="{INK}" text-anchor="middle">{lab}</text>')
    o += arrow(f"M360,{ey + eh // 2} H446")
    o += arrow(f"M640,180 V{ey - 4}", "doctor's words", 640, 235)
    o += arrow(f"M1320,{ey - 4} V184", "reply note", 1320, 235)
    o.append("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    OUT.write_text(svg(), encoding="utf-8")
    print("wrote", OUT)
