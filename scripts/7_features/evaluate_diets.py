"""Phase 7, step 7: how well do the DIET checks work?  (VALIDATION lists only; test split stays untouched.)

Answer keys (none is perfect, said in the report):
  A. Open Food Facts' own analysis tags (en:vegan / en:non-vegan / en:maybe-vegan, en:vegetarian / ...).
     OFF computes them from the SAME text with the SAME taxonomy -> this is agreement with OFF, not truth.
     OFF's vegetarian allows egg -> compared with our EGGETARIAN.
  B. Labels printed on the pack (labels_tags: en:vegan, en:vegetarian, en:halal): claims by the maker, a more
     independent check. A product sold as vegan that we call AVOID is probably OUR false alarm (or a wrong tag).
Also: how often each diet is green/yellow/red, and WHICH words cause the yellow (so the student can decide
which general words to ignore, as with sugar).

Run:     .venv/bin/python scripts/7_features/evaluate_diets.py
Output:  reports/diet_results.md, reports/diet_caution_words.csv
         (first run also extracts data/raw/off_diet_tags.parquet from the big CSV, ~3 min)
"""
from collections import Counter

import duckdb
import pandas as pd

from label_checker.data import ROOT
from label_checker.diets import DIET_KEYS, build_diet, check_diet
from label_checker.parser import parse

CSV_GZ = ROOT / "data" / "raw" / "en.openfoodfacts.org.products.csv.gz"
TAGS = ROOT / "data" / "raw" / "off_diet_tags.parquet"


def extract_tags(con):
    if TAGS.exists():
        return
    print("Extracting diet tags from the Open Food Facts CSV (once)...", flush=True)
    con.sql(f"""COPY (
        SELECT code, ingredients_analysis_tags AS analysis, labels_tags AS labels
        FROM read_csv('{CSV_GZ}', delim='\\t', header=true, quote='', escape='', all_varchar=true,
                      strict_mode=false, ignore_errors=true)
        WHERE code IN (SELECT code FROM read_parquet('{ROOT / "data/processed/clean.parquet"}'))
    ) TO '{TAGS}' (FORMAT parquet)""")


def load(con) -> pd.DataFrame:
    return con.sql(f"""
        SELECT c.text_group, c.code, c.is_india, c.ingredients_text AS text,
               coalesce(t.analysis, '') AS analysis, coalesce(t.labels, '') AS labels
        FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
        JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
        LEFT JOIN (SELECT code, any_value(analysis) analysis, any_value(labels) labels
                   FROM read_parquet('{TAGS}') GROUP BY code) t USING (code)
        WHERE s.split = 'validation' ORDER BY c.text_group
    """).df()


def pct(a, b):
    return f"{a:,}/{b:,} ({100 * a / b:.1f}%)" if b else "0/0"


def main():
    con = duckdb.connect()
    con.sql("SET enable_progress_bar = false")
    extract_tags(con)
    df = load(con)
    print(f"{len(df):,} validation lists", flush=True)
    diets = {k: build_diet(k) for k in DIET_KEYS}
    status = {k: [] for k in DIET_KEYS}
    caution_any = {k: Counter() for k in DIET_KEYS}       # word appears in a yellow result
    caution_only = {k: Counter() for k in DIET_KEYS}      # word is the ONLY reason for a yellow result
    avoid_words = {k: Counter() for k in DIET_KEYS}
    for i, text in enumerate(df.text):
        p = parse(text)
        for k, d in diets.items():
            r = check_diet(p, d)
            status[k].append(r.status)
            if r.status == "CAUTION":
                words = {w for kind, w, _ in r.findings if kind == "caution"}
                caution_any[k].update(words)
                if len(words) == 1 and all(kind == "caution" for kind, _, _ in r.findings):
                    caution_only[k].update(words)
            elif r.status == "AVOID":
                avoid_words[k].update({w for kind, w, _ in r.findings if kind == "avoid"})
        if (i + 1) % 10000 == 0:
            print(f"  {i + 1:,}", flush=True)
    for k in DIET_KEYS:
        df[k] = status[k]

    rows = []
    for k in DIET_KEYS:
        for w, n in caution_any[k].most_common():
            rows.append({"diet": k, "word": w, "yellow_lists_with_word": n, "only_reason": caution_only[k][w],
                         "share_of_all_lists": round(n / len(df), 4)})
    pd.DataFrame(rows).to_csv(ROOT / "reports" / "diet_caution_words.csv", index=False)
    report(df, caution_any, caution_only, avoid_words)


def report(df, caution_any, caution_only, avoid_words):
    n = len(df)
    L = ["# Diets: results (VALIDATION, " + f"{n:,} English ingredient lists)", "",
         "Script: `scripts/7_features/evaluate_diets.py`. Rules: `reference/DIET_RULEBOOK.md`.", "",
         "## 1. How often each colour is shown", "", "| Diet | Red (AVOID) | Yellow (CAUTION) | Green (SAFE) |",
         "|---|---|---|---|"]
    for k in DIET_KEYS:
        c = df[k].value_counts()
        L.append(f"| {k} | {100 * c.get('AVOID', 0) / n:.1f}% | {100 * c.get('CAUTION', 0) / n:.1f}% | "
                 f"{100 * c.get('SAFE', 0) / n:.1f}% |")

    L += ["", "## 2. Against Open Food Facts' analysis tags (same text + same taxonomy: agreement, not truth)", ""]
    # whole tags only: "en:vegan" must not match "en:vegan-status-unknown" (review 2026-11-27)
    tags = df.analysis.str.split(",")
    has = lambda tag: tags.map(lambda t: tag in t)          # noqa: E731
    for ours, neg, posi, name in [("vegan", "en:non-vegan", "en:vegan", "vegan"),
                                  ("eggetarian", "en:non-vegetarian", "en:vegetarian", "vegetarian (OFF allows egg)")]:
        bad, good = df[has(neg)], df[has(posi) & ~has(neg)]
        L += [f"**{name}** (ours: {ours})", "",
              f"- OFF says NOT {name}: {len(bad):,} lists. We warn (red or yellow): "
              f"{pct(int((bad[ours] != 'SAFE').sum()), len(bad))}; red: {pct(int((bad[ours] == 'AVOID').sum()), len(bad))}.",
              f"- OFF says {name}: {len(good):,} lists. We say green: {pct(int((good[ours] == 'SAFE').sum()), len(good))}; "
              f"red: {pct(int((good[ours] == 'AVOID').sum()), len(good))}.", ""]
    missed = df[has("en:non-vegan") & (df.vegan == "SAFE")]
    if len(missed):
        L += ["Examples OFF calls non-vegan but we call green (first 8):", ""]
        L += [f"- `{t[:160]}`" for t in missed.text.head(8)] + [""]

    L += ["## 3. Against claims printed on the pack (labels_tags; made by the maker)", "",
          "| Pack says | Lists | Our diet | Red | Yellow | Green |", "|---|---|---|---|---|---|"]
    for tag, ours in [("en:vegan", "vegan"), ("en:vegetarian", "eggetarian"), ("en:halal", "halal")]:
        sub = df[df.labels.str.contains(tag, regex=False)]
        if len(sub):
            c = sub[ours].value_counts()
            L.append(f"| {tag} | {len(sub):,} | {ours} | {pct(int(c.get('AVOID', 0)), len(sub))} | "
                     f"{pct(int(c.get('CAUTION', 0)), len(sub))} | {pct(int(c.get('SAFE', 0)), len(sub))} |")
    for tag, ours in [("en:vegan", "vegan"), ("en:halal", "halal")]:
        red = df[df.labels.str.contains(tag, regex=False) & (df[ours] == "AVOID")]
        if len(red):
            L += ["", f"Pack says {tag} but we say red (first 6, to read by hand):", ""]
            L += [f"- `{t[:160]}`" for t in red.text.head(6)]

    L += ["", "## 4. Words that cause YELLOW (top 15 per diet)", "",
          "'only reason' = the list would be green without this word. Full list: `reports/diet_caution_words.csv`.", ""]
    for k in DIET_KEYS:
        L += [f"**{k}**", "", "| Word | Yellow lists with it | Only reason |", "|---|---|---|"]
        L += [f"| {w} | {c:,} ({100 * c / n:.1f}%) | {caution_only[k][w]:,} |" for w, c in caution_any[k].most_common(15)]
        L.append("")
    L += ["## 5. Words that cause RED (top 10 per diet, to spot wrong rules)", ""]
    for k in DIET_KEYS:
        L.append(f"- **{k}:** " + ", ".join(f"{w} ({c:,})" for w, c in avoid_words[k].most_common(10)))
    (ROOT / "reports" / "diet_results.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
