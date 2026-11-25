"""Phase 3, step 1: how much does the RULE-based checker break when the text is damaged like OCR output?

Uses a fixed random sample of 10,000 VALIDATION products and three damage levels (0%, 3%, 8% of characters).
Answer key = Open Food Facts "contains" labels (same as Phase 2).

Run:     .venv/bin/python scripts/3_ml/rules_under_ocr_noise.py
Output:  reports/phase3_rules_under_noise.csv
"""
import random

import duckdb
import pandas as pd

from label_checker.allergens import CORE_KEYS, core_allergens
from label_checker.data import ROOT
from label_checker.evaluate import score
from label_checker.matcher import AVOID, check
from label_checker.ocr_noise import add_ocr_noise

N, LEVELS = 10_000, [0.0, 0.03, 0.08]
con = duckdb.connect()
con.sql("SET enable_progress_bar = false")
df = con.sql(f"""
    SELECT c.* FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
    JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
    WHERE s.split = 'validation' ORDER BY hash(c.text_group || 'noise'), c.text_group LIMIT {N}
""").df()
truth = pd.DataFrame({k: df[f"contains_{k}"] for k in CORE_KEYS})
profile = list(core_allergens().values())

rows = []
example = df.ingredients_text.iloc[3]
for level in LEVELS:
    rng = random.Random(42)
    texts = [add_ocr_noise(t, level, rng) for t in df.ingredients_text]
    print(f"\nDamage {level:.0%} example: {' '.join(texts[3].split())[:150]}")
    st = pd.DataFrame([{k: r.per_allergen[k].status for k in CORE_KEYS}
                       for r in (check(t, profile) for t in texts)])
    for name, pred in [("AVOID", st == AVOID), ("any warning", st != "SAFE")]:
        s = score(truth, pred, list(CORE_KEYS)).iloc[-1]
        rows.append({"damage": f"{level:.0%}", "counted as found": name, "recall": s.recall,
                     "precision": s.precision, "missed (fn)": s.fn})
out = pd.DataFrame(rows)
out.to_csv(ROOT / "reports" / "phase3_rules_under_noise.csv", index=False)
print("\n" + out.to_string(index=False))
