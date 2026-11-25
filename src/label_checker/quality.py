"""Photo-quality checks, run BEFORE reading, so the app can say *why* a photo may be read badly.

  sharpness : how strong the edges are (variance of the Laplacian: sharp letters -> big value, blur -> small)
  brightness: average grey level (0 = black, 255 = white)
  glare     : share of pixels that are pure white (light reflected off shiny plastic)
  short side: the photo's smaller side in pixels (very small images cannot be read)
Measured on a copy shrunk to 1000 px (long side), so the numbers do not depend on the camera.
The cut-offs below were chosen on the 40 VALIDATION photos (scripts/4_photos/tune_quality.py).
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageOps

# Chosen on the 40 VALIDATION photos (scripts/4_photos/tune_quality.py). They are TIPS, not safety rules: on the
# validation photos many badly read photos looked fine (other language / other pack version).
MIN_SHORT_SIDE = 400      # px      flagged photos: 62% of words read vs 77% for the rest
MIN_SHARPNESS = 10.0      # no truly blurry validation photo existed; sharp ones blurred on purpose failed below ~10
MIN_BRIGHTNESS = 80.0     # flagged photos: 40% of words read vs 78%
MAX_GLARE = 0.05          # 5% pure white; only 1 validation photo (35% read): weak evidence


def photo_metrics(img: Image.Image) -> dict:
    w, h = img.size
    g = ImageOps.grayscale(img)
    scale = 1000 / max(w, h)
    if scale < 1:
        g = g.resize((max(1, int(w * scale)), max(1, int(h * scale))))
    a = np.asarray(g, dtype=np.float32)
    lap = (-4 * a[1:-1, 1:-1] + a[:-2, 1:-1] + a[2:, 1:-1] + a[1:-1, :-2] + a[1:-1, 2:])
    return {"short_side": min(w, h), "sharpness": float(lap.var()), "brightness": float(a.mean()),
            "glare": float((a >= 250).mean())}


def photo_warnings(m: dict) -> list[str]:
    out = []
    if m["short_side"] < MIN_SHORT_SIDE:
        out.append("The image is very small (low resolution). Use the camera instead of a screenshot or web image.")
    if m["sharpness"] < MIN_SHARPNESS:
        out.append("The photo looks blurry. Hold the phone still and tap the screen to focus on the text.")
    if m["brightness"] < MIN_BRIGHTNESS:
        out.append("The photo is too dark. Move to better light.")
    if m["glare"] > MAX_GLARE:
        out.append("Possible glare or a very bright white area. If light reflects on the pack, tilt it or move "
                   "away from direct light.")
    return out
