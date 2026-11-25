"""Measure the generic "any allergy" method on allergens OUTSIDE our core 9 (VALIDATION split).

Open Food Facts also tags mustard, celery, lupin and sulphites (with our 9 they make the EU's 14 labelled
allergens), so we can measure how well a user's non-core allergy would be detected:
  1. AUTOMATIC: names from the Open Food Facts ingredient family tree only (what every user gets).
  2. + USER NAMES: plus common other names a doctor might give the user (simulating the "add your own names" box).
Answer key = Open Food Facts `allergens_en` of the example's representative product (not majority-voted).

Run:     .venv/bin/python scripts/2_rules/evaluate_other_allergens.py
Output:  reports/other_allergens_validation.csv
"""
import duckdb
import pandas as pd

from label_checker.allergens import build_allergen
from label_checker.data import ROOT
from label_checker.evaluate import score
from label_checker.matcher import AVOID, check

OFF_TAG = {"mustard": "mustard", "celery": "celery", "lupin": "lupin", "sulphites": "sulphur dioxide and sulphites"}
USER_NAMES = {
    "mustard": [],
    "celery": ["celeriac"],
    "lupin": ["lupine", "lupin flour", "lupine flour", "lupin protein", "lupini"],
    "sulphites": ["sulfites", "sulphite", "sulfite", "sulphur dioxide", "sulfur dioxide", "metabisulphite",
                  "metabisulfite", "bisulphite", "bisulfite", "sodium sulphite", "sodium sulfite",
                  "e220", "e221", "e222", "e223", "e224", "e225", "e226", "e227", "e228"],
}

con = duckdb.connect()
con.sql("SET enable_progress_bar = false")
df = con.sql(f"""
    SELECT c.text_group, c.ingredients_text, lower(coalesce(p.allergens_en, '')) AS allergens_en
    FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
    JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
    JOIN (SELECT * FROM read_parquet('{ROOT / "data/raw/off_products.parquet"}')
          QUALIFY row_number() OVER (PARTITION BY code ORDER BY last_modified_t DESC NULLS LAST) = 1) p
      ON p.code = c.code
    WHERE s.split = 'validation' ORDER BY c.text_group
""").df()
keys = list(OFF_TAG)
truth = pd.DataFrame({k: df.allergens_en.str.split(",").map(lambda tags, t=t: t in tags) for k, t in OFF_TAG.items()})

tables = []
for setting, extra in [("automatic (family tree only)", {k: [] for k in keys}), ("+ user-added names", USER_NAMES)]:
    profile = [build_allergen(k, extra_names=extra[k]) for k in keys]
    pred = {k: [] for k in keys}
    for text in df.ingredients_text:
        r = check(text, profile)
        for k in keys:
            pred[k].append(r.per_allergen[k].status == AVOID)
    t = score(truth, pd.DataFrame(pred), keys).assign(setting=setting)
    t["names"] = [len(a.names) for a in profile] + [None]
    tables.append(t)
    print(f"\n=== {setting} ({len(df):,} validation products) ===")
    print(t.drop(columns="setting").to_string(index=False))
pd.concat(tables).to_csv(ROOT / "reports" / "other_allergens_validation.csv", index=False)
print("\nSaved reports/other_allergens_validation.csv")
