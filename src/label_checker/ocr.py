"""Photo -> text. Everything happens IN MEMORY (rule 2: users' photos are never saved).

Steps:
  1. open the image from bytes and apply the camera's rotation info (EXIF),
  2. clean it up (one of several recipes below),
  3. run Tesseract OCR (the free program that reads text in images).
"""
from __future__ import annotations

import io

import numpy as np
import pytesseract
from PIL import Image, ImageFilter, ImageOps

MIN_WIDTH, MAX_SIDE = 1600, 3200   # enlarge small photos, shrink huge ones (Tesseract likes text ~20-40 px tall)


def load_image(data: bytes) -> Image.Image:
    img = Image.open(io.BytesIO(data))
    img = ImageOps.exif_transpose(img)     # phone photos store "rotate me" in EXIF
    return img.convert("RGB")


def _resize(img: Image.Image) -> Image.Image:
    w, h = img.size
    scale = 1.0
    if w < MIN_WIDTH:
        scale = MIN_WIDTH / w
    if max(w, h) * scale > MAX_SIDE:
        scale = MAX_SIDE / max(w, h)
    if abs(scale - 1.0) > 0.05:
        img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
    return img


def _gray(img: Image.Image) -> Image.Image:
    g = ImageOps.grayscale(_resize(img))
    g = ImageOps.autocontrast(g, cutoff=1)            # stretch contrast (ignore the 1% darkest/brightest pixels)
    return g.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=3))


def _maybe_invert(g: Image.Image) -> Image.Image:
    """White text on a dark background -> flip it, because Tesseract reads dark-on-light best."""
    return ImageOps.invert(g) if np.median(np.asarray(g)) < 110 else g


def _otsu(g: Image.Image) -> Image.Image:
    """Turn every pixel pure black or white, picking the cut-off automatically (Otsu's method)."""
    a = np.asarray(g)
    hist = np.bincount(a.ravel(), minlength=256).astype(float)
    total, sum_all = a.size, np.dot(np.arange(256), hist)
    best, cut, w0, sum0 = -1.0, 128, 0.0, 0.0
    for t in range(256):
        w0 += hist[t]
        if w0 == 0 or w0 == total:
            continue
        sum0 += t * hist[t]
        m0, m1 = sum0 / w0, (sum_all - sum0) / (total - w0)
        between = w0 * (total - w0) * (m0 - m1) ** 2
        if between > best:
            best, cut = between, t
    return Image.fromarray(np.where(a > cut, 255, 0).astype(np.uint8))


def _soft_gray(img: Image.Image) -> Image.Image:
    """Grey + contrast, NO sharpening (sharpening also sharpens paper/wood texture behind the letters)."""
    return ImageOps.autocontrast(ImageOps.grayscale(_resize(img)), cutoff=1)


PREPROCESS = {
    "raw": lambda img: img,
    "gray": _gray,
    "gray_invert": lambda img: _maybe_invert(_gray(img)),
    "black_white": lambda img: _otsu(_maybe_invert(_gray(img))),
    "soft_gray": lambda img: _maybe_invert(_soft_gray(img)),
    # smooth away speckles/texture first (median filter keeps letter edges), then pure black/white
    "denoise_bw": lambda img: _otsu(_maybe_invert(_soft_gray(img).filter(ImageFilter.MedianFilter(5)))),
}

# Recipes tried by read_best(). NOTE: on the 40 validation photos read_best was 11x slower and NOT better
# than the single default (soft_gray, psm 6), so the app uses the default. Kept for experiments.
BEST_OF = [("soft_gray", 6), ("denoise_bw", 6), ("denoise_bw", 3), ("gray_invert", 11)]


def _food_word_score(text: str, vocab: dict[str, int]) -> int:
    """How many words in the text are common in TRAIN ingredient lists (seen in >= 50 lists)."""
    import re
    return sum(1 for w in re.findall(r"[a-z]{3,}", text.lower()) if vocab.get(w, 0) >= 50)


def read_best(img: Image.Image, vocab: dict[str, int], options=None) -> tuple[str, str]:
    """Try several clean-up recipes; return (text, 'recipe/psm') with the most real food words.
    Needs no answer key, so it works the same on a user's photo."""
    best = ("", "none", -1)
    for recipe, psm in options or BEST_OF:
        text = ocr_image(img, recipe, psm)
        s = _food_word_score(text, vocab)
        if s > best[2]:
            best = (text, f"{recipe}/psm{psm}", s)
    return best[0], best[1]


def ocr_image(img: Image.Image, recipe: str = "soft_gray", psm: int = 6) -> str:
    """psm = Tesseract 'page segmentation mode': 3 = find text blocks automatically, 6 = one block of text,
    11 = sparse text (find as much text as possible, in no particular order)."""
    cleaned = PREPROCESS[recipe](img)
    return pytesseract.image_to_string(cleaned, lang="eng", config=f"--psm {psm}")


READABLE_FOOD_WORDS = 15   # chosen on the 40 VALIDATION photos (scripts in Phase 5 step notes)


def default_engine() -> str:
    """Apple Vision on a Mac (best on the 40 validation photos: allergen recall 84.6% vs Tesseract 71.2%),
    Tesseract everywhere else."""
    import os
    import platform
    forced = os.environ.get("LABEL_CHECKER_OCR")          # "tesseract" (cloud with Tesseract) or "none" (Vercel: phone reads)
    if forced:
        return forced
    if platform.system() == "Darwin":
        try:
            import ocrmac  # noqa: F401
            return "apple_vision"
        except ImportError:
            pass
    return "tesseract"


def read_photo(data: bytes, recipe: str = "soft_gray", psm: int = 6, vocab: dict | None = None,
               engine: str = "auto") -> str:
    """Bytes of a photo -> OCR text. We never save it (pytesseract uses a temp file, deleted right after).
    If the first reading has few real food words, the photo may be sideways or upside down
    (found on the student's own photo IMG_9654): try 90/270/180 degrees and keep the best reading."""
    if vocab is None:
        from .matcher import _word_counts
        vocab = _word_counts()
    img = load_image(data)
    if engine == "auto":
        engine = default_engine()
    if engine == "tesseract":
        run = lambda im: ocr_image(im, recipe, psm)
        # quick reading for choosing the angle: grey + contrast, WITHOUT the usual enlarging step
        quick = lambda im: pytesseract.image_to_string(ImageOps.autocontrast(ImageOps.grayscale(im), cutoff=1),
                                                      lang="eng", config=f"--psm {psm}")
    else:
        from .ocr_engines import ENGINES
        run = quick = ENGINES[engine]
    best_text = run(img)
    best_score = _food_word_score(best_text, vocab)
    if best_score < READABLE_FOOD_WORDS and vocab:
        # Choose the angle on a SMALL copy (fast), then read the full photo only once at that angle.
        # (Reading the full photo 3 more times took ~3.5 minutes on the free cloud server's tiny CPU.)
        small = img.copy()
        small.thumbnail((1200, 1200))
        upright_small = _food_word_score(quick(small), vocab)
        best_angle, best_small = 0, upright_small
        for angle in (90, 270, 180):
            score = _food_word_score(quick(small.rotate(angle, expand=True)), vocab)
            if score > best_small:
                best_angle, best_small = angle, score
        if best_angle:
            text = run(img.rotate(best_angle, expand=True))
            if _food_word_score(text, vocab) > best_score:
                best_text = text
    return best_text
