"""Shared scoring code (used for the rule-based checker now, and the ML model in Phase 3).

For each allergen we compare a prediction with the answer key, product by product:
  * true positive  (TP): allergen really there, and we flagged it
  * false negative (FN): allergen really there, we did NOT flag it      <- the dangerous mistake
  * false positive (FP): allergen not there, but we flagged it          <- a false alarm
  * true negative  (TN): not there, not flagged

  recall    = TP / (TP + FN)   "of the real allergens, how many did we catch?"
  precision = TP / (TP + FP)   "of our warnings, how many were real?"
  F1        = one number combining both (their harmonic mean)
"""
from __future__ import annotations

import pandas as pd


def score(truth: pd.DataFrame, pred: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """truth/pred: boolean columns named by allergen key (same row order). Returns one row per allergen + 'ALL'."""
    rows = []
    tot = dict(tp=0, fp=0, fn=0, tn=0)
    for k in keys:
        t, p = truth[k].astype(bool).to_numpy(), pred[k].astype(bool).to_numpy()
        c = dict(tp=int((t & p).sum()), fp=int((~t & p).sum()), fn=int((t & ~p).sum()), tn=int((~t & ~p).sum()))
        for x in tot:
            tot[x] += c[x]
        rows.append({"allergen": k, **c})
    rows.append({"allergen": "ALL (micro)", **tot})
    df = pd.DataFrame(rows)
    df["recall"] = (df.tp / (df.tp + df.fn)).round(3)
    df["precision"] = (df.tp / (df.tp + df.fp)).round(3)
    df["f1"] = (2 * df.tp / (2 * df.tp + df.fp + df.fn)).round(3)     # = 2PR/(P+R), from raw counts
    df["n_true"] = df.tp + df.fn
    return df[["allergen", "n_true", "tp", "fn", "fp", "recall", "precision", "f1"]]
