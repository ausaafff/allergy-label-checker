"""Phase 1, step 4a: find pairs of examples that are almost the same text.

Our first near-copy rule (same words, ignoring order and numbers) misses pairs like
  "pasteurized milk, cheese cultures, salt, enzymes, and colored with annatto."
  "pasteurized milk, cheese cultures, salt, enzymes, colored with annatto."
These must not be split between train and test, or the test becomes too easy.

Method:
  * Turn each text into a TF-IDF vector of 4-character pieces (a way to describe a text by
    its short letter patterns, giving rare patterns more weight).
  * Similarity = cosine similarity of the two vectors (1.0 = identical letter patterns).
  * To be fast, we first find candidates using only RARE patterns, then compute the exact
    similarity for the 30 best candidates of each text.
  * Every pair with similarity >= THRESHOLD is saved; split_data.py keeps each pair together.

Run:     .venv/bin/python scripts/1_data/find_near_duplicates.py [limit]
Output:  data/processed/near_duplicate_pairs.parquet  (text_group_a, text_group_b, similarity)
"""
import sys
import time

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from sklearn.feature_extraction.text import TfidfVectorizer

from label_checker.data import ROOT

THRESHOLD = 0.97
CANDIDATES = 30
BATCH = 500
OUT = ROOT / "data" / "processed" / "near_duplicate_pairs.parquet"

limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
start = time.time()
def log(msg):
    print(f"[{time.time() - start:6.0f}s] {msg}", flush=True)

con = duckdb.connect()
con.sql("SET enable_progress_bar = false")
rows = con.sql(f"""
    SELECT text_group, lower(ingredients_text) FROM read_parquet('{ROOT / "data" / "processed" / "clean.parquet"}')
    ORDER BY text_group
""").fetchall()
groups = [g for g, _ in rows]
texts = [t for _, t in rows]
del rows

vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(4, 4), min_df=2, dtype=np.float32)
X = vec.fit_transform(texts).tocsc()
doc_freq = np.diff(X.indptr)
rare = np.where(doc_freq <= 0.002 * X.shape[0])[0]
R = X[:, rare].tocsr()
X = X.tocsr()
RT = R.T.tocsr()
log(f"vectors ready: {X.shape[0]:,} texts, {len(rare):,} rare patterns")

n_check = limit or X.shape[0]
a_list, b_list, s_list = [], [], []
for i in range(0, n_check, BATCH):
    S = (R[i:i + BATCH] @ RT).tocsr()
    for r in range(S.shape[0]):
        row = S.getrow(r)
        if row.nnz == 0:
            continue
        cand = row.indices[np.argsort(-row.data)[:CANDIDATES + 1]]
        cand = cand[cand != i + r]
        if len(cand) == 0:
            continue
        exact = (X[i + r] @ X[cand].T).toarray().ravel()
        for c, sim in zip(cand[exact >= THRESHOLD], exact[exact >= THRESHOLD]):
            if c > i + r:                       # store each pair once
                a_list.append(groups[i + r]); b_list.append(groups[c]); s_list.append(float(sim))
    if (i // BATCH) % 20 == 0 or i + BATCH >= n_check:
        log(f"{min(i + BATCH, n_check):,}/{n_check:,} checked, {len(a_list):,} pairs found so far")

if limit is None:
    pq.write_table(pa.table({"text_group_a": a_list, "text_group_b": b_list, "similarity": s_list}), OUT)
    log(f"saved {len(a_list):,} pairs -> {OUT}")
else:
    log(f"(test run on {limit:,} texts, nothing saved)")
