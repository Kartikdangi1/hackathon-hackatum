"""Generate photoreal source photos (front, left, right) for Avaturn 3D head reconstruction.

AI-generated people only (no real likeness). Run in the container:
    docker exec vip python scripts/gen_portraits.py [id ...]
Output: web/avatars3d/photos/<id>_{front,left,right}.png  (~$0.05 per image, gpt-image-1 medium)
"""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parents[1] / "web" / "avatars3d" / "photos"
MODEL = os.environ.get("IMAGE_MODEL", "gpt-image-1.5")
API = "https://api.openai.com/v1/images"
STYLE = ("Photorealistic passport-style smartphone selfie photo, natural skin texture with pores, "
         "neutral relaxed expression, mouth closed, eyes open looking at camera, even soft daylight, "
         "no shadows on face, plain light grey wall background, head and shoulders, no glasses, "
         "no hat, hair away from face, no makeup filter, sharp focus, 85mm.")
PEOPLE = {
    "thomas_58": "A 58-year-old German man, short greying brown hair with a slightly receding hairline, "
                 "light stubble, mild forehead lines and crow's feet, slightly tired eyes, average build, plain navy polo shirt.",
    "female_45": "A 45-year-old woman of Turkish-German heritage, shoulder-length dark brown hair tied back, "
                 "faint smile lines, light olive skin, plain grey cardigan over a white top.",
    "female_34": "A 34-year-old Italian woman, primary school teacher, wavy dark brown hair tied back in a low ponytail, "
                 "warm brown eyes, light olive skin, a few freckles, friendly but slightly tired look, plain mustard-yellow knit jumper.",
    "female_76": "A 76-year-old white German woman, short soft white hair, natural deep wrinkles, age spots, "
                 "thin lips, kind but worried eyes, plain lilac blouse.",
}
TURN = {"left": "Same person, same clothes, same lighting and background, head turned about 40 degrees to their left "
                "(showing their right cheek and ear), eyes still open, neutral expression. Identical identity.",
        "right": "Same person, same clothes, same lighting and background, head turned about 40 degrees to their right "
                 "(showing their left cheek and ear), eyes still open, neutral expression. Identical identity."}


def _save(b64: str, path: Path) -> None:
    path.write_bytes(base64.b64decode(b64))
    print("saved", path.name)


def main(ids: list[str]) -> None:
    key = os.environ["OPENAI_API_KEY"]
    h = {"Authorization": f"Bearer {key}"}
    OUT.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=180) as c:
        for pid in ids:
            front = OUT / f"{pid}_front.png"
            if not front.exists():
                r = c.post(f"{API}/generations", headers=h, json={
                    "model": MODEL, "prompt": f"{PEOPLE[pid]} {STYLE}",
                    "size": "1024x1024", "quality": "medium", "n": 1})
                r.raise_for_status()
                _save(r.json()["data"][0]["b64_json"], front)
            for side, prompt in TURN.items():
                out = OUT / f"{pid}_{side}.png"
                if out.exists():
                    continue
                r = c.post(f"{API}/edits", headers=h,
                           data={"model": MODEL, "prompt": prompt, "size": "1024x1024",
                                 "quality": "medium", "input_fidelity": "high"},
                           files={"image[]": (front.name, front.read_bytes(), "image/png")})
                r.raise_for_status()
                _save(r.json()["data"][0]["b64_json"], out)


if __name__ == "__main__":
    main(sys.argv[1:] or list(PEOPLE))
