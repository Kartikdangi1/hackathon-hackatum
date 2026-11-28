"""Build 4:3 GP consultation video-call avatar assets, aligned talk blendshape, and pure oral-cavity atlas.

Usage:
    python scripts/build_avatars.py <artifact_dir> [debug_sheet.jpg]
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
W, H = 896, 672  # 4:3 telehealth / GP consultation video-call aspect ratio
DST_IPD_FRAC = 0.132
DST_EYE_MID = (0.500, 0.345)

PORTRAIT_KEYS = ["male_26", "male_58", "male_76", "female_26", "female_45", "female_76"]
SLATE_BG = np.array([27.0, 36.0, 54.0], dtype=np.float32)

# Sub-pixel calibrated anatomical landmarks in raw source-image normalized [0..1] coordinates,
# verified directly against 400% coordinate-grid overlays (`ruler_faces.jpg`).
CALIBRATED_RAW = {
    "male_26": {
        "lx": 0.4551, "ly": 0.3413, "rx": 0.5498, "ry": 0.3413,
        "ul_dy": 0.0115, "ll_dy": 0.0100,
        "brow_y": 0.3040,
        "nose_tip_y": 0.3980, "nose_base_y": 0.4130,
        "mouth_x": 0.5024, "mouth_y": 0.4492, "mouth_half_w": 0.0410,
        "upper_lip_h": 0.0115, "lower_lip_h": 0.0165,
        "chin_y": 0.5260, "crown_y": 0.1350, "jaw_half_w": 0.0920,
    },
    "male_58": {
        "lx": 0.4655, "ly": 0.3220, "rx": 0.5505, "ry": 0.3220,
        "ul_dy": 0.0115, "ll_dy": 0.0100,
        "brow_y": 0.2890,
        "nose_tip_y": 0.4050, "nose_base_y": 0.4250,
        "mouth_x": 0.5080, "mouth_y": 0.4885, "mouth_half_w": 0.0345,
        "upper_lip_h": 0.0105, "lower_lip_h": 0.0150,
        "chin_y": 0.5740, "crown_y": 0.0950, "jaw_half_w": 0.0780,
    },
    "male_76": {
        "lx": 0.4600, "ly": 0.3955, "rx": 0.5470, "ry": 0.3955,
        "ul_dy": 0.0095, "ll_dy": 0.0090,
        "brow_y": 0.3640,
        "nose_tip_y": 0.4540, "nose_base_y": 0.4690,
        "mouth_x": 0.5035, "mouth_y": 0.5030, "mouth_half_w": 0.0425,
        "upper_lip_h": 0.0085, "lower_lip_h": 0.0120,
        "chin_y": 0.5780, "crown_y": 0.1880, "jaw_half_w": 0.0900,
    },
    "female_26": {
        "lx": 0.4395, "ly": 0.3623, "rx": 0.5664, "ry": 0.3623,
        "ul_dy": 0.0135, "ll_dy": 0.0115,
        "brow_y": 0.3160,
        "nose_tip_y": 0.4340, "nose_base_y": 0.4520,
        "mouth_x": 0.5029, "mouth_y": 0.4980, "mouth_half_w": 0.0480,
        "upper_lip_h": 0.0145, "lower_lip_h": 0.0205,
        "chin_y": 0.5840, "crown_y": 0.1150, "jaw_half_w": 0.1080,
    },
    "female_45": {
        "lx": 0.4541, "ly": 0.4004, "rx": 0.5596, "ry": 0.4004,
        "ul_dy": 0.0120, "ll_dy": 0.0105,
        "brow_y": 0.3620,
        "nose_tip_y": 0.4600, "nose_base_y": 0.4760,
        "mouth_x": 0.5068, "mouth_y": 0.5127, "mouth_half_w": 0.0470,
        "upper_lip_h": 0.0115, "lower_lip_h": 0.0175,
        "chin_y": 0.5880, "crown_y": 0.1820, "jaw_half_w": 0.0960,
    },
    "female_76": {
        "lx": 0.4297, "ly": 0.3388, "rx": 0.5732, "ry": 0.3388,
        "ul_dy": 0.0125, "ll_dy": 0.0110,
        "brow_y": 0.2980,
        "nose_tip_y": 0.4220, "nose_base_y": 0.4420,
        "mouth_x": 0.5015, "mouth_y": 0.4971, "mouth_half_w": 0.0540,
        "upper_lip_h": 0.0110, "lower_lip_h": 0.0150,
        "chin_y": 0.5790, "crown_y": 0.1000, "jaw_half_w": 0.1140,
    },
}


def find_latest(src_dir: Path, prefix: str) -> Path | None:
    matches = list(src_dir.glob(f"{prefix}.*")) + list(src_dir.glob(f"{prefix}_*.*"))
    if not matches:
        return None
    return sorted(matches, key=lambda p: p.stat().st_mtime)[-1]


def detect_features_fallback(rgb: np.ndarray) -> dict:
    """Automatic landmark fallback for any custom portrait not in CALIBRATED_RAW."""
    h, w, _ = rgb.shape
    f = rgb.astype(np.float32)
    luma = 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2]

    skin_raw = ((f[:, :, 0] - f[:, :, 1]) > 13.0) & ((f[:, :, 0] - f[:, :, 2]) > 22.0) & (luma > 48.0) & (luma < 236.0)
    center_mask = np.zeros_like(skin_raw)
    center_mask[int(h * 0.08):int(h * 0.76), int(w * 0.32):int(w * 0.68)] = True
    skin_raw &= center_mask

    labeled, num = ndimage.label(ndimage.binary_closing(skin_raw, iterations=4))
    if num > 0:
        best_lbl = max(range(1, num + 1), key=lambda lbl: int(np.sum(labeled == lbl)))
        face_mask = ndimage.binary_fill_holes(labeled == best_lbl)
    else:
        face_mask = center_mask

    sigma_iris = max(1.8, min(w, h) * 0.006)
    iris_dark = ndimage.gaussian_filter(luma, sigma=sigma_iris)
    shift = max(4, int(w * 0.018))
    horiz_dip = np.minimum(np.roll(iris_dark, shift, axis=1), np.roll(iris_dark, -shift, axis=1)) - iris_dark
    valid_eye = face_mask & np.roll(face_mask, shift, axis=1) & np.roll(face_mask, -shift, axis=1)
    eye_score = np.where(valid_eye, 1.6 * horiz_dip - 0.25 * iris_dark, -1e6)

    y0_i, y1_i = int(h * 0.28), int(h * 0.44)
    best_sc = -1e18
    lx, ly, rx, ry = 0.44, 0.35, 0.56, 0.35
    for y_i in range(y0_i, y1_i):
        for cx_i in range(int(w * 0.48), int(w * 0.52) + 1, 2):
            for hd in range(int(w * 0.038), int(w * 0.082), 2):
                sc = float(eye_score[y_i, cx_i - hd] + eye_score[y_i, cx_i + hd])
                if sc > best_sc:
                    best_sc = sc
                    lx, ly = (cx_i - hd) / w, y_i / h
                    rx, ry = (cx_i + hd) / w, y_i / h

    ipd_x = rx - lx
    ey = 0.5 * (ly + ry)
    cx = 0.5 * (lx + rx)
    return {
        "lx": lx, "ly": ly, "rx": rx, "ry": ry,
        "ul_dy": 0.012, "ll_dy": 0.011,
        "brow_y": ey - 0.038,
        "nose_tip_y": ey + 0.075, "nose_base_y": ey + 0.092,
        "mouth_x": cx, "mouth_y": ey + 0.145, "mouth_half_w": 0.44 * ipd_x,
        "upper_lip_h": 0.013, "lower_lip_h": 0.018,
        "chin_y": ey + 0.225, "crown_y": max(0.08, ey - 0.22), "jaw_half_w": 0.90 * ipd_x,
    }


def compute_affine_coeffs(img_size: tuple[int, int], raw: dict) -> tuple[float, float, float, float, float, float]:
    """Compute affine transform `(a, b, c, d, e, f)` mapping output `(W, H)` pixels to source `(sw, sh)` pixels."""
    sw, sh = img_size
    lx, ly = raw["lx"] * sw, raw["ly"] * sh
    rx, ry = raw["rx"] * sw, raw["ry"] * sh
    src_mid = np.array([0.5 * (lx + rx), 0.5 * (ly + ry)])
    dx, dy = rx - lx, ry - ly
    src_ipd = float(np.hypot(dx, dy))
    angle = float(np.clip(np.arctan2(dy, dx), -0.026, 0.026))

    dst_ipd = DST_IPD_FRAC * W
    dst_mid = np.array([DST_EYE_MID[0] * W, DST_EYE_MID[1] * H])
    scale = src_ipd / dst_ipd

    # Keep inside source frame so background walls/bookshelves never reflect at borders
    max_scale_x = min(src_mid[0] / dst_mid[0], (sw - src_mid[0]) / (W - dst_mid[0])) * 1.02
    max_scale_y = min(src_mid[1] / dst_mid[1], (sh - src_mid[1]) / (H - dst_mid[1])) * 1.02
    scale = min(scale, max_scale_x, max_scale_y)

    cos_a, sin_a = np.cos(angle) * scale, np.sin(angle) * scale
    a, b = cos_a, -sin_a
    d, e = sin_a, cos_a
    c = src_mid[0] - (a * dst_mid[0] + b * dst_mid[1])
    f = src_mid[1] - (d * dst_mid[0] + e * dst_mid[1])
    return (float(a), float(b), float(c), float(d), float(e), float(f))


def map_src_to_dst_norm(img_size: tuple[int, int], coeffs: tuple, sx_norm: float, sy_norm: float) -> tuple[float, float]:
    """Invert `(a, b, c, d, e, f)` analytically to map source normalized coords to exact output `(W, H)` normalized coords."""
    sw, sh = img_size
    a, b, c, d, e, f = coeffs
    sx = sx_norm * sw - c
    sy = sy_norm * sh - f
    det = a * e - b * d
    ox = (e * sx - b * sy) / det
    oy = (-d * sx + a * sy) / det
    return (float(ox / W), float(oy / H))


def apply_affine(img: Image.Image, coeffs: tuple) -> Image.Image:
    arr = np.asarray(img)
    pad = 96
    padded = Image.fromarray(np.pad(arr, ((pad, pad), (pad, pad), (0, 0)), mode="reflect"))
    a, b, c, d, e, f = coeffs
    return padded.transform(
        (W, H), Image.Transform.AFFINE, (a, b, c + pad, d, e, f + pad), resample=Image.Resampling.BICUBIC
    )


def build_rig_from_raw(img_size: tuple[int, int], coeffs: tuple, raw: dict) -> dict:
    """Transform calibrated source landmarks into exact output-space `manifest.json` rig landmarks."""
    lx, ly = map_src_to_dst_norm(img_size, coeffs, raw["lx"], raw["ly"])
    rx, ry = map_src_to_dst_norm(img_size, coeffs, raw["rx"], raw["ry"])
    _, ul_l = map_src_to_dst_norm(img_size, coeffs, raw["lx"], raw["ly"] - raw["ul_dy"])
    _, ll_l = map_src_to_dst_norm(img_size, coeffs, raw["lx"], raw["ly"] + raw["ll_dy"])
    _, ul_r = map_src_to_dst_norm(img_size, coeffs, raw["rx"], raw["ry"] - raw["ul_dy"])
    _, ll_r = map_src_to_dst_norm(img_size, coeffs, raw["rx"], raw["ry"] + raw["ll_dy"])

    _, brow_y = map_src_to_dst_norm(img_size, coeffs, 0.5 * (raw["lx"] + raw["rx"]), raw["brow_y"])
    ntx, nty = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"], raw["nose_tip_y"])
    _, nby = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"], raw["nose_base_y"])
    mx, my = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"], raw["mouth_y"])
    ml_x, _ = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"] - raw["mouth_half_w"], raw["mouth_y"])
    mr_x, _ = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"] + raw["mouth_half_w"], raw["mouth_y"])
    _, m_ul = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"], raw["mouth_y"] - raw["upper_lip_h"])
    _, m_ll = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"], raw["mouth_y"] + raw["lower_lip_h"])
    _, chin_y = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"], raw["chin_y"])
    _, crown_y = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"], raw["crown_y"])
    jl_x, _ = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"] - raw["jaw_half_w"], raw["mouth_y"])
    jr_x, _ = map_src_to_dst_norm(img_size, coeffs, raw["mouth_x"] + raw["jaw_half_w"], raw["mouth_y"])

    ipd_x = rx - lx
    eye_hw = 0.235 * ipd_x
    iris_r = 0.086 * ipd_x
    mouth_hw = 0.5 * abs(mr_x - ml_x)
    jaw_hw = 0.5 * abs(jr_x - jl_x)

    return {
        "left_eye": {
            "center": [round(lx, 4), round(ly, 4)],
            "inner": [round(lx + eye_hw, 4), round(ly + 0.0025, 4)],
            "outer": [round(lx - eye_hw, 4), round(ly + 0.0015, 4)],
            "upper_lid": round(ul_l, 4),
            "lower_lid": round(ll_l, 4),
            "iris_r": round(iris_r, 4),
        },
        "right_eye": {
            "center": [round(rx, 4), round(ry, 4)],
            "inner": [round(rx - eye_hw, 4), round(ry + 0.0025, 4)],
            "outer": [round(rx + eye_hw, 4), round(ry + 0.0015, 4)],
            "upper_lid": round(ul_r, 4),
            "lower_lid": round(ll_r, 4),
            "iris_r": round(iris_r, 4),
        },
        "brows": {
            "y": round(brow_y, 4),
            "left_inner": [round(lx + 0.20 * ipd_x, 4), round(brow_y + 0.004, 4)],
            "left_arch": [round(lx - 0.05 * ipd_x, 4), round(brow_y - 0.005, 4)],
            "left_outer": [round(lx - 0.29 * ipd_x, 4), round(brow_y + 0.008, 4)],
            "right_inner": [round(rx - 0.20 * ipd_x, 4), round(brow_y + 0.004, 4)],
            "right_arch": [round(rx + 0.05 * ipd_x, 4), round(brow_y - 0.005, 4)],
            "right_outer": [round(rx + 0.29 * ipd_x, 4), round(brow_y + 0.008, 4)],
        },
        "nose": {
            "bridge": [round(0.5 * (lx + rx), 4), round(0.5 * (ly + ry) + 0.022, 4)],
            "tip": [round(ntx, 4), round(nty, 4)],
            "base_y": round(nby, 4),
            "half_w": round(0.24 * ipd_x, 4),
        },
        "mouth": {
            "center": [round(mx, 4), round(my, 4)],
            "half_w": round(mouth_hw, 4),
            "upper_lip_h": round(max(0.008, my - m_ul), 4),
            "lower_lip_h": round(max(0.010, m_ll - my), 4),
        },
        "head": {
            "crown_y": round(max(0.03, crown_y), 4),
            "chin_y": round(chin_y, 4),
            "head_half_w": round(jaw_hw * 1.16, 4),
            "jaw_half_w": round(jaw_hw, 4),
            "neck_y": round(min(0.85, chin_y + 0.085), 4),
        },
    }


def composite_slate_portrait_onto_office(slate_img: Image.Image, raw: dict, office_bg: Image.Image) -> tuple[Image.Image, tuple]:
    """Composite `#1b2436` studio portrait (`female_76`) seamlessly into the GP consultation office."""
    coeffs = compute_affine_coeffs(slate_img.size, raw)
    aligned_fg = np.asarray(apply_affine(slate_img, coeffs)).astype(np.float32)
    bg = np.asarray(office_bg).astype(np.float32)

    dist = np.linalg.norm(aligned_fg - SLATE_BG[None, None, :], axis=2)
    alpha = np.clip((dist - 12.0) / 28.0, 0.0, 1.0)
    sw, sh = slate_img.size
    yy_o, xx_o = np.mgrid[0:H, 0:W]
    src_x = coeffs[0] * xx_o + coeffs[1] * yy_o + coeffs[2]
    src_y = coeffs[3] * xx_o + coeffs[4] * yy_o + coeffs[5]
    in_bounds = (src_x >= 4) & (src_x <= sw - 5) & (src_y >= 4) & (src_y <= sh - 5)
    alpha *= ndimage.gaussian_filter(in_bounds.astype(np.float32), sigma=3.0)

    solid_core = ndimage.binary_fill_holes((dist > 26.0) & in_bounds)
    core_eroded = ndimage.binary_erosion(solid_core, iterations=4)
    alpha = np.where(core_eroded, 1.0, alpha)
    alpha = ndimage.gaussian_filter(alpha, sigma=1.5)

    fringe = (alpha > 0.02) & (alpha < 0.96)
    fg_clean = aligned_fg.copy()
    for c_idx, bg_c in enumerate(SLATE_BG):
        fg_clean[:, :, c_idx] = np.where(
            fringe,
            np.clip((aligned_fg[:, :, c_idx] - (1.0 - alpha) * bg_c) / np.maximum(0.15, alpha), 0, 255),
            aligned_fg[:, :, c_idx],
        )

    xx = np.linspace(1.04, 0.96, W)[None, :, None]
    warm_tint = np.array([1.035, 1.005, 0.96])[None, None, :]
    fg_lit = np.clip(fg_clean * xx * warm_tint, 0, 255)

    shadow = ndimage.gaussian_filter(alpha, sigma=16.0)[:, :, None]
    bg_shaded = bg * (1.0 - 0.15 * shadow)

    comp = fg_lit * alpha[:, :, None] + bg_shaded * (1.0 - alpha[:, :, None])
    return Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8)), coeffs


def graft_talk_and_extract_oral_cavity(
    base_aligned: Image.Image, talk_src_img: Image.Image, coeffs: tuple, rig: dict
) -> tuple[Image.Image, Image.Image, dict]:
    """Align `v2_male_58_talk_open` to `base_aligned`, graft lower-face cleanly, and extract pure inner oral cavity."""
    talk_aligned = np.asarray(apply_affine(talk_src_img, coeffs)).astype(np.float32)
    base_arr = np.asarray(base_aligned).astype(np.float32)

    # Sub-pixel upper-face registration check on forehead + eyes + nose bridge
    y0, y1 = int(H * 0.22), int(H * 0.43)
    x0, x1 = int(W * 0.38), int(W * 0.62)
    ref_patch = base_arr[y0:y1, x0:x1].mean(axis=2)
    best_dx, best_dy, best_err = 0, 0, 1e18
    for dy in range(-5, 6):
        for dx in range(-5, 6):
            cand = talk_aligned[y0 + dy:y1 + dy, x0 + dx:x1 + dx].mean(axis=2)
            err = float(np.mean(np.abs(ref_patch - cand)))
            if err < best_err:
                best_err, best_dx, best_dy = err, dx, dy
    if best_dx != 0 or best_dy != 0:
        talk_aligned = np.roll(np.roll(talk_aligned, -best_dy, axis=0), -best_dx, axis=1)

    mcx, mcy = rig["mouth"]["center"]
    yy, xx = np.mgrid[0:H, 0:W]
    # Graft covers mouth, nasolabial folds, and dropping chin cleanly while keeping eyes/background 100% identical
    nx = (xx / W - mcx) / 0.115
    ny = (yy / H - (mcy + 0.025)) / 0.135
    r2 = nx * nx + ny * ny
    graft_mask = np.exp(-0.5 * (r2 ** 1.9)).astype(np.float32)
    ring = (r2 > 0.55) & (r2 < 1.25)
    for c in range(3):
        diff_mean = np.mean(base_arr[:, :, c][ring] - talk_aligned[:, :, c][ring])
        talk_aligned[:, :, c] = np.clip(talk_aligned[:, :, c] + diff_mean, 0, 255)

    grafted = base_arr * (1.0 - graft_mask[:, :, None]) + talk_aligned * graft_mask[:, :, None]
    grafted_img = Image.fromarray(np.clip(grafted, 0, 255).astype(np.uint8))

    # Build symmetric, anatomically clean oral-cavity atlas (`160x80`) from central dental enamel & oral interior
    # in `talk_src_img` (pure central incisor zone [0.500..0.521] so zero outer lip skin leaks into corners):
    sw, sh = talk_src_img.size
    enamel_core = np.asarray(
        talk_src_img.crop((int(0.506 * sw), int(0.499 * sh), int(0.522 * sw), int(0.508 * sh))).resize((80, 32), Image.Resampling.LANCZOS)
    ).astype(np.float32)
    # Mirror central dental texture symmetrically across left/right arch & flip incisal edge downward
    enamel_sym = np.concatenate([enamel_core[:, ::-1, :], enamel_core], axis=1)[::-1, :, :]
    upper_teeth = np.clip(enamel_sym * np.array([1.06, 1.05, 1.02])[None, None, :], 0, 245)

    cavity_core = np.asarray(
        talk_src_img.crop((int(0.497 * sw), int(0.484 * sh), int(0.520 * sw), int(0.498 * sh))).resize((80, 56), Image.Resampling.LANCZOS)
    ).astype(np.float32)
    cavity_strip = np.concatenate([cavity_core[:, ::-1, :], cavity_core], axis=1)

    yy_a, xx_a = np.mgrid[0:80, 0:160]
    nx_a = (xx_a - 79.5) / 79.5  # [-1..1]
    ny_a = yy_a / 79.0           # [0..1]

    # Natural upper dental arch: central incisors slightly longer, lateral/canines curve gently upward
    tooth_edge = 0.34 - 0.11 * (nx_a ** 2)
    in_teeth = 1.0 / (1.0 + np.exp((ny_a - tooth_edge) / 0.030))
    # Subtle interproximal vertical grooves between central, lateral, and canine teeth
    grooves = (
        np.exp(-((nx_a - 0.0) / 0.022) ** 2) * 0.16
        + np.exp(-((np.abs(nx_a) - 0.24) / 0.022) ** 2) * 0.15
        + np.exp(-((np.abs(nx_a) - 0.46) / 0.024) ** 2) * 0.16
    )
    # Dark buccal corridors on both left & right sides inside cheeks
    buccal = np.clip(1.0 - 0.92 * (np.abs(nx_a) ** 1.75), 0.04, 1.0)
    upper_lip_ao = 0.56 + 0.44 * np.clip(ny_a / 0.18, 0.0, 1.0)

    t_idx = np.clip((ny_a / np.maximum(0.05, tooth_edge) * 31.0).astype(int), 0, 31)
    teeth_layer = upper_teeth[t_idx, xx_a] * (1.0 - grooves[:, :, None]) * buccal[:, :, None] * upper_lip_ao[:, :, None]

    c_idx = np.clip(((ny_a - 0.22) / 0.78 * 55.0).astype(int), 0, 55)
    tongue_w = np.exp(-0.5 * (nx_a / 0.54) ** 2) * np.exp(-0.5 * ((ny_a - 0.72) / 0.24) ** 2)
    warm_tongue = np.array([112.0, 56.0, 56.0])[None, None, :]
    cavity_base = np.minimum(cavity_strip[c_idx, xx_a], 65.0) * 0.62
    cavity_layer = (cavity_base * (1.0 - 0.58 * tongue_w[:, :, None]) + warm_tongue * (0.58 * tongue_w[:, :, None])) * buccal[:, :, None]

    atlas = teeth_layer * in_teeth[:, :, None] + cavity_layer * (1.0 - in_teeth[:, :, None])
    oral_crop = Image.fromarray(np.clip(atlas, 0, 255).astype(np.uint8))

    # Compute exact output-space kinematics of `male_58_talk.webp` relative to `male_58.webp`
    _, upper_open_y = map_src_to_dst_norm(talk_src_img.size, coeffs, 0.5080, 0.4810)
    _, lower_open_y = map_src_to_dst_norm(talk_src_img.size, coeffs, 0.5080, 0.5130)
    _, chin_open_y = map_src_to_dst_norm(talk_src_img.size, coeffs, 0.5080, 0.5900)
    talk_meta = {
        "upper_lift": round(max(0.002, mcy - upper_open_y), 4),
        "lower_drop": round(max(0.010, lower_open_y - mcy), 4),
        "chin_drop": round(max(0.010, chin_open_y - rig["head"]["chin_y"]), 4),
    }
    return grafted_img, oral_crop, talk_meta


def draw_debug(img: Image.Image, rig: dict, label: str) -> Image.Image:
    dbg = img.copy()
    d = ImageDraw.Draw(dbg)
    w, h = dbg.size

    def pt(x: float, y: float, col: str = "#00ffcc", r: int = 4):
        d.ellipse((x * w - r, y * h - r, x * w + r, y * h + r), fill=col, outline="#000000")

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

    pt(*rig["nose"]["tip"], "#a55eea", 3)

    m = rig["mouth"]
    mcx, mcy = m["center"]
    mw = m["half_w"]
    d.line(((mcx - mw) * w, mcy * h, (mcx + mw) * w, mcy * h), fill="#ff4757", width=2)
    pt(mcx - mw, mcy, "#ff4757", 4)
    pt(mcx + mw, mcy, "#ff4757", 4)
    pt(mcx, mcy - m["upper_lip_h"], "#ff8787", 3)
    pt(mcx, mcy + m["lower_lip_h"], "#ff8787", 3)
    pt(mcx, rig["head"]["chin_y"], "#2ed573", 4)

    d.rectangle((8, 8, 245, 32), fill=(11, 16, 32))
    d.text((14, 13), label, fill="#ffffff")
    return dbg


def main() -> None:
    src_dir = Path(sys.argv[1])
    debug_out = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    manifest = {
        "width": W,
        "height": H,
        "aspect": "4:3",
        "office_bg_url": "/static/avatars/office_bg.webp",
        "mouth_interior_url": "/static/avatars/mouth_interior.webp",
        "portraits": {},
    }

    m58_src = find_latest(src_dir, "v2_male_58_base") or find_latest(src_dir, "male_58")
    m58_img = Image.open(m58_src).convert("RGB")
    m58_raw = CALIBRATED_RAW["male_58"]
    m58_coeffs = compute_affine_coeffs(m58_img.size, m58_raw)
    m58_aligned = apply_affine(m58_img, m58_coeffs)

    bg_src = find_latest(src_dir, "v2_office_bg")
    office_bg_aligned = apply_affine(Image.open(bg_src).convert("RGB"), m58_coeffs) if bg_src else m58_aligned
    office_bg_aligned.save(OUT_DIR / "office_bg.webp", format="WEBP", quality=88, method=6)

    thumbs = []

    for key in PORTRAIT_KEYS:
        v2_src = find_latest(src_dir, f"v2_{key}_base")
        raw_cal = CALIBRATED_RAW.get(key)

        if key == "male_58":
            src_img = m58_img
            coeffs = m58_coeffs
            aligned = m58_aligned
            raw = m58_raw
        elif v2_src is not None:
            src_img = Image.open(v2_src).convert("RGB")
            raw = raw_cal or detect_features_fallback(np.asarray(src_img))
            coeffs = compute_affine_coeffs(src_img.size, raw)
            aligned = apply_affine(src_img, coeffs)
        else:
            v1_src = find_latest(src_dir, key)
            src_img = Image.open(v1_src).convert("RGB")
            raw = raw_cal or detect_features_fallback(np.asarray(src_img))
            aligned, coeffs = composite_slate_portrait_onto_office(src_img, raw, office_bg_aligned)

        rig = build_rig_from_raw(src_img.size, coeffs, raw)

        webp_path = OUT_DIR / f"{key}.webp"
        aligned.save(webp_path, format="WEBP", quality=90, method=6)

        entry = {
            "url": f"/static/avatars/{key}.webp",
            "gender": "female" if key.startswith("female") else "male",
            "anchor_age": int(key.split("_")[1]),
            "landmarks": rig,
        }

        if key == "male_58":
            talk_src = find_latest(src_dir, "v2_male_58_talk_open")
            if talk_src:
                talk_src_img = Image.open(talk_src).convert("RGB")
                talk_img, oral_crop, talk_meta = graft_talk_and_extract_oral_cavity(aligned, talk_src_img, coeffs, rig)
                talk_path = OUT_DIR / "male_58_talk.webp"
                talk_img.save(talk_path, format="WEBP", quality=90, method=6)
                oral_crop.save(OUT_DIR / "mouth_interior.webp", format="WEBP", quality=92, method=6)
                entry["talk_url"] = "/static/avatars/male_58_talk.webp"
                entry["talk_meta"] = talk_meta
                thumbs.append(draw_debug(talk_img, rig, "male_58_talk (blendshape)"))

        manifest["portraits"][key] = entry
        thumbs.append(draw_debug(aligned, rig, key))
        print(
            f"Built {webp_path.name} ({webp_path.stat().st_size // 1024} KB) "
            f"eyes=({rig['left_eye']['center'][0]:.3f},{rig['right_eye']['center'][0]:.3f}) "
            f"y={rig['left_eye']['center'][1]:.3f} mouth_y={rig['mouth']['center'][1]:.3f}"
        )

    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_DIR / 'manifest.json'}")

    if debug_out:
        debug_out.parent.mkdir(parents=True, exist_ok=True)
        tw, th = 448, 336
        cols = 4
        rows = (len(thumbs) + cols - 1) // cols
        sheet = Image.new("RGB", (tw * cols, th * rows), (11, 16, 32))
        for i, t in enumerate(thumbs):
            r, c = divmod(i, cols)
            sheet.paste(t.resize((tw, th), Image.Resampling.LANCZOS), (c * tw, r * th))
        sheet.save(debug_out, format="JPEG", quality=92)
        print(f"Wrote verification sheet: {debug_out}")


if __name__ == "__main__":
    main()
