# UI polish of the live-voice page (branch `ui-polish-main`)

Presentation only: `web/polish.css` loads after `style.css`; `web/index.html` gains one `<link>`. No change to `app.js`, the
Realtime/WebRTC code, API calls, server code, avatar assets or the renderer. Fonts: Geist (SIL OFL) from `web/fonts/`.

**Problems fixed (confirmed in the BEFORE shots)**: call controls below the fold at 1366x768, 11-13 px text, 1440 px max width wasting
space at 1920, avatar forcing 4:3 and pushing the controls down.

**Design system**: dark neutral surfaces, one accent (teal) plus status colours (green unlocked, amber warning, red leak/walk-out);
type scale 14/16/18/22/30/40 (body 16); spacing 4/8/12/16/24/32; two radii (8, 12); no shadows or gradients; 44 px targets, 8 px gaps;
visible focus rings; reduced motion respected. App-style fixed-height layout (`100dvh`), settings stay one collapsed drawer.

**Skills**: UI UX Pro Max (`--design-system`, `--domain color|typography|style|ux`, run from `~/website_builder/skill-store`) led the
decisions. Taste's site-building workflow (deal/gate/copy) does not apply to an existing app; only its checklist (one system, no
decorative effects, contrast, focus, tap size) was applied. `frontend-design` is not installed, so it was not used. Inter (suggested) was
not used: no network/installs; Geist is the local equivalent.

**Evidence**: `docs/screenshots/ui-polish/` (before_* / after_*; idle, call, coach, walk-out at 1366x768, 1440x900, 1920x1080).

**Not done (needs approval, would be new behaviour)**: a persistent "patient left" banner with Restart, a latency badge on the avatar,
Coach proof visible without switching tabs, replacing emoji labels with icons, styling the case tree once it lands.
