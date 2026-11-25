"""Phase 4, step 4: the full pipeline on the 200 TEST photos (committed to git BEFORE its first run).

Design fixed in advance: OCR (soft_gray, psm 6) -> line-model extraction -> rules + ML + whole-text scan.
The "without ..." rows only help understand each part; they were NOT used to choose the design.

Answer keys:
  1. Reference-set photos (AI-checked labels): did the user get a warning for everything the label mentions
     (contains / may contain / unsure)? And: AVOID for "contains"?
  2. All photos: compared with what the same pipeline says on Open Food Facts' TYPED ingredient text
     ("how much do we lose by reading a photo instead of typed text?").

Run:     .venv/bin/python scripts/4_photos/evaluate_photos.py
Output:  reports/phase4_photo_results.csv, reports/phase4_photo_failures.md, data/processed/photo_ocr.parquet
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor

os.environ["OMP_THREAD_LIMIT"] = "1"

import duckdb
import pandas as pd

from label_checker.allergens import CORE_KEYS, core_allergens
from label_checker.data import ROOT
from label_checker.evaluate import score
from label_checker.matcher import AVOID, SAFE
from label_checker.ocr import load_image, ocr_image
from label_checker.pipeline import analyse_text

keys = list(CORE_KEYS)
profile = list(core_allergens().values())
P = ROOT / "data" / "raw" / "photos"
man = pd.read_csv(P / "manifest.csv", dtype=str)
man["photo_lang"] = man.url.str.extract(r"ingredients_([a-z]{2})")[0]
typed = duckdb.sql(f"SELECT text_group, ingredients_text FROM read_parquet('{ROOT / 'data/processed/clean.parquet'}')").df()
man = man.merge(typed, on="text_group", how="left")

# ---- OCR every photo once (in parallel) ----
t0 = time.time()
with ThreadPoolExecutor(max_workers=6) as pool:
    man["ocr_text"] = list(pool.map(lambda f: ocr_image(load_image((P / f).read_bytes())), man.file))
print(f"OCR on {len(man)} photos: {time.time() - t0:.0f}s")
man[["code", "text_group", "file", "photo_lang", "ocr_text"]].to_parquet(ROOT / "data/processed/photo_ocr.parquet")

configs = {"full pipeline": {}, "without ML": {"use_ml": False},
           "without whole-text scan": {"use_whole_text": False},
           "without list extraction": {"use_extraction": False}}


def statuses(texts, kw):
    rows = []
    for t in texts:
        a = analyse_text(t, profile, **kw)
        rows.append({k: a.verdicts[k].status for k in keys})
    return pd.DataFrame(rows)


photo = {name: statuses(man.ocr_text, kw) for name, kw in configs.items()}
typed_full = statuses(man.ingredients_text, {})
results = []

# ---- 1. reference photos vs AI-checked labels ----
lab = pd.read_csv(ROOT / "reference/labels.csv", dtype=str).fillna("")
key = pd.read_csv(ROOT / "reference/key.csv", dtype=str).fillna("")
lab = lab.merge(key, on="id")
lab = lab[(lab.repeat_of == "") & (lab.not_ingredients == "")]
ref_idx = man.index[man.text_group.isin(lab.text_group)]
L = lab.set_index("text_group").loc[man.loc[ref_idx, "text_group"]]
S = lambda s: set(filter(None, s.split(";")))
truth_any = pd.DataFrame({k: [k in S(c) | S(m) | S(u) for c, m, u in zip(L.contains, L.may_contain, L.unsure)] for k in keys})
truth_contains = pd.DataFrame({k: [k in S(c) for c in L.contains] for k in keys})
for subset, mask in [("reference photos (all)", slice(None)),
                     ("reference photos (English photo)", (man.loc[ref_idx, "photo_lang"] == "en").to_numpy())]:
    for name, st in list(photo.items()) + [("TYPED text (for comparison)", typed_full)]:
        st_ref = st.loc[ref_idx].reset_index(drop=True)
        for question, truth, pred in [("any warning, everything the label mentions", truth_any, st_ref != SAFE),
                                      ("AVOID for 'contains'", truth_contains, st_ref == AVOID)]:
            s = score(truth[mask].reset_index(drop=True), pred[mask].reset_index(drop=True), keys).iloc[-1]
            results.append({"photos": subset, "n_photos": int(pd.Series(mask).sum()) if not isinstance(mask, slice) else len(ref_idx),
                            "question": question, "system": name, "n_true": int(s.n_true), "recall": s.recall,
                            "precision": s.precision, "missed": int(s.fn), "false alarms": int(s.fp)})

# ---- 2. all photos vs the same pipeline on typed text ----
truth_typed = typed_full != SAFE
for subset, mask in [("all 200 photos", slice(None)), ("English photos", (man.photo_lang == "en").to_numpy()),
                     ("India photos", (man.source == "random-india").to_numpy())]:
    for name, st in photo.items():
        s = score(truth_typed[mask].reset_index(drop=True), (st != SAFE)[mask].reset_index(drop=True), keys).iloc[-1]
        results.append({"photos": subset, "n_photos": len(man) if isinstance(mask, slice) else int(mask.sum()),
                        "question": "warning from photo when TYPED text gives one", "system": name,
                        "n_true": int(s.n_true), "recall": s.recall, "precision": s.precision,
                        "missed": int(s.fn), "false alarms": int(s.fp)})
out = pd.DataFrame(results)
out.to_csv(ROOT / "reports" / "phase4_photo_results.csv", index=False)
pd.set_option("display.width", 250)
print(out.to_string(index=False))

# ---- failures: typed text gives a warning, photo says SAFE (full pipeline) ----
full = photo["full pipeline"]
lines = ["# Phase 4: photos where the TYPED text gives a warning but the PHOTO says SAFE (full pipeline)\n"]
for i in man.index:
    missed = [k for k in keys if truth_typed.loc[i, k] and full.loc[i, k] == SAFE]
    if missed:
        letters = sum(c.isalpha() for c in man.ocr_text[i])
        lines.append(f"## {man.file[i]} (photo language: {man.photo_lang[i]}, letters read: {letters}) missed: {', '.join(missed)}")
        lines.append(f"- typed: {' '.join(str(man.ingredients_text[i]).split())[:250]}")
        lines.append(f"- OCR:   {' '.join(man.ocr_text[i].split())[:250]}\n")
(ROOT / "reports" / "phase4_photo_failures.md").write_text("\n".join(lines) + "\n")
n_missed_photos = sum(1 for line in lines if line.startswith("## "))
print(f"\nPhotos with at least one miss: {n_missed_photos}  -> reports/phase4_photo_failures.md")
