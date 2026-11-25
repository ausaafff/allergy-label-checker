"""Phase 1, step 1: download Open Food Facts and keep only the part we need.

WHY THIS APPROACH
Reading the Hugging Face parquet file over the internet was far too slow on our
connection: the file is split into 4,815 small pieces, so DuckDB made tens of
thousands of small web requests and got stuck for 3+ hours. Instead we download
the official Open Food Facts CSV export ONCE (~1.5 GB, resumable if it breaks),
then let DuckDB filter it locally on the laptop, which is fast.
(CSV = a plain-text table; this one uses TAB characters between columns.)

We keep ALL products (about 4.9 million), but only the ~12 columns we need
(the export has 211 columns). An `is_india` column lets us look at Indian
products separately.

Run with:  .venv/bin/python scripts/1_data/download_data.py
Output:    data/raw/off_products.parquet
"""
from pathlib import Path
import subprocess
import time

import duckdb

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CSV_URL = "https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz"
CSV_GZ = RAW / "en.openfoodfacts.org.products.csv.gz"
OUT = RAW / "off_products.parquet"

RAW.mkdir(parents=True, exist_ok=True)

# ---- Step A: download (curl -C - resumes a half-finished download) ----
print(f"Downloading {CSV_URL} (resumes if partly downloaded)...")
subprocess.run(
    ["curl", "-L", "-A", "LabelChecker-StudentProject/0.1", "-C", "-",
     "--retry", "20", "--retry-delay", "5", "--retry-all-errors",
     "-o", str(CSV_GZ), CSV_URL],
    check=False,  # curl returns an error code if the file was already complete
)
print(f"Have {CSV_GZ.stat().st_size / 1e6:.0f} MB")

# ---- Step B: filter locally with DuckDB ----
con = duckdb.connect()
con.sql("SET enable_progress_bar = false")

# The CSV has no quote characters, so we tell DuckDB not to look for any.
source = f"""read_csv('{CSV_GZ}', delim='\\t', header=true, quote='', escape='',
                     all_varchar=true, strict_mode=false, ignore_errors=true)"""

query = f"""
COPY (
    SELECT
        code,                    -- barcode (unique product id)
        product_name,
        brands_tags,             -- brand(s), cleaned up by OFF, e.g. 'kroger,simple-truth'
        countries_tags,          -- e.g. 'en:india,en:united-kingdom'
        ingredients_text,        -- the ingredient list as written on the pack
        ingredients_tags,        -- ingredients after Open Food Facts parsed them
        allergens_en,            -- FULL allergen list (e.g. 'gluten,milk'), same as the website.
                                 --   NOTE: the column called `allergens` is only what volunteers typed
                                 --   by hand and is usually empty, so we do NOT use it as the answer.
        allergens,               -- hand-typed allergens only (kept for comparison)
        traces_en,               -- full "may contain" list (e.g. 'nuts,peanuts')
        traces_tags,             -- "may contain" as tags (e.g. 'en:nuts')
        traces,                  -- raw "may contain" text
        image_ingredients_url,   -- photo of the ingredients (used in Phase 4)
        image_url,
        last_modified_t,
        coalesce(list_contains(string_split(countries_tags, ','), 'en:india'), false) AS is_india
    FROM {source}
) TO '{OUT}' (FORMAT parquet)
"""

print("Filtering with DuckDB (a few minutes)...")
start = time.time()
con.sql(query)
print(f"Done in {time.time() - start:.0f} s -> {OUT}")

products, india, other = con.sql(f"""
    SELECT count(*), count(*) FILTER (WHERE is_india), count(*) FILTER (WHERE NOT is_india)
    FROM read_parquet('{OUT}')
""").fetchall()[0]
print(f"Products saved: {products:,}  (India: {india:,}, other countries: {other:,})")
print(f"File size: {OUT.stat().st_size / 1e6:.1f} MB")

# ---- Step C: Open Food Facts ingredient family tree + allergen list (small, used for "any allergy") ----
TAX = RAW / "taxonomy"
TAX.mkdir(exist_ok=True)
for name in ["ingredients.json", "allergens.json"]:
    if not (TAX / name).exists():
        subprocess.run(["curl", "-sSL", "--compressed", "-A", "LabelChecker-StudentProject/0.1",
                        "-o", str(TAX / name), f"https://static.openfoodfacts.org/data/taxonomies/{name}"],
                       check=True)
    print(f"Taxonomy file ready: {TAX / name} ({(TAX / name).stat().st_size / 1e6:.1f} MB)")
