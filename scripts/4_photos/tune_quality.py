"""Choose the photo-quality cut-offs on the 40 VALIDATION photos.

For every photo: quality measurements + how well it was read (word recall with the default OCR engine).
Then, for each check, how many photos it flags and how well those flagged photos were read.

Run:     .venv/bin/python scripts/4_photos/tune_quality.py
"""
import re

import duckdb
import pandas as pd

from label_checker.data import ROOT
from label_checker.ocr import load_image, read_photo
from label_checker.parser import normalise
from label_checker.quality import photo_metrics

P = ROOT / "data" / "raw" / "photos_val"
man = pd.read_csv(P / "manifest.csv", dtype=str).merge(
    duckdb.sql(f"SELECT text_group, ingredients_text FROM read_parquet('{ROOT / 'data/processed/clean.parquet'}')").df(),
    on="text_group")
W = lambda t: set(re.findall(r"[a-z]{3,}", normalise(t)))
rows = []
for r in man.itertuples():
    data = (P / r.file).read_bytes()
    m = photo_metrics(load_image(data))
    o = read_photo(data)
    rows.append({**m, "word_recall": len(W(r.ingredients_text) & W(o)) / max(len(W(r.ingredients_text)), 1)})
df = pd.DataFrame(rows)
pd.set_option("display.width", 200)
print(df.sort_values("sharpness").round(3).to_string(index=False))
print(f"\nall photos: mean word recall {df.word_recall.mean():.2f}")
for name, mask in [("short side < 400", df.short_side < 400), ("sharpness < 30", df.sharpness < 30),
                   ("sharpness < 60", df.sharpness < 60), ("sharpness < 100", df.sharpness < 100),
                   ("brightness < 60", df.brightness < 60), ("brightness < 80", df.brightness < 80),
                   ("glare > 0.05", df.glare > 0.05), ("glare > 0.08", df.glare > 0.08)]:
    flagged, ok = df[mask], df[~mask]
    print(f"{name:<18} flags {len(flagged):2d} photos | their word recall {flagged.word_recall.mean() if len(flagged) else float('nan'):.2f}"
          f" vs others {ok.word_recall.mean():.2f}")
