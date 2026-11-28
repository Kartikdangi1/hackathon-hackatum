"""Bake photo -> rig face textures for the "photo scan" patients (offline, run once).

Transfers a frontal portrait (web/avatars3d/photos/<id>_front.png) onto the head UV texture of an
ARKit rig, so the runtime only swaps the head's albedo map; blendshapes, lip-sync, eyes and teeth stay
the rig's own (the texture rides the mesh).

Pipeline per patient:
  1. Parse the rig GLB (head + eyeball meshes, head albedo).
  2. Software-rasterise a frontal orthographic render of the rig (z-buffer) and, in UV space, a
     "screen position" pass: for every texel, where it lands in that render and whether it is visible.
  3. MediaPipe Face Landmarker (478 pts, Apache-2.0, official Google model) on render and photo.
  4. Piecewise-affine (Delaunay) warp photo -> render, then render -> UV via the position pass.
  5. Lab mean/std colour transfer of the rig's remaining skin to the photo's skin, rig hair recoloured
     to the photo's hair colour, feathered blend at face border / hairline; eye openings and the mouth
     slit are masked out so the rig's 3D eyes and lips-interior stay clean.

Outputs: web/avatars3d/faces/<id>_albedo.png  (+ <id>.json with hair colour / debug stats)
Debug images go to /tmp/face_bake/.

Rerun inside the container (deps are bake-only, not in requirements.txt):
    docker exec vip pip install mediapipe opencv-contrib-python-headless scipy pillow
    # if cv2 fails with libxcb: pip uninstall -y opencv-contrib-python opencv-python, then
    # pip install --no-deps opencv-contrib-python-headless
    docker exec vip python scripts/bake_face_textures.py            # all patients
    docker exec vip python scripts/bake_face_textures.py thomas_58  # one
The landmark model is downloaded once to /tmp/mp/face_landmarker.task from storage.googleapis.com.
"""

from __future__ import annotations

import io
import json
import os
import struct
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from scipy.interpolate import LinearNDInterpolator
from scipy.spatial import Delaunay

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "avatars3d"
OUT = WEB / "faces"
DEBUG = Path("/tmp/face_bake")
MODEL = Path("/tmp/mp/face_landmarker.task")
MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"

PATIENTS = {
    "thomas_58": {"rig": "avatarsdk.glb", "head": "AvatarHead", "eyes": ("AvatarLeftEyeball", "AvatarRightEyeball")},
    "walter_58": {"rig": "avatarsdk.glb", "head": "AvatarHead", "eyes": ("AvatarLeftEyeball", "AvatarRightEyeball")},
    "male_26":   {"rig": "avatarsdk.glb", "head": "AvatarHead", "eyes": ("AvatarLeftEyeball", "AvatarRightEyeball")},
    "male_74":   {"rig": "avatarsdk.glb", "head": "AvatarHead", "eyes": ("AvatarLeftEyeball", "AvatarRightEyeball")},
    "female_29": {"rig": "avaturn.glb",   "head": "Head_Mesh",  "eyes": ("Eye_Mesh",)},
    "female_34": {"rig": "avaturn.glb",   "head": "Head_Mesh",  "eyes": ("Eye_Mesh",)},   # Sofia Romano
    "female_45": {"rig": "avaturn.glb",   "head": "Head_Mesh",  "eyes": ("Eye_Mesh",)},
    "female_76": {"rig": "avaturn.glb",   "head": "Head_Mesh",  "eyes": ("Eye_Mesh",)},
}

# MediaPipe 478-landmark topology loops
FACE_OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148,
             176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
EYE_A = [33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7]
EYE_B = [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249]
LIPS_INNER = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95]
CHEEKS_FOREHEAD = [50, 280, 117, 346, 101, 330, 151, 9, 108, 337, 69, 299, 205, 425]  # clean skin samples

R = 1024  # render size (matches the portraits)


# ------------------------------------------------------------------------------------------------
# GLB
# ------------------------------------------------------------------------------------------------

class GLB:
    def __init__(self, path: Path):
        b = path.read_bytes()
        jl = struct.unpack("<I", b[12:16])[0]
        self.j = json.loads(b[20:20 + jl])
        off = 20 + jl
        bl = struct.unpack("<I", b[off:off + 4])[0]
        self.bin = b[off + 8:off + 8 + bl]

    def view(self, idx):
        bv = self.j["bufferViews"][idx]
        o = bv.get("byteOffset", 0)
        return self.bin[o:o + bv["byteLength"]], bv.get("byteStride")

    def accessor(self, idx) -> np.ndarray:
        a = self.j["accessors"][idx]
        dt = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]]
        n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
        data, stride = self.view(a["bufferView"])
        item = np.dtype(dt).itemsize * n
        base = a.get("byteOffset", 0)
        if stride and stride != item:
            raw = np.frombuffer(data, np.uint8)
            rows = np.stack([raw[base + i * stride: base + i * stride + item] for i in range(a["count"])])
            arr = rows.view(dt).reshape(a["count"], n)
        else:
            arr = np.frombuffer(data, dt, count=a["count"] * n, offset=base).reshape(a["count"], n)
        return arr.astype(np.float32) if dt == np.float32 else arr

    def mesh(self, name):
        for m in self.j["meshes"]:
            if m["name"] == name:
                p = m["primitives"][0]
                pos = self.accessor(p["attributes"]["POSITION"])
                uv = self.accessor(p["attributes"]["TEXCOORD_0"])
                idx = self.accessor(p["indices"]).reshape(-1, 3).astype(np.int64)
                return pos, uv, idx, p.get("material")
        raise KeyError(name)

    def base_color(self, mat_idx) -> np.ndarray:
        tex = self.j["materials"][mat_idx]["pbrMetallicRoughness"]["baseColorTexture"]["index"]
        img = self.j["images"][self.j["textures"][tex]["source"]]
        data, _ = self.view(img["bufferView"])
        return np.array(Image.open(io.BytesIO(data)).convert("RGB"))


# ------------------------------------------------------------------------------------------------
# Software rasteriser (barycentric, per-triangle bounding boxes)
# ------------------------------------------------------------------------------------------------

def rasterize(xy, z, attrs, tris, W, H, zbuf=None, out=None, use_depth=True):
    """xy: (V,2) pixel coords, z: (V,) depth (bigger = nearer), attrs: (V,K). Returns (zbuf, out, hit)."""
    K = attrs.shape[1]
    if zbuf is None:
        zbuf = np.full((H, W), -np.inf, np.float32)
    if out is None:
        out = np.zeros((H, W, K), np.float32)
    hit = np.zeros((H, W), bool)
    for t in tris:
        p = xy[t]
        x0, y0 = np.floor(p.min(0)).astype(int)
        x1, y1 = np.ceil(p.max(0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, W - 1), min(y1, H - 1)
        if x1 < x0 or y1 < y0:
            continue
        (ax, ay), (bx, by), (cx, cy) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        w0 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / den
        w1 = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / den
        w2 = 1 - w0 - w1
        inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not inside.any():
            continue
        zz = w0 * z[t[0]] + w1 * z[t[1]] + w2 * z[t[2]]
        sub = zbuf[y0:y1 + 1, x0:x1 + 1]
        m = inside & (zz > sub) if use_depth else inside
        if not m.any():
            continue
        sub[m] = zz[m]
        a = attrs[t]
        val = w0[..., None] * a[0] + w1[..., None] * a[1] + w2[..., None] * a[2]
        out[y0:y1 + 1, x0:x1 + 1][m] = val[m]
        hit[y0:y1 + 1, x0:x1 + 1][m] = True
    return zbuf, out, hit


def vertex_normals(pos, tris):
    n = np.zeros_like(pos)
    fn = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])
    for k in range(3):
        np.add.at(n, tris[:, k], fn)
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


def sample(img, x, y):
    """Bilinear sample img (H,W,C) at float pixel coords arrays."""
    return cv2.remap(img.astype(np.float32), x.astype(np.float32), y.astype(np.float32),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


# ------------------------------------------------------------------------------------------------
# Landmarks
# ------------------------------------------------------------------------------------------------

_detector = None


def landmarks(rgb: np.ndarray) -> np.ndarray:
    global _detector
    import mediapipe as mp
    from mediapipe.tasks.python import vision
    from mediapipe.tasks.python.core.base_options import BaseOptions
    if _detector is None:
        if not MODEL.exists():
            MODEL.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(MODEL_URL, MODEL)
        _detector = vision.FaceLandmarker.create_from_options(
            vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(MODEL)), num_faces=1))
    res = _detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
    if not res.face_landmarks:
        raise RuntimeError("no face found")
    h, w = rgb.shape[:2]
    return np.array([[p.x * w, p.y * h] for p in res.face_landmarks[0]], np.float32)


# ------------------------------------------------------------------------------------------------
# Colour
# ------------------------------------------------------------------------------------------------

def to_lab(rgb):
    return cv2.cvtColor(np.clip(rgb, 0, 255).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)


def from_lab(lab):
    return cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2RGB).astype(np.float32)


def poly_mask(shape, pts, dilate=0, blur=0):
    m = np.zeros(shape, np.uint8)
    cv2.fillPoly(m, [np.round(pts).astype(np.int32)], 255)
    if dilate:
        m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * dilate + 1, 2 * dilate + 1)))
    m = m.astype(np.float32) / 255
    if blur:
        m = cv2.GaussianBlur(m, (0, 0), blur)
    return m


# ------------------------------------------------------------------------------------------------
# Bake
# ------------------------------------------------------------------------------------------------

def bake(pid: str):
    cfg = PATIENTS[pid]
    glb = GLB(WEB / cfg["rig"])
    pos, uv, tris, mat = glb.mesh(cfg["head"])
    tex = glb.base_color(mat).astype(np.float32)
    T = tex.shape[0]
    photo = np.array(Image.open(WEB / "photos" / f"{pid}_front.png").convert("RGB")).astype(np.float32)
    DEBUG.mkdir(parents=True, exist_ok=True)

    # Frame: eyes at the same place / scale as typical in the portraits
    eye_pts = np.concatenate([glb.mesh(n)[0] for n in cfg["eyes"]])
    mid_x = (pos[:, 0].min() + pos[:, 0].max()) / 2
    eL = eye_pts[eye_pts[:, 0] < mid_x].mean(0)
    eR = eye_pts[eye_pts[:, 0] >= mid_x].mean(0)
    iod = np.linalg.norm(eL - eR)
    emid = (eL + eR) / 2
    s = 200.0 / iod  # px per metre
    to_screen = lambda p: np.stack([(p[:, 0] - emid[0]) * s + R / 2, R * 0.42 - (p[:, 1] - emid[1]) * s], 1)

    # 1. Frontal render (rig head + eyeballs) for the landmark detector
    bg = np.full((R, R, 3), 200, np.float32)
    xy = to_screen(pos)
    zbuf, uvimg, hit = rasterize(xy, pos[:, 2], uv, tris, R, R)
    render = bg.copy()
    hu, hv = uvimg[..., 0] * T - 0.5, uvimg[..., 1] * T - 0.5
    render[hit] = sample(tex, hu, hv)[hit]
    for n in cfg["eyes"]:
        epos, euv, etri, emat = glb.mesh(n)
        etex = glb.base_color(emat).astype(np.float32)
        zbuf, euvimg, ehit = rasterize(to_screen(epos), epos[:, 2], euv, etri, R, R, zbuf=zbuf)
        es = sample(etex, euvimg[..., 0] * etex.shape[1] - 0.5, euvimg[..., 1] * etex.shape[0] - 0.5)
        render[ehit] = es[ehit]
        hit &= ~ehit
    Image.fromarray(render.astype(np.uint8)).save(DEBUG / f"{pid}_render.png")

    lr = landmarks(render.astype(np.uint8))
    lp = landmarks(photo.astype(np.uint8))

    # 2. Dense render -> photo map: Delaunay over landmarks + similarity-extrapolated anchor ring
    A, _ = cv2.estimateAffinePartial2D(lr, lp)
    c = lr[FACE_OVAL].mean(0)
    rad = np.linalg.norm(lr[FACE_OVAL] - c, axis=1).max()
    ring = np.concatenate([
        c + np.stack([np.cos(a), np.sin(a)], 1) * rad * k
        for k, a in [(1.35, np.linspace(0, 2 * np.pi, 24, endpoint=False)),
                     (2.2, np.linspace(0, 2 * np.pi, 24, endpoint=False))]])
    ring = np.concatenate([ring, [[0, 0], [R, 0], [0, R], [R, R]]]).astype(np.float32)
    src = np.concatenate([lr, ring])
    dst = np.concatenate([lp, ring @ A[:, :2].T + A[:, 2]])
    interp = LinearNDInterpolator(Delaunay(src), dst)

    # 3. UV-space pass: texel -> render position, depth, facing
    nrm = vertex_normals(pos, tris)
    attrs = np.concatenate([xy, pos[:, 2:3], nrm[:, 2:3]], 1)
    _, uvpass, uhit = rasterize(uv * T, np.zeros(len(pos), np.float32), attrs, tris, T, T, use_depth=False)
    sx, sy, sz, snz = (uvpass[..., k] for k in range(4))
    ix, iy = np.clip(sx.astype(int), 0, R - 1), np.clip(sy.astype(int), 0, R - 1)
    # Relax depth tolerance slightly (0.010) so recessed nostrils & eye corners stay covered cleanly.
    visible = uhit & (sz >= zbuf[iy, ix] - 0.010)

    mapped = interp(np.stack([sx.ravel(), sy.ravel()], 1)).reshape(T, T, 2)
    mapped = np.nan_to_num(mapped, nan=-1)
    photo_uv = sample(photo, mapped[..., 0], mapped[..., 1])

    # Photo background segmentation (flood-fill from corners) so wall pixels NEVER bleed onto temples/forehead.
    ph_h, ph_w = photo.shape[:2]
    ph_bg = np.median(np.concatenate([
        photo[:32, :32].reshape(-1, 3),
        photo[:32, -32:].reshape(-1, 3),
    ], 0), 0)
    bg_cand = (np.abs(photo - ph_bg).sum(2) < 62).astype(np.uint8)
    ff_mask = np.zeros((ph_h + 2, ph_w + 2), np.uint8)
    bg_flood = bg_cand.copy()
    for sx0, sy0 in ((0, 0), (ph_w - 1, 0), (0, ph_h - 1), (ph_w - 1, ph_h - 1)):
        if bg_flood[sy0, sx0] == 1:
            cv2.floodFill(bg_flood, ff_mask, (sx0, sy0), 2)
    bg_only = (bg_flood == 2).astype(np.uint8)
    bg_only = cv2.dilate(bg_only, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)))
    bg_soft = cv2.GaussianBlur(bg_only.astype(np.float32), (0, 0), 5.0)
    bg_uv = sample(bg_soft[..., None], mapped[..., 0], mapped[..., 1])
    bg_uv = bg_uv[..., 0] if bg_uv.ndim == 3 else bg_uv

    # 4. Masks (built in render space, sampled per texel)
    oval = lr[FACE_OVAL]
    up = (lr[10] - lr[152]) / np.linalg.norm(lr[10] - lr[152])
    top = oval[np.argsort(-(oval - c) @ up)[:14]]
    # Tight forehead extension (0.18*rad instead of 0.62*rad): covers forehead wrinkles without hitting hairline/wall.
    hair_cap = np.concatenate([oval, top + up * rad * 0.18])
    face_m = poly_mask((R, R), cv2.convexHull(hair_cap.astype(np.float32))[:, 0], blur=rad * 0.11)
    holes = np.maximum.reduce([
        poly_mask((R, R), lr[EYE_A], dilate=4, blur=2.5),
        poly_mask((R, R), lr[EYE_B], dilate=4, blur=2.5),
        poly_mask((R, R), lr[LIPS_INNER], dilate=2, blur=1.8),
    ])
    m_render = face_m * (1 - holes)
    m = sample(m_render[..., None], sx, sy)
    m = m[..., 0] if m.ndim == 3 else m
    facing = np.clip((snz - 0.02) / 0.28, 0, 1)
    mask = np.where(visible, m * facing * (1.0 - bg_uv), 0).astype(np.float32)
    mask = cv2.GaussianBlur(mask, (0, 0), T / 384)

    # 5. Colour: transfer rig skin -> photo skin (Lab mean/std) on the whole texture
    skin_r = np.zeros((R, R), np.float32)
    for i in CHEEKS_FOREHEAD:
        cv2.circle(skin_r, tuple(np.round(lr[i]).astype(int)), int(rad * 0.08), 1, -1)
    skin_t = sample(skin_r[..., None], sx, sy)
    skin_t = (skin_t[..., 0] if skin_t.ndim == 3 else skin_t) * visible > 0.5
    lab_rig, lab_ph = to_lab(tex), to_lab(photo_uv)
    mu_r, mu_p = lab_rig[skin_t].mean(0), lab_ph[skin_t].mean(0)
    rig_matched = from_lab(lab_rig - mu_r + mu_p)  # mean shift only: std scaling blows out hair edges
    skin_rgb_photo = photo_uv[skin_t].mean(0)

    # Rig's painted hair / beard: classify by distance from the rig's skin colour
    lum = lambda a: a[..., 0] * 0.3 + a[..., 1] * 0.59 + a[..., 2] * 0.11
    skin_rgb_rig = tex[skin_t].mean(0)
    dist = np.abs(tex - skin_rgb_rig).sum(2) / 255
    hairness = np.clip((dist - 0.16) / 0.16, 0, 1) * np.clip((lum(skin_rgb_rig) * 0.95 - lum(tex)) / (lum(skin_rgb_rig) * 0.25), 0, 1)
    eye_y = (lr[EYE_A].mean(0)[1] + lr[EYE_B].mean(0)[1]) / 2
    island = cv2.erode(uhit.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(np.float32)
    hair_zone = np.clip((lr[152][1] + 60 - sy) / 60, 0, 1)  # scalp / nape hair stops around chin height
    hairness = cv2.GaussianBlur((hairness * island * hair_zone).astype(np.float32), (0, 0), 2.5)
    below = np.clip((sy - (eye_y + 0.25 * 200)) / 40, 0, 1)  # 200 px = inter-ocular distance in the render
    beard = hairness * below * uhit * np.clip((snz + 0.5) / 0.25, 0, 1)  # chin/jaw underside, not the nape
    scalp = np.clip(hairness - beard, 0, 1)

    # Photo hair colour: 2-cluster k-means over the non-background upper head; hair = cluster farthest from skin
    head_r = np.zeros((R, R), bool)
    x_lo, x_hi = oval[:, 0].min() - rad * 0.25, oval[:, 0].max() + rad * 0.25
    head_r[int(max(0, lp[10][1] - rad * 1.2)):int(lp[10][1]), int(max(0, x_lo)):int(min(R, x_hi))] = True
    head_r[int(lp[10][1]):int(eye_y), int(max(0, x_lo)):int(min(R, x_hi))] = True
    head_r &= poly_mask((R, R), lp[FACE_OVAL]) < 0.5
    ph_bg = np.median(photo[:40, :40].reshape(-1, 3), 0)
    sel = head_r & (np.abs(photo - ph_bg).sum(2) > 45)
    hair_rgb = None
    if sel.sum() > 200:
        px = photo[sel].astype(np.float32)
        _, lab_k, cen = cv2.kmeans(px, 2, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1.0), 3, cv2.KMEANS_PP_CENTERS)
        k = int(np.argmax(np.abs(cen - skin_rgb_photo).sum(1)))
        hair_rgb = np.median(px[lab_k[:, 0] == k], 0)

    # De-beard the rig outside the photo (under the chin / jaw sides): photo skin with the rig's fine detail
    detail = lum(tex) / max(1.0, float(lum(skin_rgb_rig)))
    skin_fill = np.clip(skin_rgb_photo[None, None, :] * (0.9 + 0.1 * np.clip(detail, 0.5, 1.5))[..., None], 0, 255)
    rig_matched = rig_matched * (1 - beard[..., None]) + skin_fill * beard[..., None]
    if hair_rgb is not None:
        ref = float(np.median(lum(tex)[hairness > 0.6])) if (hairness > 0.6).any() else float(lum(tex).mean())
        hl = np.clip(lum(tex) / max(1.0, ref), 0.55, 1.35)
        hair_new = np.clip(hair_rgb[None, None, :] * hl[..., None], 0, 255)
        rig_matched = rig_matched * (1 - scalp[..., None]) + hair_new * scalp[..., None]

    out = rig_matched * (1 - mask[..., None]) + photo_uv * mask[..., None]
    OUT.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(OUT / f"{pid}_albedo.png", optimize=True)
    Image.fromarray((mask * 255).astype(np.uint8)).save(DEBUG / f"{pid}_mask.png")
    dbg = photo.copy().astype(np.uint8)
    for p in lp:
        cv2.circle(dbg, tuple(np.round(p).astype(int)), 2, (255, 0, 0), -1)
    Image.fromarray(dbg).save(DEBUG / f"{pid}_photo_lm.png")
    dbg = render.copy().astype(np.uint8)
    for p in lr:
        cv2.circle(dbg, tuple(np.round(p).astype(int)), 2, (255, 0, 0), -1)
    Image.fromarray(dbg).save(DEBUG / f"{pid}_render_lm.png")

    hair_grey = None
    if hair_rgb is not None:  # 0 = pigmented, 1 = white/grey (drives the runtime hair-grey uniform)
        sat = (hair_rgb.max() - hair_rgb.min()) / max(1, hair_rgb.max())
        hair_grey = float(np.clip((lum(hair_rgb) / 255 - 0.35) / 0.35, 0, 1) * np.clip(1 - sat * 2.5, 0, 1))
    meta = {"hair_rgb": None if hair_rgb is None else [round(float(v)) for v in hair_rgb], "hair_grey": hair_grey,
            "rig": cfg["rig"], "texture_size": T}
    (OUT / f"{pid}.json").write_text(json.dumps(meta, indent=2))
    print(pid, meta)


if __name__ == "__main__":
    for pid in (sys.argv[1:] or PATIENTS):
        bake(pid)
