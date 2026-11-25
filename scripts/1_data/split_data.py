"""Phase 1, step 4: split the clean data into train / validation / test, CAREFULLY.

Why three parts?
  * train      (80%): the examples the model learns from.
  * validation (10%): used while building, to compare ideas and tune settings.
  * test       (10%): looked at only at the very end, to get an honest final score.
  If we tuned on the test set, we would slowly "fit" it and our final score would be too optimistic.

This is NOT a simple random split. Four protections:
  1. Near-copies stay together. Texts that are the same after ignoring numbers, %, punctuation
     and word order ("Peanuts, salt" vs "Salt, peanuts (98%)") always go to the same part.
  1b. Almost-identical texts (>= 97% similar letter patterns, e.g. "..., and colored with annatto"
     vs "..., colored with annatto") also stay together. Pairs come from find_near_duplicates.py.
  2. Brand-held-out. All products of one brand go to the same part, because brands reuse their
     wording. EXCEPTION: a text sold under 2+ brands does not link those brands together
     (otherwise brands chain into one group holding ~47% of the data). Such a text is still
     never split; it simply moves as one unit. Measured share of these: see the summary.
  2b. Units bigger than 0.5% of the data always go to train (so no single brand chain fills the test).
  3. Fair share of every allergen in every part ("multi-label stratification"), so the test
     has enough shellfish/sesame/fish examples to measure.
  4. Repeatable: fixed random seed, same result every run (checked at the end).

Run:     .venv/bin/python scripts/1_data/split_data.py
Output:  data/processed/splits.parquet   (text_group -> split)
         reports/split_summary.csv       (allergen counts per part)
         reports/split_checks.txt        (leakage and repeatability checks)
"""
import collections
import hashlib
import random

import duckdb
import pandas as pd

from label_checker.data import ALLERGEN_TAGS, ROOT

PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
SPLITS = {"train": 0.8, "validation": 0.1, "test": 0.1}
SEED = 42
LABELS = [f"contains_{n}" for n in ALLERGEN_TAGS] + [f"may_contain_{n}" for n in ALLERGEN_TAGS]

con = duckdb.connect()
con.sql("SET enable_progress_bar = false")


def load():
    groups = con.sql(f"""
        SELECT text_group, is_india,
               array_to_string(list_sort(list_distinct(regexp_extract_all(lower(ingredients_text), '[a-z]+'))), ' ') AS near_key,
               {", ".join(LABELS)}
        FROM read_parquet('{PROCESSED / "clean.parquet"}') ORDER BY text_group
    """).df()
    members = con.sql(f"""
        SELECT text_group, brand FROM read_parquet('{PROCESSED / "group_members.parquet"}')
        WHERE brand IS NOT NULL ORDER BY text_group, brand
    """).fetchall()
    return groups, members


def build_units(groups, members):
    """Union-find: link examples that must stay together. Returns unit id per example."""
    n = len(groups)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        a, b = find(a), find(b)
        if a != b:
            parent[max(a, b)] = min(a, b)

    # Protection 1: near-copies together
    first = {}
    for i, key in enumerate(groups["near_key"]):
        if key in first:
            union(i, first[key])
        else:
            first[key] = i

    # Protection 1b: almost-identical texts together (pairs >= 97% similar, from find_near_duplicates.py)
    pairs = con.sql(f"SELECT text_group_a, text_group_b FROM read_parquet('{PROCESSED / 'near_duplicate_pairs.parquet'}')").fetchall()
    idx = {g: i for i, g in enumerate(groups["text_group"])}
    for a, b in pairs:
        union(idx[a], idx[b])

    # Protection 2: brands together (only via texts sold under exactly one brand)
    near_id = groups["near_key"].map({k: j for j, k in enumerate(first)}).tolist()
    brands_per_near = collections.defaultdict(set)
    for g, b in members:
        brands_per_near[near_id[idx[g]]].add(b)
    shared = [len(brands_per_near[near_id[i]]) > 1 for i in range(n)]
    first_brand = {}
    for g, b in members:
        i = idx[g]
        if shared[i]:
            continue
        if b in first_brand:
            union(i, first_brand[b])
        else:
            first_brand[b] = i
    return [find(i) for i in range(n)], shared


def stratify(groups, unit):
    """Iterative stratification on units: the rarest allergen is placed first, each unit goes to
    the part that most 'needs' that allergen. Based on Sechidis et al. (2011), adapted to groups."""
    rng = random.Random(SEED)
    units = collections.defaultdict(list)
    for i, u in enumerate(unit):
        units[u].append(i)
    y = groups[LABELS].to_numpy(dtype=int)
    unit_counts = {u: y[rows].sum(axis=0) for u, rows in units.items()}
    unit_size = {u: len(rows) for u, rows in units.items()}

    totals = y.sum(axis=0)
    need = {s: [r * t for t in totals] for s, r in SPLITS.items()}            # per label
    need_size = {s: r * len(groups) for s, r in SPLITS.items()}               # overall
    assignment = {}
    remaining = set(units)

    # Very big units (> 0.5% of all examples) always go to train. If one landed in test,
    # a single chain of brands would make up most of the test set.
    for u in sorted(remaining):
        if unit_size[u] > 0.005 * len(groups):
            assignment[u] = "train"
            for j, c in enumerate(unit_counts[u]):
                need["train"][j] -= c
            need_size["train"] -= unit_size[u]
    remaining -= set(assignment)

    def place(u, label_idx):
        best = max(SPLITS, key=lambda s: (need[s][label_idx] if label_idx is not None else 0,
                                          need_size[s], rng.random()))
        assignment[u] = best
        for j, c in enumerate(unit_counts[u]):
            need[best][j] -= c
        need_size[best] -= unit_size[u]
        remaining.discard(u)

    while True:
        left = [sum(unit_counts[u][j] for u in remaining) for j in range(len(LABELS))]
        candidates = [j for j in range(len(LABELS)) if left[j] > 0]
        if not candidates:
            break
        j = min(candidates, key=lambda k: left[k])                            # rarest label first
        todo = sorted((u for u in remaining if unit_counts[u][j] > 0),
                      key=lambda u: (-unit_size[u], u))
        for u in todo:
            place(u, j)
    for u in sorted(remaining, key=lambda u: (-unit_size[u], u)):          # units with no allergen
        place(u, None)
    return [assignment[u] for u in unit]


def run():
    groups, members = load()
    unit, shared = build_units(groups, members)
    split = stratify(groups, unit)
    return groups, members, unit, shared, split


groups, members, unit, shared, split = run()
groups["unit"], groups["split"], groups["shared_across_brands"] = unit, split, shared

# ---------------- checks ----------------
lines = []
def check(msg):
    print(msg); lines.append(msg)

check(f"Examples: {len(groups):,}   units that must stay together: {len(set(unit)):,}   "
      f"largest unit: {pd.Series(unit).value_counts().iloc[0]:,} examples")
check(f"Examples whose text is sold under 2+ brands (not brand-linked, moved as one unit): "
      f"{sum(shared):,} ({100 * sum(shared) / len(groups):.1f}%)")
sizes = groups["split"].value_counts()
check("Sizes: " + ", ".join(f"{s} {sizes[s]:,} ({100 * sizes[s] / len(groups):.1f}%)" for s in SPLITS))

# leakage checks (each must be 0)
for col, name in [("text_group", "identical text"), ("near_key", "near-copy text")]:
    per = groups.groupby(col)["split"].nunique()
    check(f"LEAK CHECK {name} in 2+ parts: {(per > 1).sum()}  (must be 0)")
pairs = con.sql(f"SELECT text_group_a, text_group_b FROM read_parquet('{PROCESSED / 'near_duplicate_pairs.parquet'}')").df()
where = dict(zip(groups["text_group"], groups["split"]))
crossing = sum(where[a] != where[b] for a, b in zip(pairs.text_group_a, pairs.text_group_b))
check(f"LEAK CHECK 97%-similar pairs in different parts: {crossing}  (must be 0; {len(pairs):,} pairs)")
m = pd.DataFrame(members, columns=["text_group", "brand"]).merge(
    groups[["text_group", "split", "shared_across_brands"]], on="text_group")
brand_parts = m[~m.shared_across_brands].groupby("brand")["split"].nunique()
check(f"LEAK CHECK brands in 2+ parts (excluding multi-brand texts): {(brand_parts > 1).sum()}  (must be 0)")
brand_any = m.groupby("brand")["split"].nunique()
check(f"Info: brands in 2+ parts when multi-brand texts are counted too: {(brand_any > 1).sum():,} "
      f"of {len(brand_any):,} brands")

# repeatability check: run everything again and compare
_, _, _, _, split2 = run()
same = split == split2
check(f"REPEAT CHECK second run gives identical split: {same}  (must be True)")
digest = hashlib.md5("".join(f"{g}{s}" for g, s in zip(groups["text_group"], split)).encode()).hexdigest()
check(f"Split fingerprint (md5): {digest}")

# allergen balance table
rows = []
for lab in LABELS:
    row = {"label": lab}
    total = groups[lab].sum()
    for s in SPLITS:
        c = int(groups.loc[groups.split == s, lab].sum())
        row[s] = c
        row[f"{s}_%"] = round(100 * c / total, 1) if total else 0
    rows.append(row)
summary = pd.DataFrame(rows)
india = groups[groups.is_india].split.value_counts()
check("India examples per part: " + ", ".join(f"{s} {india.get(s, 0):,}" for s in SPLITS))

groups[["text_group", "split"]].to_parquet(PROCESSED / "splits.parquet", index=False)
summary.to_csv(REPORTS / "split_summary.csv", index=False)
(REPORTS / "split_checks.txt").write_text("\n".join(lines) + "\n")
print()
print(summary.to_string(index=False))
