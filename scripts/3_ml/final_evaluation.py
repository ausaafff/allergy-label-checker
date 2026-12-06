"""Phase 3, step 4: the ONE-TIME final evaluation on data never used for building or tuning.

Committed to git BEFORE its first run. Thresholds are frozen (models/thresholds.json, chosen on validation).

1. TEST split (48,842 products), answer key = Open Food Facts "contains" (majority-voted):
   clean text, plus the same kind of simulated OCR damage (3% / 8%) on a fixed 10,000-product test sample.
2. AI-CHECKED REFERENCE SET (reference/labels.csv, frozen in commit c9240b6): 195 real ingredient lists
   (repeats and "not an ingredient list" rows removed). Answer key = the checked labels:
     a. "contains"      : recall/precision of each system against checked "contains".
     b. "everything the label mentions": did the user get ANY warning for each allergen the label
        contains, may contain, or is unsure about?
   The Open Food Facts tags themselves are scored too, as if they were a checker.

Systems: rules AVOID | rules any warning | ML | rules + ML (any rule warning OR model positive).

Run:     .venv/bin/python scripts/3_ml/final_evaluation.py
Output:  reports/final_test_results.csv, reports/final_reference_results.csv
"""
import json
import random

import duckdb
import joblib
import pandas as pd

from label_checker.allergens import CORE_KEYS, core_allergens
from label_checker.data import ROOT
from label_checker.evaluate import score
from label_checker.matcher import AVOID, check
from label_checker.ocr_noise import add_ocr_noise
from label_checker.parser import normalise

keys = list(CORE_KEYS)
profile = list(core_allergens().values())
bundle = joblib.load(ROOT / "models" / "ml_model.joblib")
vec, models, max_chars = bundle["vectorizer"], bundle["models"], bundle["max_chars"]
thresholds = json.loads((ROOT / "models" / "thresholds.json").read_text())


def predictions(texts):
    st = pd.DataFrame([{k: r.per_allergen[k].status for k in keys} for r in (check(t, profile) for t in texts)])
    X = vec.transform([normalise(t)[:max_chars] for t in texts])
    ml = pd.DataFrame({k: models[k].predict_proba(X)[:, 1] >= thresholds[k] for k in keys})
    return {"rules AVOID": st == AVOID, "rules any warning": st != "SAFE", "ML": ml,
            "rules + ML": (st != "SAFE") | ml}


def summary_rows(label, truth, systems):
    rows, per = [], []
    for name, pred in systems.items():
        s = score(truth.reset_index(drop=True), pred.reset_index(drop=True), keys)
        a = s.iloc[-1]
        rows.append({"data": label, "system": name, "n_true": int(a.n_true), "recall": a.recall,
                     "precision": a.precision, "f1": a.f1, "missed": int(a.fn), "false alarms": int(a.fp)})
        per.append(s.assign(data=label, system=name))
    return rows, per


con = duckdb.connect()
con.sql("SET enable_progress_bar = false")

# ---------------- 1. TEST split ----------------
test = con.sql(f"""
    SELECT c.* FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
    JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
    WHERE s.split = 'test' ORDER BY c.text_group
""").df()
sample = test.sample(10_000, random_state=7).reset_index(drop=True)
truth_of = lambda df: pd.DataFrame({k: df[f"contains_{k}"].to_numpy(dtype=bool) for k in keys})

rows, per = summary_rows("test clean", truth_of(test), predictions(test.ingredients_text.tolist()))
for level in (0.03, 0.08):
    rng = random.Random(7)
    damaged = [add_ocr_noise(t, level, rng) for t in sample.ingredients_text]
    r, p = summary_rows(f"test {level:.0%} damage", truth_of(sample), predictions(damaged))
    rows += r; per += p
test_out = pd.DataFrame(rows)
test_out.to_csv(ROOT / "reports" / "final_test_results.csv", index=False)
pd.concat(per).to_csv(ROOT / "reports" / "final_test_per_allergen.csv", index=False)
print(f"TEST split: {len(test):,} products (damaged sample: {len(sample):,})")
print(test_out.to_string(index=False))

# ---------------- 2. AI-checked reference set ----------------
lab = pd.read_csv(ROOT / "reference/labels.csv", dtype=str).fillna("")
key = pd.read_csv(ROOT / "reference/key.csv", dtype=str).fillna("")
sheet = pd.read_csv(ROOT / "reference/sheet.csv", dtype=str)
ref = lab.merge(key, on="id").merge(sheet[["id", "ingredients_text"]], on="id")
ref = ref[(ref.repeat_of == "") & (ref.not_ingredients == "")].reset_index(drop=True)
sets = lambda s: set(filter(None, s.split(";")))
truth_contains = pd.DataFrame({k: ref.contains.map(lambda s, k=k: k in sets(s)) for k in keys})
truth_any = pd.DataFrame({k: ref.apply(lambda r, k=k: k in sets(r.contains) | sets(r.may_contain) | sets(r.unsure),
                                       axis=1) for k in keys})
systems = predictions(ref.ingredients_text.tolist())
groups = ref[["text_group"]].drop_duplicates()    # only the ~195 reference rows, not all 488k (8.6 GB laptop)
off = duckdb.sql(f"SELECT c.* FROM read_parquet('{ROOT / 'data/processed/clean.parquet'}') c "
                 "JOIN groups USING (text_group)").df().set_index("text_group")
off_contains = pd.DataFrame({k: off.loc[ref.text_group, f"contains_{k}"].to_numpy(dtype=bool) for k in keys})
off_any = pd.DataFrame({k: (off.loc[ref.text_group, f"contains_{k}"] | off.loc[ref.text_group, f"may_contain_{k}"])
                        .to_numpy(dtype=bool) for k in keys})

rows, per = summary_rows("reference: contains", truth_contains, {**systems, "Open Food Facts tags": off_contains})
r, p = summary_rows("reference: any warning for everything the label mentions", truth_any,
                    {**systems, "Open Food Facts tags": off_any})
rows += r; per += p
ref_out = pd.DataFrame(rows)
ref_out.to_csv(ROOT / "reports" / "final_reference_results.csv", index=False)
pd.concat(per).to_csv(ROOT / "reports" / "final_reference_per_allergen.csv", index=False)
print(f"\nREFERENCE SET: {len(ref)} real ingredient lists")
print(ref_out.to_string(index=False))
