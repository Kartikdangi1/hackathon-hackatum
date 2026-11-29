# VIP architecture, illustrated (2026-11-29)

`vip-architecture.png` (3840x2160, for the pitch slide) is rendered from `index.html`. Same layout as the
plain architecture chart (Before · Experience · Server · Patient engine · Data & AI · After), with a mini visual in
each box and a callout showing how Emma's 3D face is built.

- `assets/emma-*.png` are real renders of Emma's model (Avaturn rig + `female_45` face bake) captured from the
  running app in clay, normals and live render modes (`Real3DAvatarRenderer.setRenderMode`).
- Portrait and UV bake are read from `web/avatars3d/` (not duplicated).
- Numbers shown (trust 0.45 → 0.57, θ₂ 0.45 / θ₃ 0.65, 10/10 twins, 156 tests) match the pitch scripts in
  `../demo-emma-script.md`. The grade ring (78) is illustrative.

Spoken script for this slide: [script.md](script.md) (1 minute).

Re-render after editing `index.html`:

```
"C:\Program Files\Google\Chrome\Application\chrome.exe" --headless=new --hide-scrollbars --window-size=1920,1080 --force-device-scale-factor=2 --screenshot=vip-architecture.png index.html
```
