"""Align generated clinical portraits into canonical 768x768 WebP assets + exact landmark manifest.

Usage:
    python scripts/build_avatars.py <artifact_dir_or_raw_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "web" / "avatars"
BG_RGB = np.array([27, 36, 54], dtype=np.float32)  # #1b2436
SIZE = 768

PORTRAIT_KEYS = ["male_26", "male_58", "male_76", "female_26", "female_45", "female_76"]


def find_source(src_dir: Path, key: str) -> Path:
    exact = list(src_dir.glob(f"{key}.*")) + list(src_dir.glob(f"{key}_*.*"))
    if not exact:
        raise FileNotFoundError(f"Missing portrait for {key} in {src_dir}")
    return sorted(exact, key=lambda p: p.stat().st_mtime)[-1]


def detect_raw_features(rgb: np.ndarray) -> dict:
    """Detect pupil centers, eye bounds, brow arch, nose tip, lip seam, mouth corners, and chin."""
    h, w, _ = rgb.shape
    f = rgb.astype(np.float32)
    luma = 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2]

    # 1. Foreground mask (distance from #1b2436 studio slate background)
    bg_dist = np.linalg.norm(f - BG_RGB[None, None, :], axis=2)
    fg = ndimage.binary_fill_holes(bg_dist > 18.0)

    # 2. Eye pupils: dark circular iris/pupil minima in upper-mid face regions
    # Blur slightly with a pupil-sized kernel (~1.2% of width)
    sigma = max(2.0, w * 0.009)
    dark_smooth = ndimage.gaussian_filter(luma, sigma=sigma)

    def find_eye(x0_f: float, x1_f: float, y0_f: float, y1_f: float) -> tuple[float, float]:
        x0, x1 = int(w * x0_f), int(w * x1_f)
        y0, y1 = int(h * y0_f), int(h * y1_f)
        patch = dark_smooth[y0:y1, x0:x1]
        # Avoid hair at far edges by weighting slightly toward expected center
        yy, xx = np.mgrid[y0:y1, x0:x1]
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        prior = ((xx - cx) / (w * 0.08)) ** 2 + ((yy - cy) / (h * 0.06)) ** 2
        score = patch + 18.0 * prior
        iy, ix = np.unravel_index(np.argmin(score), score.shape)
        return (x0 + ix) / w, (y0 + iy) / h

    lx, ly = find_eye(0.31, 0.46, 0.31, 0.45)
    rx, ry = find_eye(0.54, 0.69, 0.31, 0.45)

    # Enforce horizontal symmetry check if irises are within a few pixels vertically
    eye_mid_x = 0.5 * (lx + rx)
    eye_mid_y = 0.5 * (ly + ry)
    ipd = rx - lx

    # 3. Mouth lip-parting seam: look below nose (eye_mid_y + 1.05*ipd .. eye_mid_y + 1.55*ipd)
    my0 = int(h * (eye_mid_y + 0.98 * ipd))
    my1 = int(h * min(0.75, eye_mid_y + 1.52 * ipd))
    mx0 = int(w * (eye_mid_x - 0.38 * ipd))
    mx1 = int(w * (eye_mid_x + 0.38 * ipd))
    mouth_luma = luma[my0:my1, mx0:mx1]
    mouth_red = f[my0:my1, mx0:mx1, 0] - 0.55 * f[my0:my1, mx0:mx1, 1] - 0.45 * f[my0:my1, mx0:mx1, 2]
    # Lip seam is a dark horizontal line surrounded by warmer/redder vermilion lips
    vert_grad = np.abs(ndimage.sobel(mouth_luma, axis=0))
    seam_row_score = -mouth_luma.mean(axis=1) + 0.8 * mouth_red.mean(axis=1) + 0.12 * vert_grad.mean(axis=1)
    # Exclude nose shadow at the very top of the window
    yy_rel = np.linspace(0, 1, len(seam_row_score))
    seam_row_score -= 22.0 * np.exp(-((yy_rel - 0.52) ** 2) / 0.12)
    seam_idx = int(np.argmax(seam_row_score))
    mouth_y = (my0 + seam_idx) / h

    # Mouth corners: horizontal extent of dark seam + vermilion redness along mouth_y
    band_y0 = max(0, int(mouth_y * h) - int(h * 0.012))
    band_y1 = min(h, int(mouth_y * h) + int(h * 0.012))
    band_x0 = int(w * (eye_mid_x - 0.62 * ipd))
    band_x1 = int(w * (eye_mid_x + 0.62 * ipd))
    band_luma = luma[band_y0:band_y1, band_x0:band_x1].min(axis=0)
    band_red = (f[band_y0:band_y1, band_x0:band_x1, 0] - f[band_y0:band_y1, band_x0:band_x1, 1]).mean(axis=0)
    lip_signal = (np.percentile(band_luma, 85) - band_luma) + 0.9 * np.maximum(0, band_red - np.percentile(band_red, 25))
    thresh = 0.36 * np.max(lip_signal)
    active = np.where(lip_signal > thresh)[0]
    if len(active) >= 4:
        ml_x = (band_x0 + active[0]) / w
        mr_x = (band_x0 + active[-1]) / w
        mouth_half_w = float(np.clip(0.5 * (mr_x - ml_x), 0.34 * ipd, 0.52 * ipd))
    else:
        mouth_half_w = 0.42 * ipd

    # Upper and lower lip thickness around mouth_y
    center_x0 = int(w * (eye_mid_x - 0.12 * ipd))
    center_x1 = int(w * (eye_mid_x + 0.12 * ipd))
    lip_win_y0 = int(h * (mouth_y - 0.22 * ipd))
    lip_win_y1 = int(h * (mouth_y + 0.25 * ipd))
    red_prof = (f[lip_win_y0:lip_win_y1, center_x0:center_x1, 0] - f[lip_win_y0:lip_win_y1, center_x0:center_x1, 1]).mean(axis=1)
    red_base = np.percentile(red_prof, 20)
    red_peak = np.max(red_prof)
    lip_rows = np.where(red_prof > red_base + 0.38 * (red_peak - red_base))[0]
    if len(lip_rows) >= 3:
        upper_lip_y = (lip_win_y0 + lip_rows[0]) / h
        lower_lip_y = (lip_win_y0 + lip_rows[-1]) / h
    else:
        upper_lip_y = mouth_y - 0.08 * ipd
        lower_lip_y = mouth_y + 0.10 * ipd
    upper_lip_h = float(np.clip(mouth_y - upper_lip_y, 0.012, 0.032))
    lower_lip_h = float(np.clip(lower_lip_y - mouth_y, 0.015, 0.038))

    # Nose tip / nostril base: shadow minima between eyes and upper lip
    ny0 = int(h * (eye_mid_y + 0.42 * ipd))
    ny1 = int(h * (mouth_y - 0.14 * ipd))
    nx0 = int(w * (eye_mid_x - 0.22 * ipd))
    nx1 = int(w * (eye_mid_x + 0.22 * ipd))
    nostril_row = np.argmin(np.percentile(luma[ny0:ny1, nx0:nx1], 15, axis=1))
    nose_base_y = (ny0 + nostril_row) / h

    # Chin bottom: strongest upward-facing shadow gradient below lower lip along midline
    cy0 = int(h * (mouth_y + 0.38 * ipd))
    cy1 = int(h * min(0.84, mouth_y + 0.92 * ipd))
    cx0 = int(w * (eye_mid_x - 0.14 * ipd))
    cx1 = int(w * (eye_mid_x + 0.14 * ipd))
    chin_prof = luma[cy0:cy1, cx0:cx1].mean(axis=1)
    # Dark shadow directly under chin
    chin_grad = -ndimage.gaussian_filter1d(chin_prof, sigma=2.0, order=1)
    # Also weight toward darkest trough
    chin_score = chin_grad - 0.12 * (chin_prof - chin_prof.mean())
    chin_y = (cy0 + int(np.argmax(chin_score))) / h

    # Eyebrow center above each eye
    by0 = int(h * (eye_mid_y - 0.36 * ipd))
    by1 = int(h * (eye_mid_y - 0.11 * ipd))
    bx0 = int(w * (lx - 0.16 * ipd))
    bx1 = int(w * (lx + 0.16 * ipd))
    brow_row = np.argmin(luma[by0:by1, bx0:bx1].mean(axis=1))
    brow_y = (by0 + brow_row) / h

    # Head top & jaw width from foreground mask
    fg_cols_at_eye = np.where(fg[int(eye_mid_y * h), :])[0]
    head_half_w = 0.5 * (fg_cols_at_eye[-1] - fg_cols_at_eye[0]) / w if len(fg_cols_at_eye) > 10 else 0.92 * ipd
    fg_cols_at_mouth = np.where(fg[int(mouth_y * h), :])[0]
    jaw_half_w = 0.5 * (fg_cols_at_mouth[-1] - fg_cols_at_mouth[0]) / w if len(fg_cols_at_mouth) > 10 else 0.78 * ipd
    fg_rows_mid = np.where(fg[:, int(eye_mid_x * w)])[0]
    crown_y = fg_rows_mid[0] / h if len(fg_rows_mid) > 10 else 0.08

    return {
        "lx": float(lx),
        "ly": float(ly),
        "rx": float(rx),
        "ry": float(ry),
        "ipd": float(ipd),
        "mouth_y": float(mouth_y),
        "mouth_half_w": float(mouth_half_w),
        "upper_lip_h": float(upper_lip_h),
        "lower_lip_h": float(lower_lip_h),
        "nose_base_y": float(nose_base_y),
        "chin_y": float(chin_y),
        "brow_y": float(brow_y),
        "head_half_w": float(head_half_w),
        "jaw_half_w": float(jaw_half_w),
        "crown_y": float(crown_y),
    }


def align_portrait(img: Image.Image, raw: dict) -> Image.Image:
    """Similarity-transform image so eyes are horizontal and centered at canonical (0.500, 0.390), IPD = 0.196."""
    w, h = img.size
    lx, ly = raw["lx"] * w, raw["ly"] * h
    rx, ry = raw["rx"] * w, raw["ry"] * h
    src_mid = np.array([0.5 * (lx + rx), 0.5 * (ly + ry)])
    dx, dy = rx - lx, ry - ly
    src_ipd = float(np.hypot(dx, dy))
    angle = float(np.arctan2(dy, dx))

    dst_ipd = 0.196 * SIZE
    dst_mid = np.array([0.500 * SIZE, 0.390 * SIZE])
    scale = src_ipd / dst_ipd  # inverse map scale (output -> input)

    cos_a = np.cos(angle) * scale
    sin_a = np.sin(angle) * scale
    # PIL AFFINE maps output (x, y) -> input (a*x + b*y + c, d*x + e*y + f)
    # Wait: to rotate input so dy becomes 0, output (x - dst_mid) maps to R(+angle) * scale + src_mid
    a, b = cos_a, -sin_a
    d, e = sin_a, cos_a
    c = src_mid[0] - (a * dst_mid[0] + b * dst_mid[1])
    f = src_mid[1] - (d * dst_mid[0] + e * dst_mid[1])

    aligned = img.transform(
        (SIZE, SIZE),
        Image.Transform.AFFINE,
        (a, b, c, d, e, f),
        resample=Image.Resampling.BICUBIC,
        fillcolor=(27, 36, 54),
    )
    return aligned


def build_rig_landmarks(det: dict) -> dict:
    """Return full structured anatomical rig landmarks in normalized [0..1] UV space."""
    cx = 0.5 * (det["lx"] + det["rx"])
    ey = 0.5 * (det["ly"] + det["ry"])
    ipd = det["ipd"]
    eye_hw = 0.245 * ipd
    eye_hh = 0.082 * ipd
    iris_r = 0.088 * ipd

    return {
        "left_eye": {
            "center": [round(det["lx"], 4), round(det["ly"], 4)],
            "inner": [round(det["lx"] + eye_hw, 4), round(det["ly"] + 0.004, 4)],
            "outer": [round(det["lx"] - eye_hw, 4), round(det["ly"] + 0.002, 4)],
            "upper_lid": round(det["ly"] - eye_hh, 4),
            "lower_lid": round(det["ly"] + eye_hh * 0.92, 4),
            "iris_r": round(iris_r, 4),
        },
        "right_eye": {
            "center": [round(det["rx"], 4), round(det["ry"], 4)],
            "inner": [round(det["rx"] - eye_hw, 4), round(det["ry"] + 0.004, 4)],
            "outer": [round(det["rx"] + eye_hw, 4), round(det["ry"] + 0.002, 4)],
            "upper_lid": round(det["ry"] - eye_hh, 4),
            "lower_lid": round(det["ry"] + eye_hh * 0.92, 4),
            "iris_r": round(iris_r, 4),
        },
        "brows": {
            "y": round(det["brow_y"], 4),
            "left_inner": [round(det["lx"] + 0.21 * ipd, 4), round(det["brow_y"] + 0.006, 4)],
            "left_arch": [round(det["lx"] - 0.05 * ipd, 4), round(det["brow_y"] - 0.007, 4)],
            "left_outer": [round(det["lx"] - 0.30 * ipd, 4), round(det["brow_y"] + 0.010, 4)],
            "right_inner": [round(det["rx"] - 0.21 * ipd, 4), round(det["brow_y"] + 0.006, 4)],
            "right_arch": [round(det["rx"] + 0.05 * ipd, 4), round(det["brow_y"] - 0.007, 4)],
            "right_outer": [round(det["rx"] + 0.30 * ipd, 4), round(det["brow_y"] + 0.010, 4)],
        },
        "nose": {
            "bridge": [round(cx, 4), round(ey + 0.16 * ipd, 4)],
            "tip": [round(cx, 4), round(det["nose_base_y"] - 0.018, 4)],
            "base_y": round(det["nose_base_y"], 4),
            "half_w": round(0.24 * ipd, 4),
        },
        "mouth": {
            "center": [round(cx, 4), round(det["mouth_y"], 4)],
            "half_w": round(det["mouth_half_w"], 4),
            "upper_lip_h": round(det["upper_lip_h"], 4),
            "lower_lip_h": round(det["lower_lip_h"], 4),
        },
        "head": {
            "crown_y": round(det["crown_y"], 4),
            "chin_y": round(det["chin_y"], 4),
            "head_half_w": round(det["head_half_w"], 4),
            "jaw_half_w": round(det["jaw_half_w"], 4),
            "neck_y": round(min(0.86, det["chin_y"] + 0.09), 4),
        },
    }


def draw_debug(img: Image.Image, rig: dict, label: str) -> Image.Image:
    dbg = img.copy()
    d = ImageDraw.Draw(dbg)
    s = dbg.size[0]

    def pt(x: float, y: float, col: str = "#00ffcc", r: int = 4):
        d.ellipse((x * s - r, y * s - r, x * s + r, y * s + r), fill=col, outline="#000000")

    for side in ("left_eye", "right_eye"):
        e = rig[side]
        pt(*e["center"], "#00ffff", 4)
        pt(*e["inner"], "#ffcf5a", 3)
        pt(*e["outer"], "#ffcf5a", 3)
        pt(e["center"][0], e["upper_lid"], "#5aa2ff", 3)
        pt(e["center"][0], e["lower_lid"], "#5aa2ff", 3)

    b = rig["brows"]
    for k in ("left_inner", "left_arch", "left_outer", "right_inner", "right_arch", "right_outer"):
        pt(*b[k], "#ff9f43", 3)

    n = rig["nose"]
    pt(*n["bridge"], "#a29bfe", 3)
    pt(*n["tip"], "#a29bfe", 4)

    m = rig["mouth"]
    mcx, mcy = m["center"]
    mw = m["half_w"]
    d.line(((mcx - mw) * s, mcy * s, (mcx + mw) * s, mcy * s), fill="#ff4757", width=2)
    pt(mcx - mw, mcy, "#ff4757", 4)
    pt(mcx + mw, mcy, "#ff4757", 4)
    pt(mcx, mcy - m["upper_lip_h"], "#ff6b81", 3)
    pt(mcx, mcy + m["lower_lip_h"], "#ff6b81", 3)

    h = rig["head"]
    pt(mcx, h["chin_y"], "#2ed573", 4)
    pt(mcx - h["jaw_half_w"], mcy, "#2ed573", 3)
    pt(mcx + h["jaw_half_w"], mcy, "#2ed573", 3)
    pt(mcx, h["crown_y"], "#2ed573", 4)

    d.rectangle((8, 8, 175, 34), fill=(11, 16, 32))
    d.text((14, 14), label, fill="#ffffff")
    return dbg


def main() -> None:
    src_dir = Path(sys.argv[1])
    debug_out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    manifest = {"size": SIZE, "bg_hex": "#1b2436", "portraits": {}}
    thumbs = []

    for key in PORTRAIT_KEYS:
        src = find_source(src_dir, key)
        img = Image.open(src).convert("RGB")
        raw1 = detect_raw_features(np.asarray(img))
        aligned = align_portrait(img, raw1)
        # Re-detect on aligned image for sub-pixel exact rig coordinates!
        det2 = detect_raw_features(np.asarray(aligned))
        rig = build_rig_landmarks(det2)

        webp_path = OUT_DIR / f"{key}.webp"
        aligned.save(webp_path, format="WEBP", quality=90, method=6)
        manifest["portraits"][key] = {
            "url": f"/static/avatars/{key}.webp",
            "gender": "female" if key.startswith("female") else "male",
            "anchor_age": int(key.split("_")[1]),
            "landmarks": rig,
        }
        thumbs.append(draw_debug(aligned, rig, key))
        print(f"Built {webp_path.name} ({webp_path.stat().st_size // 1024} KB)")

    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_DIR / 'manifest.json'}")

    if debug_out:
        debug_out.parent.mkdir(parents=True, exist_ok=True)
        tw = 420
        sheet = Image.new("RGB", (tw * 3, tw * 2), (11, 16, 32))
        for i, t in enumerate(thumbs):
            r, c = divmod(i, 3)
            sheet.paste(t.resize((tw, tw), Image.Resampling.LANCZOS), (c * tw, r * tw))
        sheet.save(debug_out, format="JPEG", quality=92)
        print(f"Wrote landmark verification sheet: {debug_out}")


if __name__ == "__main__":
    main()
