"""Phase 3, step 2: train the ML model (TF-IDF + Logistic Regression) on the TRAIN split.

* Input text is cleaned with the same `normalise()` as the rule checker, cut to 2,000 characters.
* One third of training texts are DAMAGED with simulated OCR noise (2-10% of letters), so the model sees
  what "5oy a" or "wehy" look like and still learns they mean soy / milk.
* TF-IDF on character pieces of 2-5 letters (char_wb = pieces inside words, so "whey" gives "wh", "whe", "hey"...).
  Pieces seen in fewer than 5 training texts are ignored.
* One Logistic Regression per allergen ("does this list CONTAIN milk?"), class_weight="balanced" so rare allergens
  (e.g. shellfish, ~1% of products) get extra weight, which pushes the model towards recall.
* TRAINING METHOD: stochastic gradient descent (SGDClassifier with loss="log_loss" = logistic regression).
  The first attempt used the "liblinear" solver: it took 51 min (milk), then ~4.5 hours each for egg and peanut
  on 390k texts and was stopped. SGD trains the same kind of model by passing over the data a few times.
* The TF-IDF matrix is cached in models/ so it is only computed once.
* Labels = Open Food Facts "contains" (majority-voted). Validation/test are NOT touched here.

Run:     .venv/bin/python scripts/3_ml/train_ml.py [allergen ...]   (no names = all 9)
Output:  models/ml_model.joblib  (vectorizer + models; not in git, rebuild with this script)
"""
import random
import resource
import sys
import time

import duckdb
import joblib
import numpy as np
import scipy.sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import SGDClassifier

from label_checker.allergens import CORE_KEYS
from label_checker.data import ROOT
from label_checker.ocr_noise import add_ocr_noise
from label_checker.parser import normalise

SEED, NOISY_SHARE, MAX_CHARS = 42, 1 / 3, 2000
MODELS = ROOT / "models"
OUT, CACHE_X, CACHE_VEC, CACHE_Y = (MODELS / "ml_model.joblib", MODELS / "train_X.npz",
                                     MODELS / "vectorizer.joblib", MODELS / "train_y.parquet")
MODELS.mkdir(exist_ok=True)
start = time.time()


def log(msg):
    mem = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9
    print(f"[{time.time() - start:5.0f}s | peak memory {mem:.1f} GB] {msg}", flush=True)


# ---- Step A: text -> TF-IDF numbers (cached) ----
if CACHE_X.exists() and CACHE_VEC.exists() and CACHE_Y.exists():
    X, vec = sp.load_npz(CACHE_X), joblib.load(CACHE_VEC)
    import pandas as pd
    y_all = pd.read_parquet(CACHE_Y)
    log(f"loaded cached TF-IDF matrix {X.shape[0]:,} x {X.shape[1]:,}")
else:
    con = duckdb.connect()
    con.sql("SET enable_progress_bar = false")
    df = con.sql(f"""
        SELECT c.ingredients_text, {", ".join(f"c.contains_{k}" for k in CORE_KEYS)}
        FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
        JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
        WHERE s.split = 'train' ORDER BY c.text_group
    """).df()
    log(f"loaded {len(df):,} train examples")
    rng = random.Random(SEED)
    texts = []
    for t in df.ingredients_text:
        t = normalise(t)[:MAX_CHARS]
        if rng.random() < NOISY_SHARE:
            t = add_ocr_noise(t, rng.uniform(0.02, 0.10), rng)
        texts.append(t)
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=5, sublinear_tf=True, dtype=np.float32)
    X = vec.fit_transform(texts).tocsr()
    del texts
    y_all = df[[f"contains_{k}" for k in CORE_KEYS]]
    sp.save_npz(CACHE_X, X, compressed=False)
    joblib.dump(vec, CACHE_VEC)
    y_all.to_parquet(CACHE_Y)
    log(f"TF-IDF matrix {X.shape[0]:,} x {X.shape[1]:,} computed and cached")

# ---- Step B: one logistic regression per allergen ----
wanted = [k for k in sys.argv[1:]] or list(CORE_KEYS)
models = joblib.load(OUT)["models"] if OUT.exists() else {}
for k in wanted:
    t0 = time.time()
    y = y_all[f"contains_{k}"].to_numpy(dtype=bool)
    m = SGDClassifier(loss="log_loss", penalty="l2", alpha=2e-6, class_weight="balanced",
                      max_iter=20, tol=1e-4, random_state=SEED)
    m.fit(X, y)
    models[k] = m
    log(f"trained {k:<13} in {time.time() - t0:.0f}s ({m.n_iter_} passes, positives in train: {y.sum():,})")
    joblib.dump({"vectorizer": vec, "models": models, "max_chars": MAX_CHARS, "seed": SEED,
                 "noisy_share": NOISY_SHARE, "method": "SGDClassifier(log_loss)"}, OUT, compress=3)
log(f"saved {OUT} with models for: {sorted(models)}")
