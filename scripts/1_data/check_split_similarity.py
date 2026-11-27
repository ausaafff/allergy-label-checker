"""Independent leakage check: for N random test examples, how similar is the closest TRAIN text?

Compares our careful split with a simple random split (pass "random" as 2nd argument).
Similarity = cosine of 4-character TF-IDF vectors (1.0 = identical letter patterns).
Run:  .venv/bin/python scripts/1_data/check_split_similarity.py 2000 [random]
Writes reports/split_similarity.txt (our split: new file; random: appended), so run ours first.
"""
import sys, time, duckdb, numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
N = int(sys.argv[1]); t0 = time.time()
log = lambda m: print(f"[{time.time()-t0:5.0f}s] {m}", flush=True)
con = duckdb.connect(); con.sql("SET enable_progress_bar=false")
df = con.sql("""SELECT c.ingredients_text t, s.split FROM read_parquet('data/processed/clean.parquet') c
                JOIN read_parquet('data/processed/splits.parquet') s USING (text_group) ORDER BY text_group""").df()

if len(sys.argv) > 2:
    rnd = np.random.default_rng(1).random(len(df)); df["split"] = np.where(rnd < 0.1, "test", "train")
train = df[df.split == "train"].t.str.lower().tolist()
test = df[df.split == "test"].sample(N, random_state=0).t.str.lower().tolist()
vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(4, 4), min_df=2, dtype=np.float32)
Xtr = vec.fit_transform(train).tocsc(); Xte = vec.transform(test).tocsc(); log(f"tfidf done {Xtr.shape}")
df_count = np.diff(Xtr.indptr)
rare = np.where(df_count <= 0.002 * Xtr.shape[0])[0]              # patterns in <= 0.2% of texts
Rtr, Rte = Xtr[:, rare].tocsr(), Xte[:, rare].tocsr(); Xtr, Xte = Xtr.tocsr(), Xte.tocsr()
log(f"rare patterns kept: {len(rare):,} of {Xtr.shape[1]:,}")
best, arg = np.zeros(N), np.zeros(N, dtype=int)
for i in range(0, N, 100):
    S = (Rte[i:i+100] @ Rtr.T).tocsr()
    for r in range(S.shape[0]):
        row = S.getrow(r)
        if row.nnz == 0: continue
        c = row.indices[np.argsort(-row.data)[:30]]
        exact = (Xte[i+r] @ Xtr[c].T).toarray().ravel()
        best[i+r], arg[i+r] = exact.max(), c[exact.argmax()]
    pass
RANDOM = len(sys.argv) > 2
if RANDOM:
    lines = ["", "## Simple random split of the same cleaned data (for comparison)"]
else:
    lines = [f"# Split leakage check ({N:,} random test examples vs all train texts)", "", "## Our careful split"]
lines += [f"test examples with a train text >= {th:.2f} similar: {(best >= th).mean()*100:.1f}%"
          for th in (0.99, 0.95, 0.90, 0.80)] + [f"median best similarity: {round(float(np.median(best)), 3)}"]
print("\n".join(lines))
with open("reports/split_similarity.txt", "a" if RANDOM else "w") as fh:
    fh.write("\n".join(lines) + "\n")
order = np.argsort(-best)
for k in list(order[:6]) + list(order[int(N*0.05):int(N*0.05)+3]):
    print(f"\n[{best[k]:.3f}] TEST : {test[k][:105]}\n        TRAIN: {train[arg[k]][:105]}")
