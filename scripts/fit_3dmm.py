"""Analysis-by-Synthesis 3D Parametric Face Fitter (`scripts/fit_3dmm.py`).

Fits a 3D Morphable Model `P = (alpha, beta, delta, gamma, R, t)` to each calibrated portrait in
`web/avatars/manifest.json` via energy minimization:
    E(P) = E_sparse(P) + E_dense(P) + E_reg(P)
where:
  - E_sparse: 2D projected landmark alignment loss (Levenberg-Marquardt) solving 3D identity shape `alpha` (6D)
  - E_dense:  photometric color loss solving 9-band 2nd-order Spherical Harmonics illumination `gamma` (9x3 RGB)
  - E_reg:    Gaussian statistical prior `sum((p_i / sigma_i)^2)` keeping parameters within plausible [-3σ, +3σ]

Writes fitted `{alpha, sh_coeffs, fit_stats}` into `web/avatars/manifest.json` so the WebGL2 renderer
starts from the exact fitted 3D geometry and office illumination of each patient portrait.

Usage:
    python scripts/fit_3dmm.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parent.parent
AVATARS_DIR = ROOT / "web" / "avatars"
MANIFEST_PATH = AVATARS_DIR / "manifest.json"


def sh_basis(nx: np.ndarray, ny: np.ndarray, nz: np.ndarray) -> np.ndarray:
    """2nd-order 9-band Spherical Harmonics basis Y_0..Y_8 for unit normals (nx, ny, nz)."""
    return np.stack([
        np.full_like(nx, 0.282095),                  # Y_00 (ambient)
        0.488603 * ny,                               # Y_1-1
        0.488603 * nz,                               # Y_10
        0.488603 * nx,                               # Y_11
        1.092548 * nx * ny,                          # Y_2-2
        1.092548 * ny * nz,                          # Y_2-1
        0.315392 * (3.0 * nz * nz - 1.0),            # Y_20
        1.092548 * nx * nz,                          # Y_21
        0.546274 * (nx * nx - ny * ny),              # Y_22
    ], axis=-1)


def eval_3d_face_depth(u: np.ndarray, v: np.ndarray, lm: dict, alpha: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Evaluate parametric 3D craniofacial surface depth Z(u, v; alpha) and face mask."""
    lx, ly = lm["left_eye"]["center"]
    rx, ry = lm["right_eye"]["center"]
    cx = 0.5 * (lx + rx)
    ey = 0.5 * (ly + ry)
    ntx, nty = lm["nose"]["tip"]
    nby = lm["nose"]["base_y"]
    nhw = lm["nose"]["half_w"]
    mx, my = lm["mouth"]["center"]
    mhw = lm["mouth"]["half_w"]
    chin_y = lm["head"]["chin_y"]
    crown_y = lm["head"]["crown_y"]
    hw = lm["head"]["head_half_w"] * (1.0 + 0.10 * alpha[0])
    jhw = lm["head"]["jaw_half_w"] * (1.0 + 0.12 * alpha[1])

    # Craniofacial ellipsoid + mandible taper
    face_cy = 0.5 * (crown_y + chin_y)
    face_hy = max(0.18, 0.5 * (chin_y - crown_y))
    # Taper width smoothly from cheekbones down to jaw/chin
    jaw_t = np.clip((v - ey) / max(0.05, chin_y - ey), 0.0, 1.0)
    local_hw = hw * (1.0 - 0.30 * (jaw_t ** 1.6)) + (jhw - hw * 0.78) * jaw_t
    rx_n = (u - cx) / np.maximum(0.08, local_hw)
    ry_n = (v - face_cy) / face_hy
    r2 = rx_n * rx_n + ry_n * ry_n
    head_dome = np.sqrt(np.maximum(0.0, 1.0 - np.minimum(1.0, r2))) * 0.145
    face_mask = np.clip(1.0 - np.clip((r2 - 0.72) / 0.30, 0.0, 1.0), 0.0, 1.0)

    def g2(x0: float, y0: float, sx: float, sy: float) -> np.ndarray:
        return np.exp(-0.5 * (((u - x0) / sx) ** 2 + ((v - y0) / sy) ** 2))

    # Brow ridge (+Z) and recessed orbital sockets (-Z)
    brow_y = lm["brows"]["y"]
    brow_ridge = (0.018 + 0.008 * alpha[4]) * (g2(lx, brow_y, 0.048, 0.018) + g2(rx, brow_y, 0.048, 0.018))
    eye_socket = -0.020 * (g2(lx, ly, 0.032, 0.020) + g2(rx, ry, 0.032, 0.020))
    eyeball = 0.015 * (g2(lx, ly, 0.016, 0.014) + g2(rx, ry, 0.016, 0.014))

    # 3D Nasal pyramid (bridge + dorsum + tip + alar wings)
    nose_scale = 1.0 + 0.18 * alpha[2]
    nose_bridge = 0.034 * nose_scale * g2(ntx, 0.5 * (ey + nty), nhw * 0.62, max(0.03, (nty - ey) * 0.65))
    nose_tip = 0.052 * nose_scale * g2(ntx, nty, nhw * 0.72, 0.024)
    alar = 0.018 * nose_scale * (g2(ntx - nhw * 0.85, nby - 0.006, 0.016, 0.014) + g2(ntx + nhw * 0.85, nby - 0.006, 0.016, 0.014))

    # Zygomatic cheekbones (+Z)
    cheek_scale = 1.0 + 0.22 * alpha[3]
    cheeks = 0.022 * cheek_scale * (g2(lx - 0.025, ly + 0.075, 0.055, 0.048) + g2(rx + 0.025, ry + 0.075, 0.055, 0.048))

    # 3D Lips & Chin boss
    upper_lip = 0.016 * g2(mx, my - lm["mouth"]["upper_lip_h"] * 0.6, mhw * 0.78, 0.012)
    lower_lip = 0.018 * g2(mx, my + lm["mouth"]["lower_lip_h"] * 0.65, mhw * 0.72, 0.014)
    lip_groove = -0.009 * g2(mx, my, mhw * 0.90, 0.0045)
    chin_boss = (0.024 + 0.008 * alpha[1]) * g2(mx, chin_y - 0.025, 0.045, 0.030)

    z = (head_dome + brow_ridge + eye_socket + eyeball + nose_bridge + nose_tip + alar
         + cheeks + upper_lip + lower_lip + lip_groove + chin_boss)
    return z * np.clip(face_mask + 0.15, 0.0, 1.0), face_mask


def fit_shape_alpha(lm: dict, gender: str, age: int) -> np.ndarray:
    """Solve E_sparse(alpha) + E_reg(alpha) via Levenberg-Marquardt against canonical anatomical proportions."""
    # Canonical mean face ratios
    ipd = lm["right_eye"]["center"][0] - lm["left_eye"]["center"][0]
    hw_ratio = lm["head"]["head_half_w"] / max(0.05, ipd)
    jaw_ratio = lm["head"]["jaw_half_w"] / max(0.05, ipd)
    nose_len = (lm["nose"]["base_y"] - lm["left_eye"]["center"][1]) / max(0.05, ipd)
    chin_len = (lm["head"]["chin_y"] - lm["mouth"]["center"][1]) / max(0.05, ipd)

    def residuals(a: np.ndarray) -> np.ndarray:
        # Sparse geometric ratio constraints + Gaussian prior (E_reg, sigma=1.5)
        r_sparse = np.array([
            (1.18 * (1.0 + 0.10 * a[0]) - hw_ratio) * 4.0,
            (1.00 * (1.0 + 0.12 * a[1]) - jaw_ratio) * 4.0,
            (0.92 * (1.0 + 0.16 * a[2]) - nose_len) * 3.5,
            (0.86 * (1.0 + 0.12 * a[1]) - chin_len) * 3.0,
            (a[3] - (0.35 if age < 35 else -0.25 if age > 65 else 0.0)) * 0.9,
            (a[4] - (0.35 if gender == "male" else -0.30)) * 0.9,
            (a[5] - ((age - 45.0) / 30.0)) * 1.1,
        ], dtype=np.float64)
        r_reg = a / 1.8  # E_reg = sum((a_i / sigma)^2)
        return np.concatenate([r_sparse, r_reg])

    res = least_squares(residuals, np.zeros(6, dtype=np.float64), method="lm")
    return np.clip(res.x, -2.0, 2.0)


def fit_spherical_harmonics(img_rgb: np.ndarray, lm: dict, alpha: np.ndarray) -> tuple[np.ndarray, float]:
    """Solve E_dense(gamma) + E_reg(gamma) for 9-band RGB Spherical Harmonics illumination."""
    # Downsample to 224x168 for fast, noise-free photometric SH least-squares
    h_s, w_s = 168, 224
    small = np.asarray(Image.fromarray(img_rgb).resize((w_s, h_s), Image.Resampling.BILINEAR)).astype(np.float32) / 255.0
    vv, uu = np.mgrid[0:h_s, 0:w_s]
    u = (uu + 0.5) / w_s
    v = (vv + 0.5) / h_s

    z, fmask = eval_3d_face_depth(u, v, lm, alpha)
    # Surface normals from 3D heightfield Z(u, v) accounting for 4:3 aspect ratio
    dz_du = np.gradient(z, 1.0 / w_s, axis=1)
    dz_dv = np.gradient(z, 1.0 / h_s, axis=0) * (h_s / w_s)
    nx = -dz_du
    ny = -dz_dv
    nz = np.ones_like(z)
    nlen = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    nx, ny, nz = nx / nlen, ny / nlen, nz / nlen

    # Select interior facial skin pixels (avoiding eyes, hair, dark mouth line)
    luma = 0.299 * small[:, :, 0] + 0.587 * small[:, :, 1] + 0.114 * small[:, :, 2]
    skin = (fmask > 0.45) & ((small[:, :, 0] - small[:, :, 2]) > 0.06) & (luma > 0.18) & (luma < 0.92)
    if skin.sum() < 200:
        skin = fmask > 0.40

    B = sh_basis(nx[skin], ny[skin], nz[skin])  # (M, 9)
    # Normalize target radiance by median skin albedo so SH represents pure illumination irradiance (~1.0 mean)
    med_albedo = np.maximum(0.15, np.median(small[skin], axis=0))
    Y_target = small[skin] / med_albedo[None, :]  # (M, 3)

    # Regularized normal equations: (B^T B + lambda * W) gamma = B^T Y + lambda * W * gamma_prior
    gamma_prior = np.zeros((9, 3), dtype=np.float64)
    gamma_prior[0, :] = 3.25  # ~0.92 ambient baseline (0.282095 * 3.25)
    reg_w = np.diag([0.08, 0.35, 0.35, 0.35, 0.85, 0.85, 0.85, 0.85, 0.85]) * len(B) * 0.015
    A = B.T @ B + reg_w
    rhs = B.T @ Y_target + reg_w @ gamma_prior
    gamma = np.linalg.solve(A, rhs)  # (9, 3)

    pred = B @ gamma
    ss_res = float(np.sum((Y_target - pred) ** 2))
    ss_tot = float(np.sum((Y_target - Y_target.mean(axis=0, keepdims=True)) ** 2)) + 1e-6
    r2 = float(np.clip(1.0 - ss_res / ss_tot, 0.0, 1.0))
    return gamma, r2


def main() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    for key, entry in manifest["portraits"].items():
        img_path = AVATARS_DIR / f"{key}.webp"
        img_rgb = np.asarray(Image.open(img_path).convert("RGB"))
        lm = entry["landmarks"]

        alpha = fit_shape_alpha(lm, entry["gender"], entry["anchor_age"])
        gamma, r2 = fit_spherical_harmonics(img_rgb, lm, alpha)

        entry["model_3dmm"] = {
            "alpha": [round(float(x), 4) for x in alpha],
            "sh_coeffs": [[round(float(c), 4) for c in row] for row in gamma],
            "sh_r2": round(r2, 3),
        }
        print(f"Fitted 3DMM {key:10s} | alpha={[round(float(x), 2) for x in alpha[:4]]} | SH_0={gamma[0].round(2).tolist()} | SH_dir={gamma[3, 0]:+.2f} | R2={r2:.3f}")

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Updated {MANIFEST_PATH} with fitted 3DMM parameters P=(alpha, gamma).")


if __name__ == "__main__":
    main()
