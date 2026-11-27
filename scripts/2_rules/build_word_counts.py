"""Count how many TRAIN ingredient lists contain each word.

The matcher uses this to decide if an unknown-looking word is a misspelling of an allergen name:
  * "pearut" is rare            -> probably a damaged "peanut"  -> flag it (CAUTION)
  * "salt"  is extremely common -> a real word, NOT a damaged "malt"  -> ignore
Only the TRAIN split is used, so validation/test stay unseen.

Run:     .venv/bin/python scripts/2_rules/build_word_counts.py
Output:  data/processed/word_counts.json   ({word: number of train lists containing it}, words seen >= 2 times)
"""
import collections
import json

import duckdb

from label_checker.data import ROOT
from label_checker.parser import normalise
import re

con = duckdb.connect()
con.sql("SET enable_progress_bar = false")
cur = con.execute(f"""
    SELECT c.ingredients_text FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
    JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
    WHERE s.split = 'train' ORDER BY c.text_group
""")
counts = collections.Counter()
n = 0
while batch := cur.fetchmany(50_000):
    for (text,) in batch:
        counts.update(set(re.findall(r"[a-zà-ÿ]+", normalise(text))))
    n += len(batch)
kept = {w: c for w, c in counts.items() if c >= 2}
out = ROOT / "data" / "processed" / "word_counts.json"
out.write_text(json.dumps({"n_documents": n, "counts": kept}))
print(f"{n:,} train lists, {len(kept):,} words kept -> {out}")
# The phone reader's 'readable photo' word list: same rule as ocr._food_word_score (seen in >= 50 train lists)
food = sorted(w for w, c in kept.items() if c >= 50 and len(w) >= 3)
(ROOT / "web" / "food_words.json").write_text(json.dumps(food, separators=(",", ":")))
print(f"{len(food):,} food words -> web/food_words.json")
for w in ["salt", "malt", "milk", "mild", "whey", "wehy", "peanut", "pearut", "soy", "sesame"]:
    print(f"  {w:<8} {counts.get(w, 0):>8,}")
