"""Measure the "any allergy" method on allergens common in India that are NOT in our core 9 (VALIDATION split).

Allergens: chickpea (besan/chana), lentil (masoor), black gram (urad), mustard (rai/sarson),
buckwheat (kuttu), coconut.

Answer key: Open Food Facts' own ingredient recognition (`ingredients_tags`). When OFF recognises e.g.
"chickpea flour" it also adds the family tags (en:chickpea). CAVEAT: OFF's reader uses a fuller version of the
same ingredient family tree, so this measures "do our name lists find what OFF's reader finds", not perfect truth.

Two settings:
  1. automatic : names from the OFF ingredient family tree only (what every user gets).
  2. + Indian names : plus common Indian/other names a user (or their doctor) could add.

Run:     .venv/bin/python scripts/2_rules/evaluate_indian_allergens.py
Output:  reports/indian_allergens_validation.csv
"""
import duckdb
import pandas as pd

from label_checker.allergens import build_allergen
from label_checker.data import ROOT
from label_checker.evaluate import score
from label_checker.matcher import AVOID, check

# allergy typed by the user -> OFF ingredient tag used as the answer key
ANSWER_TAG = {"chickpea": "en:chickpea", "lentils": "en:lentils", "black gram": "en:black-gram",
              "mustard": "en:mustard", "buckwheat": "en:buckwheat", "coconut": "en:coconut"}
INDIAN_NAMES = {
    "chickpea": ["chickpeas", "besan", "gram flour", "bengal gram", "chana", "chana dal", "kabuli chana",
                 "garbanzo", "garbanzo bean", "chick pea"],
    "lentils": ["lentil", "masoor", "masoor dal", "masur", "red lentil", "green lentil", "brown lentil"],
    "black gram": ["urad", "urad dal", "urd", "black matpe", "black lentil", "mungo bean", "black gram dal"],
    "mustard": ["rai", "sarson", "mustard oil", "mustard seed", "mustard seeds"],
    "buckwheat": ["kuttu", "kuttu atta", "buckwheat flour", "kotu"],
    "coconut": ["copra", "nariyal", "desiccated coconut", "coconut oil", "coconut milk"],
}

con = duckdb.connect()
con.sql("SET enable_progress_bar = false")
df = con.sql(f"""
    SELECT c.text_group, c.ingredients_text, c.is_india, coalesce(p.ingredients_tags, '') AS tags
    FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
    JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
    JOIN (SELECT * FROM read_parquet('{ROOT / "data/raw/off_products.parquet"}')
          QUALIFY row_number() OVER (PARTITION BY code ORDER BY last_modified_t DESC NULLS LAST) = 1) p
      ON p.code = c.code
    WHERE s.split = 'validation' ORDER BY c.text_group
""").df()
keys = list(ANSWER_TAG)
tagsets = df.tags.str.split(",").map(set)
truth = pd.DataFrame({k: tagsets.map(lambda s, t=t: t in s) for k, t in ANSWER_TAG.items()})

tables = []
for setting, extra in [("automatic", {k: [] for k in keys}), ("+ Indian names", INDIAN_NAMES)]:
    profile = [build_allergen(k, extra_names=extra[k]) for k in keys]
    a_key = {k: a.key for k, a in zip(keys, profile)}
    pred = {k: [] for k in keys}
    for text in df.ingredients_text:
        r = check(text, profile)
        for k in keys:
            pred[k].append(r.per_allergen[a_key[k]].status == AVOID)
    pred = pd.DataFrame(pred)
    for subset, mask in [("all validation", slice(None)), ("India only", df.is_india.to_numpy())]:
        t = score(truth[mask].reset_index(drop=True), pred[mask].reset_index(drop=True), keys)
        t.insert(0, "subset", subset)
        t.insert(0, "setting", setting)
        tables.append(t)
    print(f"\n=== {setting}: names per allergy: " +
          ", ".join(f"{a.display_name.lower()} {len(a.names)}" for a in profile) + " ===")
    for t in tables[-2:]:
        print(t.drop(columns="setting").to_string(index=False))
pd.concat(tables).to_csv(ROOT / "reports" / "indian_allergens_validation.csv", index=False)
print(f"\nValidation products: {len(df):,} (India: {int(df.is_india.sum()):,}). Saved reports/indian_allergens_validation.csv")
