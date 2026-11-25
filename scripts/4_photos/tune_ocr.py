"""Phase 4, step 2: choose the image clean-up recipe and Tesseract mode, using ONLY the 40 VALIDATION photos.

"BEST-OF" tries the recipes in ocr.BEST_OF and keeps the text with the most common food words
(no answer key needed, so it works on a user's photo too).

Score = "word recall": share of the words (3+ letters) in Open Food Facts' typed ingredient list that also
appear in the OCR text. (The typed list is itself not perfect, but it is the best reference we have.)
Only photos tagged as English ingredient photos are scored.

Run:     .venv/bin/python scripts/4_photos/tune_ocr.py
Output:  reports/phase4_ocr_tuning.csv
"""
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

os.environ["OMP_THREAD_LIMIT"] = "1"          # one CPU thread per Tesseract run; we run several in parallel

import duckdb
import pandas as pd

from label_checker.data import ROOT
from label_checker.matcher import _word_counts
from label_checker.ocr import BEST_OF, load_image, ocr_image, read_best
from label_checker.parser import normalise

PHOTOS = ROOT / "data" / "raw" / "photos_val"
man = pd.read_csv(PHOTOS / "manifest.csv", dtype=str)
man = man[man.url.str.contains("ingredients_en")].reset_index(drop=True)
texts = duckdb.sql(f"SELECT text_group, ingredients_text FROM read_parquet('{ROOT / 'data/processed/clean.parquet'}')").df()
man = man.merge(texts, on="text_group")
print(f"{len(man)} English validation photos")

words = lambda t: set(re.findall(r"[a-z]{3,}", normalise(t)))


def word_recall(typed, ocr):
    w = words(typed)
    return len(w & words(ocr)) / len(w) if w else float("nan")


images = {r.file: load_image((PHOTOS / r.file).read_bytes()) for r in man.itertuples()}
settings = [("raw", 3), ("gray_invert", 6), ("gray_invert", 11), ("soft_gray", 6), ("denoise_bw", 6),
            ("denoise_bw", 3), ("BEST-OF", 0)]
vocab = _word_counts()
rows = []
for recipe, psm in settings:
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=6) as pool:
        if recipe == "BEST-OF":
            outs = list(pool.map(lambda f: read_best(images[f], vocab)[0], man.file))
        else:
            outs = list(pool.map(lambda f: ocr_image(images[f], recipe, psm), man.file))
    rec = [word_recall(t, o) for t, o in zip(man.ingredients_text, outs)]
    s = pd.Series(rec)
    rows.append({"recipe": recipe, "psm": psm, "mean_word_recall": round(s.mean(), 3),
                 "median": round(s.median(), 3), "photos_below_50%": int((s < 0.5).sum()),
                 "seconds_per_photo": round((time.time() - t0) * 6 / len(man), 1)})
    print(rows[-1], flush=True)
out = pd.DataFrame(rows).sort_values("mean_word_recall", ascending=False)
out.to_csv(ROOT / "reports" / "phase4_ocr_tuning.csv", index=False)
print("\n" + out.to_string(index=False))
