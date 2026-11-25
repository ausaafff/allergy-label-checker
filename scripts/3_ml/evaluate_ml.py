"""Phase 3, step 3: choose ML thresholds on VALIDATION and compare rules vs ML vs rules+ML.

Threshold: the model gives a probability (0-1) per allergen. We choose, per allergen, the threshold with the best
F2 score on validation. F2 is like F1 but counts recall TWICE as much as precision (our safety rule:
missing an allergen is worse than a false alarm). Because thresholds are chosen on validation, validation
scores are slightly optimistic; the honest final numbers come from the TEST split at the very end.

Systems compared (answer key = Open Food Facts "contains", product level):
  * rules AVOID          : rule checker says AVOID
  * rules any warning    : rule checker says AVOID or CAUTION
  * ML                   : model probability >= threshold
  * rules + ML           : rules give any warning OR the model is positive  (the combination for the app)
Damage levels: clean text (all 48,841 validation products) and simulated OCR damage 3% / 8%
(the same 10,000-product sample as scripts/3_ml/rules_under_ocr_noise.py).

Run:     .venv/bin/python scripts/3_ml/evaluate_ml.py
Output:  reports/phase3_validation_comparison.csv, models/thresholds.json
"""
import json
import random

import duckdb
import joblib
import numpy as np
import pandas as pd

from label_checker.allergens import CORE_KEYS, core_allergens
from label_checker.data import ROOT
from label_checker.evaluate import score
from label_checker.matcher import AVOID, check
from label_checker.ocr_noise import add_ocr_noise
from label_checker.parser import normalise

bundle = joblib.load(ROOT / "models" / "ml_model.joblib")
vec, models, max_chars = bundle["vectorizer"], bundle["models"], bundle["max_chars"]
profile = list(core_allergens().values())
keys = list(CORE_KEYS)

con = duckdb.connect()
con.sql("SET enable_progress_bar = false")
val = con.sql(f"""
    SELECT c.* FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
    JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
    WHERE s.split = 'validation' ORDER BY c.text_group
""").df()
sample = con.sql(f"""
    SELECT c.* FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
    JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
    WHERE s.split = 'validation' ORDER BY hash(c.text_group || 'noise'), c.text_group LIMIT 10000
""").df()


def ml_probs(texts):
    X = vec.transform([normalise(t)[:max_chars] for t in texts])
    return pd.DataFrame({k: models[k].predict_proba(X)[:, 1] for k in keys})


def rule_status(texts):
    return pd.DataFrame([{k: r.per_allergen[k].status for k in keys} for r in (check(t, profile) for t in texts)])


def truth_of(df):
    return pd.DataFrame({k: df[f"contains_{k}"].to_numpy(dtype=bool) for k in keys})


# ---- data sets: clean validation + damaged sample ----
sets = {"clean": (val.ingredients_text.tolist(), truth_of(val))}
for level in (0.03, 0.08):
    rng = random.Random(42)
    sets[f"{level:.0%} damage"] = ([add_ocr_noise(t, level, rng) for t in sample.ingredients_text], truth_of(sample))
probs = {name: ml_probs(texts) for name, (texts, _) in sets.items()}
rules = {name: rule_status(texts) for name, (texts, _) in sets.items()}
print("scored all sets")

# ---- thresholds: best F2 per allergen on clean + damaged validation pooled ----
thresholds = {}
for k in keys:
    p = np.concatenate([probs[n][k].to_numpy() for n in sets])
    t = np.concatenate([sets[n][1][k].to_numpy() for n in sets])
    best = (0, 0.5)
    for th in np.arange(0.05, 0.96, 0.01):
        pred = p >= th
        tp, fp, fn = (pred & t).sum(), (pred & ~t).sum(), (~pred & t).sum()
        f2 = 5 * tp / (5 * tp + 4 * fn + fp) if tp else 0
        best = max(best, (f2, round(float(th), 2)))
    thresholds[k] = best[1]
(ROOT / "models" / "thresholds.json").write_text(json.dumps(thresholds, indent=2))
print("thresholds (chosen on validation, best F2):", thresholds)

# ---- comparison table ----
rows, per_allergen = [], []
for name, (texts, truth) in sets.items():
    ml_pos = pd.DataFrame({k: probs[name][k] >= thresholds[k] for k in keys})
    systems = {"rules AVOID": rules[name] == AVOID, "rules any warning": rules[name] != "SAFE",
               "ML": ml_pos, "rules + ML": (rules[name] != "SAFE") | ml_pos}
    for sysname, pred in systems.items():
        s = score(truth, pred, keys)
        all_row = s.iloc[-1]
        rows.append({"text": name, "system": sysname, "recall": all_row.recall, "precision": all_row.precision,
                     "f1": all_row.f1, "missed": int(all_row.fn), "false alarms": int(all_row.fp)})
        if name == "clean":
            per_allergen.append(s.assign(system=sysname))
out = pd.DataFrame(rows)
out.to_csv(ROOT / "reports" / "phase3_validation_comparison.csv", index=False)
pd.concat(per_allergen).to_csv(ROOT / "reports" / "phase3_validation_per_allergen.csv", index=False)
print("\n" + out.to_string(index=False))
pa = pd.concat(per_allergen)
print("\nPer-allergen recall on CLEAN validation:")
print(pa.pivot(index="allergen", columns="system", values="recall").to_string())
