"""Phase 1, step 5: choose the products for the AI-checked reference set and make a BLIND sheet.

Chosen ONLY from the TEST part (never seen in training):
  * 100 purely random examples          -> unbiased overall estimates
  *  80 extra for rare allergens         -> enough examples to measure fish, shellfish, sesame...
                                            (10 each, picked using Open Food Facts tags; see note)
  *  20 products sold in India            -> where the app will be used
  *  20 HIDDEN REPEATS of the above       -> measures the checker's self-consistency

Note on the rare-allergen extra: picking these by Open Food Facts tags means they are products that
Open Food Facts already detected. Products it MISSED can only appear in the random part, so
per-allergen results on the extra part will look friendlier to Open Food Facts. This is reported.

Outputs:
  reference/sheet.csv  : id, ingredients_text, ingredients_photo_url   <- the ONLY file the checker reads
  reference/key.csv    : id, text_group, code, reason, repeat_of      <- not read until labels are frozen
"""
import duckdb
import pandas as pd

from label_checker.data import ROOT

SEED = 2026
OUT = ROOT / "reference"
OUT.mkdir(exist_ok=True)
RARE = {
    "fish": "contains_fish", "shellfish": "contains_shellfish", "sesame": "contains_sesame",
    "peanut": "contains_peanut", "tree_nuts": "contains_tree_nuts", "egg": "contains_egg",
    "may_contain_peanut": "may_contain_peanut", "may_contain_tree_nuts": "may_contain_tree_nuts",
}

con = duckdb.connect()
con.sql("SET enable_progress_bar = false")
test = con.sql(f"""
    SELECT c.*, hash(c.text_group || '{SEED}') AS r
    FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
    JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
    WHERE s.split = 'test'
    ORDER BY r, c.text_group
""").df()

picked, reasons = [], []
def take(rows, reason, n):
    rows = rows[~rows.text_group.isin(picked)].head(n)
    picked.extend(rows.text_group); reasons.extend([reason] * len(rows))

take(test, "random", 100)
for name, col in RARE.items():
    take(test[test[col]], f"rare:{name}", 10)
take(test[test.is_india], "india", 20)

chosen = test.set_index("text_group").loc[picked].reset_index()
chosen["reason"] = reasons
repeats = chosen.sample(20, random_state=SEED).copy()
repeats["repeat_of"] = repeats["text_group"]
chosen["repeat_of"] = None
allrows = pd.concat([chosen, repeats]).sample(frac=1, random_state=SEED).reset_index(drop=True)
allrows["id"] = [f"R{i:03d}" for i in range(1, len(allrows) + 1)]

allrows[["id", "ingredients_text", "image_ingredients_url"]].rename(
    columns={"image_ingredients_url": "ingredients_photo_url"}).to_csv(OUT / "sheet.csv", index=False)
allrows[["id", "text_group", "code", "reason", "repeat_of"]].to_csv(OUT / "key.csv", index=False)
print(f"sheet: {len(allrows)} rows ({len(chosen)} products + {len(repeats)} hidden repeats)")
print(pd.Series(reasons).str.split(":").str[0].value_counts().to_string())
