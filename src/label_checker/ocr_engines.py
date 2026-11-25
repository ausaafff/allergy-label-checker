"""Other free OCR engines, compared with Tesseract for phone photos. All run locally, in memory.

  * "tesseract"   : the classic engine (made for scanned pages).
  * "rapidocr"    : RapidOCR = PaddleOCR deep-learning models run with onnxruntime (~16 MB, any computer).
  * "apple_vision": the OCR built into macOS (same family as the iPhone's "Live Text"); Mac only.

The deep-learning engines return separate text BOXES; `_boxes_to_text` puts them back into lines,
top to bottom and left to right, so the parser sees normal reading order.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from PIL import Image

from .ocr import _resize, ocr_image


def _boxes_to_text(boxes: list[tuple[float, float, float, str]]) -> str:
    """boxes: (top_y, bottom_y, left_x, text) in pixels (y grows downwards). Returns lines of text."""
    if not boxes:
        return ""
    boxes = sorted(boxes, key=lambda b: (b[0] + b[1]) / 2)
    heights = [b[1] - b[0] for b in boxes]
    tol = max(np.median(heights) * 0.5, 1.0)
    lines, current, current_mid = [], [boxes[0]], (boxes[0][0] + boxes[0][1]) / 2
    for b in boxes[1:]:
        mid = (b[0] + b[1]) / 2
        if abs(mid - current_mid) <= tol:
            current.append(b)
        else:
            lines.append(current)
            current, current_mid = [b], mid
    lines.append(current)
    return "\n".join(" ".join(t for *_, t in sorted(line, key=lambda b: b[2])) for line in lines)


@lru_cache(maxsize=1)
def _rapid():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR()


def ocr_rapid(img: Image.Image) -> str:
    img = _resize(img.convert("RGB"))
    result, _ = _rapid()(np.asarray(img))
    boxes = []
    for points, text, score in result or []:
        ys = [p[1] for p in points]
        xs = [p[0] for p in points]
        boxes.append((min(ys), max(ys), min(xs), text))
    return _boxes_to_text(boxes)


def ocr_apple(img: Image.Image) -> str:
    from ocrmac import ocrmac
    img = img.convert("RGB")
    w, h = img.size
    res = ocrmac.OCR(img, recognition_level="accurate", language_preference=["en-US"]).recognize()
    boxes = []
    for text, conf, (x, y, bw, bh) in res:          # normalised, origin bottom-left
        top = (1 - y - bh) * h
        boxes.append((top, top + bh * h, x * w, text))
    return _boxes_to_text(boxes)


ENGINES = {
    "tesseract": lambda img: ocr_image(img),
    "rapidocr": ocr_rapid,
    "apple_vision": ocr_apple,
}
