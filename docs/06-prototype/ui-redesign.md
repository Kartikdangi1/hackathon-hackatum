# VIP clinical workspace

The consultation uses a porcelain and mineral-green application shell with a framed 4:3 patient view. At desktop widths the patient and transcript sit side by side. Stacked remains available and becomes the fallback when both panes no longer fit. The patient and transcript focus options change how space is allocated. The avatar, transcript and audio nodes stay mounted through these changes.

## Presentation boundaries

- `web/workspace.js` handles the split, rails, observation tabs, transcript DOM and session status display. It reads the existing mic RMS and patient analyser for its audio meter.
- `web/app.js` remains the session controller. It passes speaker names and completed turns to the workspace, projects transcript deltas by provider item ID when available, and continues to own the case, clinical gate, realtime transport and history. Partial rows are visual until their completed event arrives. Browser speech fallback is final-only.
- The doctor, patient and case metadata still come from `/api/config`. The clinical disclosure list hides topics that are still undisclosed. Instructor view reveals topics and thresholds locally. The data is still delivered to the browser.
- Reset ends the live session through the existing Stop handler, clears the consultation via a fresh page load, and restores configuration for the new session. Patient selection is locked once there are turns so a new case cannot inherit the previous case's turn ledger.
- Avatar appearance uses the existing SDK model selector. The default follows the patient profile. Avatar Studio retains its full expression, viseme, model and renderer controls.

## Components and visual references

| Component | Source | Integration |
|---|---|---|
| Split.js 1.6.5 | [Upstream](https://github.com/nathancahill/split/tree/master/packages/splitjs), MIT | The pinned upstream ESM build performs drag resizing. VIP adds a focusable separator with keyboard increments and limits. |
| Lucide Static 0.468.0 | [Upstream](https://github.com/lucide-icons/lucide), ISC and Feather MIT | Selected upstream SVG paths are bundled in a local sprite. |
| Geist | [Upstream](https://github.com/vercel/geist-font), SIL OFL 1.1 | Local variable Latin WOFF2 copied from the studio font catalog. |
| Meta Astryx 0.7.17 | [Upstream](https://github.com/meta/astryx), MIT | Native controls adopt the reviewed Button/CheckboxInput interaction guidance, focus ring geometry and fast transition token. |
| shadcn, AI Elements, LiveKit Agents UI and Agents Kit | [Resizable](https://ui.shadcn.com/docs/components/resizable), [Conversation](https://elements.ai-sdk.dev/components/conversation), [Agents UI](https://livekit.com/products/agents-ui), [Agents Kit](https://github.com/agents-ui/agents-kit) | Their examples informed resizable panes, transcript follow and return-to-latest, and the compact measured signal. VIP uses its own WebRTC and speech controller. |

Split.js, the Lucide sprite and Geist ship in `web/` with their notices. The FastAPI application serves all UI assets directly, with no frontend installation or separate build step.

The visual direction uses the close portrait framing and restrained controls seen in [Apple's FaceTime call controls](https://support.apple.com/guide/facetime/change-your-view-of-a-call-fctm35523/mac), the supporting panes of [Linear](https://linear.app/), and the patient-first presentation of [NVIDIA ACE](https://developer.nvidia.com/ace). The existing VIP avatar renderer supplies all character, lighting and physiological animation.
