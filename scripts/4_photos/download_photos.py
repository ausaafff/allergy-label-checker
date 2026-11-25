"""Phase 4, step 1: download ~200 real ingredient photos from Open Food Facts (TEST split only).

These are public product photos from the Open Food Facts database (not app users' photos), saved only for
testing in data/raw/photos/ (git-ignored).

Which photos:
  * every product of the AI-checked reference set that has an ingredients photo (they have checked labels),
  * plus random TEST products with an ingredients photo (about 20 of them sold in India) to reach 200.
Full-size images are used (".full.jpg"), because OCR needs sharp text.

Also: `--tuning` downloads 40 random VALIDATION photos into data/raw/photos_val/, used ONLY to choose image
clean-up / OCR settings, so the 200 test photos are never used for tuning.

Run:     .venv/bin/python scripts/4_photos/download_photos.py [--tuning]
Output:  data/raw/photos/<code>.jpg and data/raw/photos/manifest.csv   (or data/raw/photos_val/ with --tuning)
"""
import sys
import subprocess
import time

import duckdb
import pandas as pd

from label_checker.data import ROOT

TUNING = "--tuning" in sys.argv
TARGET, INDIA_EXTRA, SEED = (40, 4, 12) if TUNING else (200, 20, 11)
SPLIT = "validation" if TUNING else "test"
OUT = ROOT / "data" / "raw" / ("photos_val" if TUNING else "photos")
OUT.mkdir(parents=True, exist_ok=True)

con = duckdb.connect()
con.sql("SET enable_progress_bar = false")
test = con.sql(f"""
    SELECT c.text_group, c.code, c.is_india, c.image_ingredients_url AS url
    FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
    JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
    WHERE s.split = '{SPLIT}' AND c.image_ingredients_url IS NOT NULL ORDER BY c.text_group
""").df()
key = pd.read_csv(ROOT / "reference/key.csv", dtype=str).fillna("")
ref_groups = set(key[key.repeat_of == ""].text_group)

ref = test[test.text_group.isin(ref_groups)].assign(source="reference")   # empty for validation
rest = test[~test.text_group.isin(ref_groups)]
india = rest[rest.is_india].sample(min(INDIA_EXTRA, int(rest.is_india.sum())), random_state=SEED).assign(source="random-india")
others = rest[~rest.text_group.isin(india.text_group)]
others = others.sample(TARGET - len(ref) - len(india), random_state=SEED).assign(source="random")
chosen = pd.concat([ref, india, others]).reset_index(drop=True)
chosen["full_url"] = chosen.url.str.replace(".400.jpg", ".full.jpg", regex=False)
chosen["file"] = chosen.code + ".jpg"
print(f"chosen: {len(chosen)} photos ({chosen.source.value_counts().to_dict()})")

ok = []
for i, r in chosen.iterrows():
    path = OUT / r.file
    if not path.exists():
        res = subprocess.run(["curl", "-sSfL", "-A", "LabelChecker-StudentProject/0.1", "--retry", "3",
                              "-o", str(path), r.full_url], capture_output=True)
        if res.returncode != 0:                       # fall back to the small version if full size is missing
            subprocess.run(["curl", "-sSfL", "-A", "LabelChecker-StudentProject/0.1", "-o", str(path), r.url])
        time.sleep(0.2)
    ok.append(path.exists() and path.stat().st_size > 1000)
    if (i + 1) % 25 == 0:
        print(f"  {i + 1}/{len(chosen)} done", flush=True)
chosen["downloaded"] = ok
chosen.to_csv(OUT / "manifest.csv", index=False)
print(f"downloaded {sum(ok)}/{len(chosen)} photos -> {OUT}")
