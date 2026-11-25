"""Phase 2, step 4: measure the rule-based checker on a split (default: VALIDATION).

Answer key = Open Food Facts labels (majority-voted). Three questions per allergen:
  A. "contains" : did we say AVOID when OFF says the product contains it?
  B. "warned"   : did we say AVOID *or* CAUTION when OFF says it contains it?  (did the user get ANY warning?)
  C. "may"      : did we say CAUTION when OFF says only "may contain"?
  D. "may, fair" : same as C, but only for products whose TEXT contains a warning phrase. (Most OFF "may contain"
                   tags come from outside the ingredient text, which no text-reader can see.)

Run:     .venv/bin/python scripts/2_rules/evaluate_rules.py [validation|test]
Output:  reports/phase2_<split>_scores.csv, reports/phase2_<split>_errors.md (examples of misses)
"""
import sys
import time

import duckdb
import pandas as pd

from label_checker.allergens import CORE_KEYS, core_allergens
from label_checker.data import ROOT
from label_checker.evaluate import score
from label_checker.matcher import AVOID, CAUTION, check
from label_checker.parser import MAY_CONTAIN_RE, normalise

split = sys.argv[1] if len(sys.argv) > 1 else "validation"
if split == "test":
    print("Refusing to score the TEST split during development. Use it only for the final evaluation.")
    sys.exit(1)

con = duckdb.connect()
con.sql("SET enable_progress_bar = false")
df = con.sql(f"""
    SELECT c.* FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
    JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
    WHERE s.split = '{split}' ORDER BY c.text_group
""").df()

profile = list(core_allergens().values())
start = time.time()
status = {k: [] for k in CORE_KEYS}
for text in df.ingredients_text:
    r = check(text, profile)
    for k in CORE_KEYS:
        status[k].append(r.per_allergen[k].status)
print(f"Checked {len(df):,} {split} products in {time.time() - start:.0f}s")
st = pd.DataFrame(status)

truth_contains = pd.DataFrame({k: df[f"contains_{k}"] for k in CORE_KEYS})
truth_may = pd.DataFrame({k: df[f"may_contain_{k}"] for k in CORE_KEYS})
results = {
    "A_contains (AVOID vs OFF contains)": score(truth_contains, st == AVOID, list(CORE_KEYS)),
    "B_warned (AVOID or CAUTION vs OFF contains)": score(truth_contains, st != "SAFE", list(CORE_KEYS)),
    "C_may (CAUTION vs OFF may-contain only)": score(truth_may, st == CAUTION, list(CORE_KEYS)),
}
has_warning = df.ingredients_text.map(lambda t: bool(MAY_CONTAIN_RE.search(normalise(t)))).to_numpy()
print(f"Products whose text contains a may-contain/facility phrase: {has_warning.sum():,} of {len(df):,}")
results["D_may_fair (C, only texts that contain a warning)"] = score(
    truth_may[has_warning].reset_index(drop=True), (st == CAUTION)[has_warning].reset_index(drop=True), list(CORE_KEYS))
out = pd.concat([r.assign(question=q) for q, r in results.items()])
out.to_csv(ROOT / "reports" / f"phase2_{split}_scores.csv", index=False)
for q, r in results.items():
    print(f"\n=== {q} ===")
    print(r.to_string(index=False))

# Examples of the dangerous mistake: OFF says contains, we said SAFE.
lines = [f"# Rule-based checker: products where OFF says 'contains' but we said SAFE ({split})\n",
         "Up to 8 random examples per allergen. Remember: OFF labels have mistakes too.\n"]
for k in CORE_KEYS:
    miss = df[(truth_contains[k]) & (st[k] == "SAFE")]
    lines.append(f"\n## {k}: {len(miss):,} products\n")
    for t in miss.sample(min(8, len(miss)), random_state=0).ingredients_text:
        lines.append(f"- {' '.join(str(t).split())[:300]}")
(ROOT / "reports" / f"phase2_{split}_errors.md").write_text("\n".join(lines) + "\n")
print(f"\nSaved reports/phase2_{split}_scores.csv and reports/phase2_{split}_errors.md")
