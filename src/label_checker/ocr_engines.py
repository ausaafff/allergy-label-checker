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


def _lines_of(boxes):
    """Group boxes into lines (similar vertical middle), top to bottom, each line left to right."""
    boxes = sorted(boxes, key=lambda b: (b[0] + b[1]) / 2)
    tol = max(np.median([b[1] - b[0] for b in boxes]) * 0.5, 1.0)
    lines, current, mid = [], [boxes[0]], (boxes[0][0] + boxes[0][1]) / 2
    for b in boxes[1:]:
        m = (b[0] + b[1]) / 2
        if abs(m - mid) <= tol:
            current.append(b)
        else:
            lines.append(current)
            current, mid = [b], m
    lines.append(current)
    return "\n".join(" ".join(b[4] for b in sorted(line, key=lambda b: b[2])) for line in lines)


def _boxes_to_text(boxes: list[tuple[float, float, float, float, str]]) -> str:
    """boxes: (top, bottom, left, right, text) in pixels (y grows downwards).

    Labels often have COLUMNS side by side (ingredients next to an advert or a nutrition table). Joining boxes
    only by height glued two columns into one line ("Thai drinks or post-workout snack" on the student's photo).
    So boxes are first grouped into columns (boxes that overlap horizontally), columns are read left to right,
    and columns are separated by a blank line."""
    if not boxes:
        return ""
    columns: list[list] = []          # each: [left, right, [boxes]]
    for b in sorted(boxes, key=lambda b: b[0]):
        width = max(b[3] - b[2], 1.0)
        best = None
        for col in columns:
            overlap = min(b[3], col[1]) - max(b[2], col[0])
            if overlap > 0.3 * min(width, col[1] - col[0]):
                best = col
                break
        if best is None:
            columns.append([b[2], b[3], [b]])
        else:
            best[0], best[1] = min(best[0], b[2]), max(best[1], b[3])
            best[2].append(b)
    # Columns can grow until they overlap (a stray scrap of text started its own column on the student's
    # protein-bar photo and split the first ingredient line off). Merge overlapping columns until none overlap.
    merged = True
    while merged:
        merged = False
        for a in range(len(columns)):
            for b in range(a + 1, len(columns)):
                ca, cb = columns[a], columns[b]
                overlap = min(ca[1], cb[1]) - max(ca[0], cb[0])
                if overlap > 0.3 * min(ca[1] - ca[0], cb[1] - cb[0]):
                    columns[a] = [min(ca[0], cb[0]), max(ca[1], cb[1]), ca[2] + cb[2]]
                    del columns[b]
                    merged = True
                    break
            if merged:
                break
    columns.sort(key=lambda c: c[0])
    return "\n\n".join(_lines_of(c[2]) for c in columns)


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
        boxes.append((min(ys), max(ys), min(xs), max(xs), text))
    return _boxes_to_text(boxes)


def ocr_apple(img: Image.Image) -> str:
    from ocrmac import ocrmac
    img = img.convert("RGB")
    w, h = img.size
    res = ocrmac.OCR(img, recognition_level="accurate", language_preference=["en-US"]).recognize()
    boxes = []
    for text, conf, (x, y, bw, bh) in res:          # normalised, origin bottom-left
        top = (1 - y - bh) * h
        boxes.append((top, top + bh * h, x * w, (x + bw) * w, text))
    return _boxes_to_text(boxes)


ENGINES = {
    "tesseract": lambda img: ocr_image(img),
    "rapidocr": ocr_rapid,
    "apple_vision": ocr_apple,
}
