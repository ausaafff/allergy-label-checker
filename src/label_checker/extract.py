"""Find the ingredient list inside OCR text (which also has nutrition tables, addresses, dates...).

Two methods:
  A. rules : start after an "Ingredients:" marker, stop at the next section ("Nutrition", "Store", ...).
  B. model : a line classifier (TF-IDF + Logistic Regression) that decides for every line
             "is this part of the ingredient list?", looking at the line and its neighbours.
Both then ADD the allergy statements that follow the list ("May contain ...", "Contains: ...", "Made in a
factory ..."), because the training data (Open Food Facts ingredient-detection) leaves those out on purpose
and our app needs them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp

from .parser import CONTAINS_RE, MAY_CONTAIN_RE

# "Ingredients" in English, plus forms damaged by OCR ("lngredients", "INGREDlENTS", "ngredients").
START_RE = re.compile(r"(?i)\b(?:[il1|]?ngr[eé]d[il1|][eé]nt[s5]?|ingred\w*|contents)\s*[:;.\-]?\s*")
STOP_RE = re.compile(
    r"(?i)\b(?:nutrition(?:al)?(?:\s+(?:facts|information|info|declaration|values))?|typical\s+values|"
    r"per\s+100\s?g|energy\b|amount\s+per\s+serving|serving\s+size|"
    r"stor(?:e|age)(?:\s+(?:in|at|instructions))?|keep\s+(?:refrigerated|frozen|in)|best\s+before|use\s+by|"
    r"once\s+opened|manufactured\s+(?:by|for)|distributed\s+by|packed\s+by|produced\s+by|imported\s+by|"
    r"marketed\s+by|net\s+(?:wt|weight|contents)|directions|preparation|instructions|customer\s+(?:care|service)|"
    r"serving\s+(?:suggestion|idea|tip)s?|recipe|how\s+to\s+(?:use|prepare|serve)|"
    r"www\.|https?:|batch|lot\s*no|mfd|mrp|fssai|lic\.?\s*no|e-?mail)\b")
MAX_LIST_CHARS = 2500


def find_marker(text: str, start: int = 0, end: int | None = None):
    """Find an "Ingredients" heading, also when OCR damaged it ("INEREDIENTS", "lngredents", "Ingred1ents"):
    any word within 2 letter-edits of "ingredients"/"ingredient". Returns (start, end_after_colon) or None."""
    from .matcher import _edit_distance
    end = len(text) if end is None else end
    m = START_RE.search(text, start, end)
    if m:
        return m.start(), m.end()
    for w in re.finditer(r"[A-Za-z0-9|]{8,14}", text[start:end]):
        word = w.group().lower().translate(str.maketrans("01|5", "olls"))
        if min(_edit_distance(word, "ingredients", 2), _edit_distance(word, "ingredient", 2)) <= 2:
            after = re.match(r"\s*[:;.\-]?\s*", text[start + w.end():])
            return start + w.start(), start + w.end() + (after.end() if after else 0)
    return None


@dataclass
class Extraction:
    text: str               # the ingredient list (+ following allergy statements)
    method: str             # "rules", "model", or "whole text" (fallback)
    span: tuple[int, int]   # where the list itself is in the OCR text (start, end); (0, len) for whole text


def _add_allergy_statements(text: str, end: int) -> int:
    """Extend the end of the list to include allergy statements that come right after it."""
    window = text[end:end + 400]
    last = 0
    for m in list(MAY_CONTAIN_RE.finditer(window.lower())) + list(CONTAINS_RE.finditer(window.lower())):
        stop = re.search(r"[.\n](?!\d)", window[m.end():])
        last = max(last, m.end() + (stop.end() if stop else len(window) - m.end()))
    for m in re.finditer(r"(?i)allerg(?:y|en|ens)\s*(?:advice|information|info|warning)?\s*:?", window):
        stop = re.search(r"[.\n](?!\d)", window[m.end():])
        last = max(last, m.end() + (stop.end() if stop else len(window) - m.end()))
    return end + last


# ------------------------------------------------------------------ A. rules
def extract_rules(text: str) -> Extraction | None:
    m = find_marker(text)
    if not m:
        return None
    start = m[1]
    stop = STOP_RE.search(text, start + 3)
    end = stop.start() if stop else len(text)
    blank = re.search(r"\n\s*\n", text[start + 3:])      # a blank line = end of this text block / column
    if blank:
        end = min(end, start + 3 + blank.start())
    end = min(end, start + MAX_LIST_CHARS)
    full_end = _add_allergy_statements(text, end)
    body = text[start:full_end].strip()
    return Extraction(body, "rules", (start, end)) if len(body) >= 3 else None


# ------------------------------------------------------------------ B. line classifier
def _lines(text: str) -> list[tuple[int, int]]:
    spans, pos = [], 0
    for part in text.split("\n"):
        spans.append((pos, pos + len(part)))
        pos += len(part) + 1
    return spans


def line_features(text: str):
    """For each line: its text, its neighbours' text, and a few simple numbers."""
    spans = _lines(text)
    lines = [text[s:e] for s, e in spans]
    seen_marker = False
    cur, ctx, num = [], [], []
    for i, ln in enumerate(lines):
        prev_ = lines[i - 1] if i > 0 else ""
        next_ = lines[i + 1] if i + 1 < len(lines) else ""
        marker_here = bool(START_RE.search(ln))
        cur.append(ln.lower())
        ctx.append((prev_ + " || " + next_).lower())
        n = max(len(ln), 1)
        num.append([i / max(len(lines) - 1, 1), min(len(ln), 200) / 200, ln.count(",") / n * 10,
                    sum(c.isdigit() for c in ln) / n, float(marker_here), float(seen_marker),
                    float(bool(STOP_RE.search(ln)))])
        seen_marker = seen_marker or marker_here
    return spans, cur, ctx, np.array(num, dtype=np.float32)


class LineModel:
    def __init__(self, vec_line, vec_ctx, clf, threshold=0.5):
        self.vec_line, self.vec_ctx, self.clf, self.threshold = vec_line, vec_ctx, clf, threshold

    def matrix(self, cur, ctx, num):
        return sp.hstack([self.vec_line.transform(cur), self.vec_ctx.transform(ctx), sp.csr_matrix(num)]).tocsr()

    def predict_lines(self, text: str):
        spans, cur, ctx, num = line_features(text)
        p = self.clf.predict_proba(self.matrix(cur, ctx, num))[:, 1]
        return spans, p


def extract_model(text: str, model: LineModel) -> Extraction | None:
    spans, p = model.predict_lines(text)
    pos = p >= model.threshold
    # blocks of positive lines (a single negative line inside a block is allowed)
    blocks, i = [], 0
    while i < len(spans):
        if pos[i]:
            j = i
            while j + 1 < len(spans) and (pos[j + 1] or (j + 2 < len(spans) and pos[j + 2])):
                j += 1
            blocks.append((i, j, p[i:j + 1].sum()))
            i = j + 1
        else:
            i += 1
    if not blocks:
        return None
    i, j, _ = max(blocks, key=lambda b: b[2])          # the block the model is most confident about
    # The model is sometimes unsure about the heading line itself ("INEREDIENTS: ROASTED PEANUTS, ..."):
    # if the line just above the block has an (OCR-damaged) "Ingredients" heading, start from that heading.
    # (look up to 3 lines up, skipping blank lines between OCR columns)
    for back in range(1, 4):
        k = i - back
        if k < 0:
            break
        if find_marker(text, spans[k][0], spans[k][1]):
            i = k
            break
    start, end = spans[i][0], spans[j][1]
    m = find_marker(text, start, min(end, start + 60))
    if m:                                              # drop an "Ingredients:" prefix inside the block
        start = m[1]
    full_end = _add_allergy_statements(text, end)
    return Extraction(text[start:full_end].strip(), "model", (start, end))


def extract(text: str, model: LineModel | None = None) -> Extraction:
    """Best available method; if nothing is found, fall back to the WHOLE text (safe: never fewer warnings)."""
    for found in ((extract_model(text, model) if model else None), extract_rules(text)):
        if found and len(found.text) >= 3:
            return found
    return Extraction(text, "whole text", (0, len(text)))
