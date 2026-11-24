"""Simulated OCR damage, to test (and train) robustness before we have real photos (Phase 4).

Real OCR (software reading text from a photo) makes typical mistakes:
  * look-alike letters:   rn <-> m, cl -> d, l/i/I -> 1, O -> 0, e -> c, h -> b, u -> v, S -> 5
  * dropped or doubled letters, swapped neighbouring letters
  * missing spaces (words glued together) or extra spaces (a word broken in two)
This is SIMULATED damage: useful, but not the same as real photos. Phase 4 measures real OCR.
"""
from __future__ import annotations

import random

_LOOKALIKE = [("rn", "m"), ("m", "rn"), ("cl", "d"), ("l", "1"), ("i", "l"), ("l", "i"), ("o", "0"),
              ("e", "c"), ("h", "b"), ("u", "v"), ("s", "5"), ("a", "o"), ("n", "h"), ("t", "f"), ("g", "q")]


def add_ocr_noise(text: str, rate: float, rng: random.Random) -> str:
    """Damage roughly `rate` of the characters (e.g. rate=0.05 -> about 5 in 100)."""
    if not text or rate <= 0:
        return text
    out, i = [], 0
    while i < len(text):
        if rng.random() >= rate:
            out.append(text[i])
            i += 1
            continue
        kind = rng.random()
        two = text[i:i + 2].lower()
        if kind < 0.45:                                   # look-alike letters
            options = [(a, b) for a, b in _LOOKALIKE if text[i:i + len(a)].lower() == a]
            if options:
                a, b = rng.choice(options)
                out.append(b)
                i += len(a)
                continue
            out.append(text[i]); i += 1
        elif kind < 0.60:                                 # dropped letter
            i += 1
        elif kind < 0.70:                                 # doubled letter
            out.append(text[i] * 2); i += 1
        elif kind < 0.80 and len(two) == 2:               # swapped neighbours
            out.append(text[i + 1] + text[i]); i += 2
        elif kind < 0.90 and text[i] == " ":              # missing space (words glued)
            i += 1
        else:                                             # extra space (word broken)
            out.append(text[i] + " "); i += 1
    return "".join(out)
