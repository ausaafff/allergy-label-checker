"""Builds notebooks/02_data_quality.ipynb.

Run:  .venv/bin/python scripts/1_data/make_quality_notebook.py
Then: .venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/02_data_quality.ipynb
(Run scripts/1_data/clean_data.py first.)
"""
from pathlib import Path

import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = []

cells.append(md("""# 02 · Data quality: how we cleaned the data, and what is still imperfect

A model learns whatever is in its data, mistakes included. So before training anything, we
**measured** every data problem we could find and fixed what we could. The cleaning is done by
`scripts/1_data/clean_data.py`; this notebook shows the **results** and **real examples** of each rule.

**Words used here**
- **Duplicate**: the same ingredient text on several products (e.g. one recipe sold under many barcodes).
- **Leakage**: when test examples (or copies of them) are also in the training data. The model
  has "seen the answers", so its test score looks better than it really is.
- **Majority vote**: when copies disagree, take the answer most of them give.
- **INCI**: the official naming system for cosmetic ingredients (e.g. *aqua*, *parfum*)."""))

cells.append(code("""import pandas as pd

from label_checker.data import ALLERGEN_TAGS, COSMETIC_WORDS, ROOT, connect

pd.set_option("display.max_colwidth", 140)
CLEAN = ROOT / "data" / "processed" / "clean.parquet"
CONFLICTS = ROOT / "data" / "processed" / "conflicts.parquet"
LANGID = ROOT / "data" / "processed" / "langid.parquet"
con = connect()"""))

cells.append(md("## 1. What each cleaning rule removed"))
cells.append(code("""steps = pd.read_csv(ROOT / "reports" / "cleaning_counts.csv")
steps["removed"] = (-steps["examples_left"].diff()).fillna(0).astype(int)
steps["examples_left"] = steps["examples_left"].map("{:,}".format)
steps["removed"] = steps["removed"].map(lambda v: f"{v:,}" if v else "")
steps[["step", "examples_left", "removed", "note"]].fillna("")"""))

cells.append(md("""**How to read this:** we start with every product and apply the rules in order. Rule 4 does not
throw away information. It merges products with *identical* ingredient text into **one example**, so the
same text can never appear in both training and test data."""))

cells.append(md("""## 2. Examples of what each rule did

### Rule 1b: placeholder text
The single most common "ingredient list" in the whole database was the word **undefined**. It is a
software bug in some upload app, not an ingredient. We remove exact placeholder texts like this."""))
cells.append(code("""con.sql('''
    SELECT trim(lower(ingredients_text)) AS text, count(*) AS products FROM products
    WHERE lower(trim(ingredients_text)) IN ('undefined', 'null', 'none', 'n/a', 'unknown', 'no visible')
    GROUP BY 1 ORDER BY 2 DESC
''').df()"""))

cells.append(md("""### Rule 2: not English
- **Lists with 4+ words:** English if a free language detector (**py3langid**, limited to languages found on food
  labels) says English, **or** our word test passes (≥ 2 English food words and no foreign ones).
- **Lists with 1–3 words** ("Milk", "Almonds."): the detector cannot judge a single word (it called "milk"
  Turkish!). So we **learn** a list of English food words from the long lists, and a short list counts as
  English only if **every** word is on it. This keeps "Milk" and drops "Milch" or "Lait".

Examples of lists that were removed as not English:"""))
cells.append(code("""con.sql(f'''
    SELECT l.detected_lang, substr(p.ingredients_text, 1, 110) AS ingredients_start
    FROM products p JOIN read_parquet('{LANGID}') l USING (code)
    WHERE NOT (l.detected_lang = 'en' OR (p.en_hits >= 2 AND p.other_hits = 0))
      AND len(regexp_extract_all(lower(p.ingredients_text), '[a-z]+')) >= 4
      AND hash(p.code) % 5000 = 1
    ORDER BY p.code LIMIT 8
''').df()"""))
cells.append(md("Short lists that were **kept**, with their allergen labels (one row per distinct text):"))
cells.append(code("""con.sql(f'''
    SELECT ingredients_text, n_products, contains_milk AS milk, contains_tree_nuts AS tree_nuts,
           contains_peanut AS peanut, contains_wheat_gluten AS gluten, contains_sesame AS sesame
    FROM read_parquet('{CLEAN}')
    WHERE trim(regexp_replace(lower(ingredients_text), '[^a-z]+', ' ', 'g'))
          IN ('milk', 'almonds', 'peanuts', 'wheat flour', 'sesame seeds', 'walnuts', 'cashews')
    ORDER BY n_products DESC
''').df()"""))

cells.append(md("""### Rule 2b: cosmetics and toiletries
Some volunteers add shampoo, creams or toothpaste to the *food* database. A list with **2 or more**
cosmetic-only words (like *aqua*, *parfum*, *dimethicone*) is removed. We use only words that never appear
in food: *titanium dioxide*, for example, is also a food colouring, so it is **not** on the list."""))
cells.append(code("""con.sql(f'''
    SELECT substr(p.ingredients_text, 1, 110) AS ingredients_start
    FROM products p JOIN read_parquet('{LANGID}') l USING (code)
    WHERE (l.detected_lang = 'en' OR (p.en_hits >= 2 AND p.other_hits = 0))
      AND len(regexp_extract_all(lower(p.ingredients_text), '{COSMETIC_WORDS}')) >= 2
      AND hash(p.code) % 300 = 2
    ORDER BY p.code LIMIT 6
''').df()"""))

cells.append(md("### Rule 4: duplicates (the most repeated ingredient texts)"))
cells.append(code("""con.sql(f'''
    SELECT n_products AS products_with_this_exact_text, substr(ingredients_text, 1, 90) AS ingredients_start
    FROM read_parquet('{CLEAN}') ORDER BY n_products DESC LIMIT 8
''').df()"""))

cells.append(md("""### Rule 5: disagreeing labels → majority vote
When products with identical text disagree, each allergen gets the **majority** answer:
YES if ≥ ⅔ of the products say yes, NO if ≤ ⅓. Example: 601 products say just "almonds"; all say tree nuts,
but 4 also say milk → tree nuts YES, milk NO.

If there is **no clear majority** (between ⅓ and ⅔), we cannot tell which answer is right, so the group is
removed and saved in `conflicts.parquet`. Below: the biggest unclear groups. Each line is one product; all
lines in a group have the same text."""))
cells.append(code("""print(pd.read_csv(ROOT / "reports" / "cleaning_counts.csv").iloc[-1]["note"])
con.sql(f'''
    SELECT text_group[:8] AS grp, n_products, contains_peanut AS peanut, contains_milk AS milk,
           contains_tree_nuts AS tree_nuts, substr(ingredients_text, 1, 60) AS ingredients_start
    FROM read_parquet('{CONFLICTS}')
    WHERE text_group IN (SELECT text_group FROM read_parquet('{CONFLICTS}')
                         GROUP BY text_group ORDER BY max(n_products) DESC, text_group LIMIT 3)
    ORDER BY n_products DESC, text_group, code
    LIMIT 14
''').df()"""))
cells.append(md("""Look at the pattern: in these groups the disagreement is a **missing** tag (e.g. a peanut product where
about half the copies have no peanut tag), not an extra one. Missing tags are the most common kind of label
noise in this data."""))

cells.append(md("## 3. The clean data: how often each allergen appears"))
cells.append(code("""total = con.sql(f"SELECT count(*) FROM read_parquet('{CLEAN}')").fetchall()[0][0]
rows = []
for name in ALLERGEN_TAGS:
    c, m = con.sql(f"SELECT sum(contains_{name}::int), sum(may_contain_{name}::int) FROM read_parquet('{CLEAN}')").fetchall()[0]
    rows.append({"allergen": name, "contains": c, "contains_%": round(100 * c / total, 2),
                 "may_contain_only": m, "may_contain_%": round(100 * m / total, 2)})
print(f"Clean examples: {total:,}")
pd.DataFrame(rows).sort_values("contains", ascending=False).reset_index(drop=True)"""))

cells.append(md("""`may_contain_only` counts products where the allergen is **only** a "may contain" warning. If it is also an
ingredient, it counts as `contains` (AVOID beats CAUTION)."""))

cells.append(md("""## 4. Checking the result by reading it
Numbers alone can hide problems, so we **read** 100 random rows of the cleaned data, three times. The review
was done by Claude (an AI), not a human. Full details are in `reports/manual_sample_review.md`.

| Problem | Sample 1 (early) | Sample 2 (after cosmetics rule) | Sample 3 (final data) |
|---|---|---|---|
| Not English | 0 / 100 | 1 / 100 | 0 / 100 |
| Cosmetics / toiletries | 4 / 100 | 0 / 100 | 0 / 100 |
| No real ingredient list | 3 / 100 | 3 / 100 | 3 / 100 |

Sample 1 is how we **discovered** the cosmetics problem. Each later sample was drawn fresh after the fixes.
100 rows is small, so these are rough estimates.

## 5. What is still imperfect (be honest about it)
- **Label noise remains.** Some allergen tags are missing (notebook 01: ~5% of clear-milk lists had no milk
  tag). We cannot fix this automatically without inventing labels, so we don't.
- **Open Food Facts' labels miss some hidden names**: e.g. "Tahini" (made from sesame) has **no** sesame tag.
- **Labels come mostly from Open Food Facts' own program**, which reads the same text. Scores against them
  measure *agreement with Open Food Facts*. That is why we will also build an **AI-checked reference set**.
- **~3% of rows are probably not real ingredient lists** (junk OCR, marketing text, nutrition tables).
- **Short lists with unusual words** can still be lost by the English rule.
- **"Correct" means "what the label says"**, not what is physically in the food."""))

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
out = Path(__file__).resolve().parents[2] / "notebooks" / "02_data_quality.ipynb"
nbf.write(nb, out)
print(f"Wrote {out}")
