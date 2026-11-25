"""Phase 4, step 3: train the line classifier and compare it with the simple rules,
using Open Food Facts' "ingredient-detection" dataset (OCR texts with the ingredient list marked).

* TRAIN part (5,065 texts): 90% used for training, 10% held back ("dev") to choose the threshold.
* TEST part (556 texts, checked by people according to the dataset description): scored ONCE at the end.
Score = character overlap with the marked list:
  recall    = share of the marked ingredient-list characters that we extracted
  precision = share of our extracted characters that are inside the marked list
(Our extraction also adds allergy statements after the list, which the dataset does not mark, so our
 precision is slightly under-counted by design.)
Also reported: "found" = we extracted something that overlaps the marked list at all.

Run:     .venv/bin/python scripts/4_photos/train_extractor.py
Output:  models/extractor.joblib, reports/phase4_extraction.csv
"""
import gzip
import json
import random

import joblib
import numpy as np
import pandas as pd
import scipy.sparse as sp
from py3langid.langid import MODEL_FILE, LanguageIdentifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from label_checker.data import ROOT
from label_checker.extract import LineModel, extract_model, extract_rules, line_features

D = ROOT / "data" / "raw" / "ingredient_detection"
load = lambda name: [json.loads(l) for l in gzip.open(D / f"ingredient_detection_dataset_{name}.jsonl.gz", "rt")]
train_all, test = load("train"), load("test")
random.Random(0).shuffle(train_all)
cut = int(0.9 * len(train_all))
train, dev = train_all[:cut], train_all[cut:]
print(f"train {len(train)}, dev {len(dev)}, test {len(test)}")


def line_labels(r):
    spans, cur, ctx, num = line_features(r["text"])
    inside = np.zeros(len(r["text"]) + 1, dtype=bool)
    for s, e in r["offsets"]:
        inside[s:e] = True
    y = [inside[s:e].mean() >= 0.5 if e > s else False for s, e in spans]
    return cur, ctx, num, y


cur, ctx, num, y = [], [], [], []
for r in train:
    c, x, n, yy = line_labels(r)
    cur += c; ctx += x; num.append(n); y += yy
num = np.vstack(num)
vec_line = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=3, sublinear_tf=True, max_features=100_000)
vec_ctx = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), min_df=3, sublinear_tf=True, max_features=50_000)
vec_line.fit(cur); vec_ctx.fit(ctx)
model = LineModel(vec_line, vec_ctx, None)
X = model.matrix(cur, ctx, num)
model.clf = LogisticRegression(solver="liblinear", C=2.0, class_weight="balanced", max_iter=300).fit(X, y)
print(f"trained on {X.shape[0]:,} lines ({sum(y):,} inside ingredient lists)")


def char_scores(records, fn):
    tp = pred_n = gold_n = found = with_list = 0
    for r in records:
        gold = np.zeros(len(r["text"]) + 1, dtype=bool)
        for s, e in r["offsets"]:
            gold[s:e] = True
        out = fn(r["text"])
        pred = np.zeros_like(gold)
        if out:
            s, e = out.span
            pred[s:e] = True
        tp += (gold & pred).sum(); pred_n += pred.sum(); gold_n += gold.sum()
        if r["offsets"]:
            with_list += 1
            found += bool((gold & pred).any())
    return {"recall": round(tp / gold_n, 3), "precision": round(tp / max(pred_n, 1), 3),
            "found a list (%)": round(100 * found / max(with_list, 1), 1)}


best = (0, 0.5)
for th in np.arange(0.2, 0.81, 0.05):
    model.threshold = th
    s = char_scores(dev, lambda t: extract_model(t, model))
    f1 = 2 * s["recall"] * s["precision"] / max(s["recall"] + s["precision"], 1e-9)
    best = max(best, (f1, round(float(th), 2)))
model.threshold = best[1]
print(f"threshold chosen on dev: {model.threshold}")

ident = LanguageIdentifier.from_model_file(MODEL_FILE)
is_en = lambda r: bool(r["offsets"]) and ident.classify(r["text"][r["offsets"][0][0]:r["offsets"][0][1]])[0] == "en"
rows = []
for name, recs in [("dev", dev), ("test (all languages)", test), ("test (English lists)", [r for r in test if is_en(r)])]:
    for method, fn in [("A. rules", extract_rules), ("B. line model", lambda t: extract_model(t, model))]:
        rows.append({"data": name, "n": len(recs), "method": method, **char_scores(recs, fn)})
out = pd.DataFrame(rows)
out.to_csv(ROOT / "reports" / "phase4_extraction.csv", index=False)
joblib.dump(model, ROOT / "models" / "extractor.joblib", compress=3)
print(out.to_string(index=False))
