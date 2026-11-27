"""Compare free OCR engines on PHONE-STYLE photos, using ONLY the 40 VALIDATION photos (no test photos).

For each engine:
  * word recall   : share of the typed ingredient-list words found in the OCR text
  * allergen recall: of the allergens the checker really FINDS in the TYPED text, how many get a warning from the
                     PHOTO (full pipeline, from_photo=True). Typed texts that the checker cannot read as an ingredient
                     list are skipped: their "CAUTION for everything" is not a real allergen (first version of this
                     script counted them, which unfairly favoured the worst OCR engine).
  * found in text : warnings where the allergen was really found in the photo text (not only the
                     "could not read the photo" safety rule)
  * false SAFE    : of the times the photo result is SAFE for an allergen, how often the typed text disagrees
  * seconds per photo (after the engine is loaded)

Run:     .venv/bin/python scripts/4_photos/compare_ocr_engines.py
Output:  reports/ocr_engine_comparison.csv
"""
import os
import re
import time

os.environ["OMP_THREAD_LIMIT"] = "2"

import duckdb
import pandas as pd

from label_checker.allergens import CORE_KEYS, core_allergens
from label_checker.data import ROOT
from label_checker.ocr import load_image
from label_checker.ocr_engines import ENGINES
from label_checker.parser import normalise
from label_checker.pipeline import analyse_text

P = ROOT / "data" / "raw" / "photos_val"
keys, profile = list(CORE_KEYS), list(core_allergens().values())
man = pd.read_csv(P / "manifest.csv", dtype=str).merge(
    duckdb.sql(f"SELECT text_group, ingredients_text FROM read_parquet('{ROOT / 'data/processed/clean.parquet'}')").df(),
    on="text_group")
images = [load_image((P / f).read_bytes()) for f in man.file]
W = lambda t: set(re.findall(r"[a-z]{3,}", normalise(t)))
typed = [analyse_text(t, profile) for t in man.ingredients_text]

rows = []
for name, fn in ENGINES.items():
    fn(images[0])                                  # load the engine once (not timed)
    t0 = time.time()
    texts = []
    for i, img in enumerate(images):
        texts.append(fn(img))
    secs = (time.time() - t0) / len(images)
    recall = [len(W(t) & W(o)) / max(len(W(t)), 1) for t, o in zip(man.ingredients_text, texts)]
    tp = fn_ = safe = false_safe = found = 0
    for tv, o in zip(typed, texts):
        if tv.notes or all(v.reasons[0].startswith("No ingredients") for v in tv.verdicts.values()):
            continue                               # typed text is not a usable reference
        pv = analyse_text(o, profile, from_photo=True)
        for k in keys:
            truth, ph = tv.verdicts[k].status != "SAFE", pv.verdicts[k].status
            tp += truth and ph != "SAFE"; fn_ += truth and ph == "SAFE"
            found += truth and ph != "SAFE" and not pv.verdicts[k].reasons[0].startswith("Not checked reliably")
            safe += ph == "SAFE"; false_safe += truth and ph == "SAFE"
    rows.append({"engine": name, "photos": len(images), "mean word recall": round(sum(recall) / len(recall), 3),
                 "allergen recall vs typed": round(tp / max(tp + fn_, 1), 3), "found in text": found, "missed": fn_,
                 "SAFE answers": safe, "false SAFE %": round(100 * false_safe / max(safe, 1), 1),
                 "seconds/photo": round(secs, 1)})
    print(rows[-1], flush=True)
out = pd.DataFrame(rows)
# The PHONE reader (Tesseract.js in the browser) is measured by scripts/7_features/phone_ocr_batch.py with the same
# definitions; its current setting ('baseline', page mode 6) is added here so the comparison is in one table.
phone = ROOT / "reports" / "phone_ocr_tuning.csv"
if phone.exists():
    ph = pd.read_csv(phone)
    ph = ph[ph.setting == "baseline"].rename(columns={"setting": "engine"}).assign(engine="tesseract.js (phone)")
    out = pd.concat([out, ph[out.columns.intersection(ph.columns)]], ignore_index=True)
out.to_csv(ROOT / "reports" / "ocr_engine_comparison.csv", index=False)
print("\n" + out.to_string(index=False))
