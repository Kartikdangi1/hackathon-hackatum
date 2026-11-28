"""Architecture diagram of the whole VIP implementation -> docs/06-prototype/architecture.svg (+ .png).

    python scripts/arch_diagram.py            # SVG (no dependencies)
PNG: render the SVG in any browser, or see docs/06-prototype/architecture.md for the command used.
Edit BOXES / ARROWS when the code changes; every box names the files that implement it.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "06-prototype" / "architecture.svg"
W, H = 1700, 1060
LH = 17          # line height of body text

# Layer colours: fill, stroke, header
C = {
    "web":  ("#eef5ff", "#3b82f6", "#1d4ed8"),
    "api":  ("#f0fdf4", "#22c55e", "#15803d"),
    "core": ("#dcfce7", "#16a34a", "#14532d"),
    "ai":   ("#faf5ff", "#a855f7", "#7e22ce"),
    "data": ("#fffbeb", "#f59e0b", "#b45309"),
    "off":  ("#f8fafc", "#94a3b8", "#334155"),
}

# Group frames: (x, y, w, h, layer, title)
GROUPS = [
    (20, 70, 450, 670, "web", "BROWSER  ·  web/  (Chrome)"),
    (500, 70, 640, 680, "api", "BACKEND  ·  vip/  FastAPI (Docker)"),
    (1170, 70, 510, 300, "ai", "OPENAI  ·  own key (llm.py)"),
    (1170, 420, 510, 330, "data", "CASE & PERSONA DATA  ·  vip/data/"),
    (20, 775, 1660, 245, "off", "OFFLINE  ·  evaluation, tests and asset pipeline (scripts/, tests/)"),
]

# Boxes: id -> (x, y, w, layer, title, [lines])   height is computed from the line count
BOXES = {
    # browser
    "mic":   (40, 110, 410, "web", "Mic chain  ·  app.js cleanMic",
              ["getUserMedia → RNNoise + noise gate (AudioWorklets,",
               "vendored web-noise-suppressor) → clean track"]),
    "turns": (40, 190, 410, "web", "Turn manager  ·  app.js startLive / turnKind",
              ["Replies only to real words: noise, fillers and",
               "transcriber echo dropped; unfinished sentence held;",
               "graceful barge-in; push-to-talk test mode (Space)"]),
    "reply": (40, 290, 410, "web", "Reply composer  ·  app.js respond()",
              ["engine note (600 ms race, safe default) + delivery",
               "plan + \"you already said\" lines → response.create"]),
    "avatar": (40, 375, 410, "web", "3D avatar  ·  avatar-sdk.js, avatar-3d.js",
               ["Three.js rigs (meshopt *.min.glb) + baked photo faces;",
                "visemes from speech, emotion from trust; all rigs",
                "preloaded in the background for instant switching"]),
    "ui":    (40, 475, 410, "web", "Student call UI  ·  index.html, app.js",
              ["10 patients + 🎲 random · Video call · text fallback ·",
               "Auto demo (AI student) · tabs: Transcript, Chart (EHR),",
               "Coach (facts, leaks, tips), Metrics (latency, naturalness)"]),
    "teacher": (40, 575, 410, "web", "Teacher studio  ·  avatar-studio.html (/teacher)",
                ["Random / custom patients by difficulty, case generator,",
                 "hand-off to the student page (/?patient=…)"]),
    "browserllm": (40, 660, 410, "web", "No-key fallback",
                   ["Web Speech API recognition + synthesis in the browser"]),
    # backend
    "session": (520, 110, 600, "api", "Session builder  ·  POST /api/realtime/session  (server.py)",
                ["engine.instructions: persona + everyday facts only (hidden facts removed)",
                 "+ inner life + visit memory + voice & delivery rules → ephemeral key"]),
    "engine": (520, 190, 600, "core", "PATIENT ENGINE  ·  POST /api/engine/turn  (engine.py, engine_api.py)",
               ["1  tag the question: bounded concept matching (weak \"~\" concepts need support)",
                "2  trust Δ: empathy, open questions ↑ · jargon, judgement, blame, pressure,",
                "    interruptions, 3+ questions ↓",
                "3  tier gate per fact: tier 1 always · tier 2 downplayed until a clean follow-up",
                "    (+0.15 toward θ₂) · tier 3 only with warmth (θ₃) · persona bluff",
                "4  note \"CASE FACTS FOR THIS REPLY ONLY\" + write-once said ledger"]),
    "text":  (520, 345, 600, "api", "Text loop  ·  POST /api/engine/patient_turn",
              ["gate → LLM → validator (numbers, medical terms, jargon, repeats, empty)",
               "→ regenerate once → varied fallback → said ledger   (text mode, auto demo)"]),
    "deliv": (520, 425, 600, "api", "Delivery & voice  ·  delivery.py, voices.py, inner_life.py",
              ["per reply: opener, gap (PriMock57 timing), prosody, length; per-persona voice,",
               "accent, speed; first-person inner life that colours but never adds facts"]),
    "helpers": (520, 505, 600, "api", "Supporting endpoints  ·  server.py",
                ["/api/tag_facts (facts + unasked leaks for the Coach) · /api/doctor_turn (AI student)",
                 "/api/tts · /api/memory (returning patient) · /api/naturalness · /api/log",
                 "/api/config (patients + patient_cases) · personas & cases CRUD"]),
    "gen":   (520, 600, 600, "api", "Patient constructor  ·  constructor.py, ledger_builder.py, roster.py",
              ["difficulty presets → random persona vectors; condition → case ledger",
               "(OSCE blueprints or LLM) → lint_case(); extra roster registered at start"]),
    "valid": (520, 680, 600, "api", "Checks  ·  validate.py, engine.lint_case, naturalness.py",
              ["reply validator · case linter · naturalness score vs real patients"]),
    # openai
    "rt":    (1190, 110, 470, "ai", "gpt-realtime  ·  WebRTC voice",
              ["server VAD (350 ms silence), noise reduction,",
               "transcription (English, medical prompt); the browser",
               "decides when to reply (auto-response off)"]),
    "txt":   (1190, 210, 470, "ai", "gpt-4.1-mini  ·  text",
              ["text-mode patient, AI student doctor, fact tagger,",
               "stress-test doctors + judge"]),
    "tts":   (1190, 290, 470, "ai", "gpt-4o-mini-tts  ·  speech for text mode",
              ["fallback providers: Groq · Gemini · OpenRouter · Ollama"]),
    # data
    "cases": (1190, 460, 470, "data", "Case ledgers  ·  case_<condition>.json  (6)",
              ["chest pain, heart failure, asthma, migraine,",
               "appendicitis, diabetes: facts with tier, concepts,",
               "downplayed + cover lines, spoiler-free medical record"]),
    "pers":  (1190, 560, 470, "data", "Personas  ·  personas.json + roster_extra.json  (10)",
              ["trust_start, θ per tier, bluff, openness, verbosity,",
               "voice + accent, avatar face, difficulty"]),
    "cast":  (1190, 645, 470, "data", "Casting  ·  casting.py + persona_cases.json",
              ["fits a shared case onto each persona: identity,",
               "pronouns, life details; medical facts unchanged"]),
    # offline
    "stress": (40, 815, 390, "off", "Stress test  ·  stress_sim.py",
               ["6 doctor bots (rude → empathetic), each with",
                "a random patient, only the chart + conversation;",
                "LLM judge: contradictions, invented facts, leaks"]),
    "leak":  (450, 815, 390, "off", "Leak proxy  ·  leak_proxy.py",
              ["hostile scripts: single prompt leaked early",
               "in 36/60 episodes, engine gate in 0/60"]),
    "nat":   (860, 815, 390, "off", "Naturalness  ·  naturalness.py, primock_gaps.py",
              ["PriMock57 real GP consults (CC BY 4.0):",
               "517 ms reply gap, 6 words/turn, fillers, short turns"]),
    "tests": (1270, 815, 390, "off", "Tests  ·  pytest, offline (VIP_FAKE=1)",
              ["engine, casting, roster, validator, delivery,",
               "voices, memory, server endpoints"]),
    "assets": (40, 925, 800, "off", "Avatar assets  ·  bake_face_textures.py + gltf-transform",
               ["AI portrait (fictional person) → MediaPipe face landmarks → texture baked onto the rig's head",
                "→ meshopt + WebP compression (30.8 MB → 5.8 MB, every blendshape kept)"]),
    "docs":  (860, 925, 800, "off", "Docs  ·  docs/  (single source of truth)",
              ["current-version.md (start here) · stress-test.md · decisions.md · voice design ·",
               "research (turn gaps, game dialogue) · setup (Docker, keys, budget)"]),
}

# Arrows: (path d, label, label x, label y, style)   style: "flow" (numbered live turn) or "dep"
ARROWS = [
    ("M450,520 H476 V150 H520", "① start call", 476, 510, "flow"),
    ("M1120,150 H1190", "key + prompt", 1155, 140, "flow"),
    ("M430,110 V60 H1600 V110", "② WebRTC: doctor audio ↑ · patient audio + transcripts ↓ · reply note ↑", 1015, 54, "flow"),
    ("M450,225 H494 V240 H520", "③ words", 494, 214, "flow"),
    ("M520,300 H494 V320 H450", "④ note + plan", 468, 340, "flow"),
    ("M1170,640 H1140", "cast case + persona", 1155, 630, "dep"),
    ("M1140,250 H1170", "text calls", 1155, 240, "dep"),
]


def box_h(lines: list[str]) -> int:
    return 30 + LH * len(lines) + 6


def svg() -> str:
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         'font-family="Inter, Segoe UI, Helvetica, Arial, sans-serif">',
         '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
         'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#0f172a"/></marker>'
         '<marker id="d" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
         'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#64748b"/></marker></defs>',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         '<text x="20" y="38" font-size="24" font-weight="700" fill="#0f172a">VIP · Virtual Interview Patient — '
         'architecture of the whole implementation</text>',
         '<text x="20" y="60" font-size="14" fill="#475569">The engine decides what the patient may say; the '
         'language model only performs it. ①–④ = one live voice turn.</text>']
    o.append('<g transform="translate(0,20)">')
    for x, y, w, h, layer, title in GROUPS:
        f, s, hc = C[layer]
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{f}" stroke="{s}" '
                 'stroke-width="1.5" stroke-dasharray="6 4"/>')
        o.append(f'<text x="{x + 16}" y="{y + 24}" font-size="13" font-weight="700" letter-spacing="0.6" '
                 f'fill="{hc}">{escape(title)}</text>')
    for bid, (x, y, w, layer, title, lines) in BOXES.items():
        f, s, hc = C[layer]
        h = box_h(lines)
        fill = "#ffffff" if layer != "core" else C["core"][0]
        sw = 2.6 if layer == "core" else 1.4
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{s}" '
                 f'stroke-width="{sw}"/>')
        o.append(f'<text x="{x + 12}" y="{y + 20}" font-size="14" font-weight="700" fill="{hc}">'
                 f'{escape(title)}</text>')
        for i, ln in enumerate(lines):
            o.append(f'<text x="{x + 12}" y="{y + 40 + i * LH}" font-size="12.5" fill="#1e293b" '
                     f'xml:space="preserve">{escape(ln)}</text>')
    for d, label, lx, ly, style in ARROWS:
        if not d:
            continue
        if style == "flow":
            o.append(f'<path d="{d}" fill="none" stroke="#0f172a" stroke-width="2" marker-end="url(#a)"/>')
        elif style == "dep":
            o.append(f'<path d="{d}" fill="none" stroke="#64748b" stroke-width="1.6" stroke-dasharray="5 4" '
                     'marker-end="url(#d)"/>')
        else:
            continue
        if label:
            o.append(f'<text x="{lx}" y="{ly}" font-size="12" font-weight="600" fill="#0f172a" '
                     f'text-anchor="middle" paint-order="stroke" stroke="#ffffff" stroke-width="4">'
                     f'{escape(label)}</text>')
    o.append("</g>")
    o.append("</svg>")
    return "\n".join(o)


if __name__ == "__main__":
    OUT.write_text(svg(), encoding="utf-8")
    print("wrote", OUT)
