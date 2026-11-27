"""Builds notebooks/01_explore_data.ipynb (the notebook text lives here so it is easy to review).

Run:  .venv/bin/python scripts/1_data/make_explore_notebook.py
Then: .venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/01_explore_data.ipynb
"""
from pathlib import Path

import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = []

cells.append(md("""# 01 · Exploring the Open Food Facts data

**Goal:** understand our data before building anything. We answer four questions:
1. How many products are there, and how many have an ingredient list?
2. Which ingredient lists are in English?
3. How often does each of our 9 allergens appear?
4. What do messy, real examples look like, and what is **label noise**?

**Words used here**
- **Parquet**: a compressed table file that is fast to read (our data is in `data/raw/off_products.parquet`).
- **DuckDB**: a tool that runs SQL questions (like *"count the rows where…"*) directly on big files, without loading them all into memory.
- **View**: a saved DuckDB question we can reuse by name, like a shortcut.
- **Tag**: a label Open Food Facts attaches to a product, e.g. `milk` in the `allergens_en` column means "contains milk"."""))

cells.append(code("""import matplotlib.pyplot as plt
import pandas as pd

from label_checker.data import ALLERGEN_TAGS, connect

pd.set_option("display.max_colwidth", 160)
con = connect()   # creates the views `products` and `english_ingr`
print("Connected. Views ready: products, english_ingr")"""))

cells.append(md("""## 1. How many products? How many have ingredients?
We have **every** product in Open Food Facts. Many were added by volunteers who only typed a barcode and name, so not all have ingredient lists."""))

cells.append(code("""overview = con.sql('''
    SELECT
        count(*)                                        AS all_products,
        count(*) FILTER (WHERE has_ingredients)         AS with_ingredient_list,
        count(*) FILTER (WHERE is_india)                AS sold_in_india,
        count(*) FILTER (WHERE is_india AND has_ingredients) AS india_with_ingredient_list
    FROM products
''').df().T.rename(columns={0: "count"})
overview["count"] = overview["count"].map("{:,}".format)
overview"""))

cells.append(md("""## 2. Which ingredient lists are in English?
Our app only reads **English** labels, but this file has no "language" column. So we use a simple test:
count common English food words (*sugar, salt, flour, milk, and…*) and common French/German/Spanish/Italian/Dutch
food words (*sucre, zucker, harina, und…*). A list "looks English" if it has **at least 2 English words and more
English words than foreign ones**.

To check our test, we compare it with another hint: the language Open Food Facts gave the **ingredients photo**."""))

cells.append(code("""english_total = con.sql("SELECT count(*) FROM english_ingr").fetchall()[0][0]
english_india = con.sql("SELECT count(*) FROM english_ingr WHERE is_india").fetchall()[0][0]
print(f"Ingredient lists that look English: {english_total:,}  (India: {english_india:,})")

check = con.sql('''
    SELECT photo_lang AS photo_language_tag,
           count(*) AS products,
           round(100 * avg((en_hits >= 2 AND en_hits > other_hits)::int), 1) AS pct_our_test_says_english
    FROM products
    WHERE has_ingredients AND photo_lang IN ('en','fr','de','es','it','nl')
    GROUP BY 1 ORDER BY products DESC
''').df()
check"""))

cells.append(md("""Our test says "English" for most products whose photo is tagged `en`, and rarely for other languages. Below are
real products where the two **disagree**. Read them: often *our test is right and the photo tag is wrong*.
That is our first taste of label noise."""))

cells.append(code("""con.sql('''
    SELECT photo_lang, en_hits, other_hits, substr(ingredients_text, 1, 120) AS ingredients_start
    FROM products
    WHERE has_ingredients AND (
          (photo_lang = 'fr' AND en_hits >= 2 AND en_hits > other_hits)
       OR (photo_lang = 'en' AND NOT (en_hits >= 2 AND en_hits > other_hits)))
      AND hash(code) % 1000 = 7      -- a fixed, repeatable "random" pick
    ORDER BY code LIMIT 8
''').df()"""))

cells.append(md("""## 3. How often does each allergen appear?
Open Food Facts stores two kinds of allergen information:
- **contains** (`allergens_en` column): the allergen is an ingredient → our app should say **AVOID**.
- **may contain** (`traces_en` column): the "may contain traces of…" warning → our app should say **CAUTION**.

We count both, among products with an English ingredient list."""))

cells.append(code("""rows = []
for name in ALLERGEN_TAGS:
    c, m = con.sql(f"SELECT sum(contains_{name}::int), sum(may_contain_{name}::int) FROM english_ingr").fetchall()[0]
    rows.append({"allergen": name, "contains": c, "may_contain": m,
                 "contains_%": round(100 * c / english_total, 2), "may_contain_%": round(100 * m / english_total, 2)})
freq = pd.DataFrame(rows).sort_values("contains", ascending=False).reset_index(drop=True)

none_tagged = con.sql("SELECT count(*) FROM english_ingr WHERE allergens_en IS NULL OR trim(allergens_en) = ''").fetchall()[0][0]
print(f"English products with NO 'contains' allergen tag at all: {none_tagged:,} of {english_total:,} "
      f"({100 * none_tagged / english_total:.1f}%)")
freq"""))

cells.append(code("""fig, ax = plt.subplots(figsize=(7, 3.8))
order = freq.sort_values("contains")
bars = ax.barh(order["allergen"], order["contains"], color="#3b6ea8", height=0.6)
ax.bar_label(bars, labels=[f"{v:,}" for v in order["contains"]], padding=4, fontsize=9, color="#333")
ax.set_title("English-label products tagged 'contains' each allergen", loc="left", fontsize=11)
ax.set_xlabel("number of products")
for side in ["top", "right"]:
    ax.spines[side].set_visible(False)
ax.grid(axis="x", color="#e5e5e5", linewidth=0.8)
ax.set_axisbelow(True)
ax.set_xlim(0, order["contains"].max() * 1.15)
plt.tight_layout()
plt.show()"""))

cells.append(md("""**What to notice:** the allergens are very **unbalanced**: milk and gluten are common, while shellfish and
sesame are rare. Rare allergens are harder to learn and harder to test, because we have fewer examples. Keep this in mind for Phase 3."""))

cells.append(md("""## 4. Messy real examples
Real labels are typed by volunteers or read by OCR (software that turns a photo into text), so they are messy.
Here are a few kinds of mess our parser in Phase 2 must survive."""))

cells.append(code("""def show(title, where, n=4):
    print(f"--- {title} ---")
    for (text,) in con.sql(f'''
        SELECT substr(ingredients_text, 1, 200) FROM english_ingr
        WHERE {where} AND hash(code) % 500 = 3 ORDER BY code LIMIT {n}
    ''').fetchall():
        print("  •", text.replace("\\n", " "))
    print()

# a) OCR damage: letters swapped for digits/symbols inside words (e.g. 'Proteln', 'mi1k')
show("a) Probably damaged by OCR", r"regexp_matches(ingredients_text, '[a-z][|0-9@][a-z]{2}') AND length(ingredients_text) > 60")
# b) ALL CAPITALS
show("b) ALL CAPITALS", "ingredients_text = upper(ingredients_text) AND length(ingredients_text) > 60")
# c) Open Food Facts marks allergens with underscores, e.g. _milk_
show("c) Allergens marked with _underscores_", "ingredients_text LIKE '%\\\\_%\\\\_%' ESCAPE '\\\\'")
# d) Nested brackets: ingredients inside ingredients
show("d) Nested brackets", "regexp_matches(ingredients_text, '\\\\([^)]*\\\\(')")"""))

cells.append(md("""## 5. What is "label noise"?
To check if our app is right, we compare its answer with the **label**: the "correct answer" stored in the data
(here: the allergen tags). **Label noise** means some of those "correct answers" are actually **wrong or missing**.

Below we measure it with real data. We search the ingredient text for words that **can only mean milk**
(*whey, casein, milk powder, skimmed milk, milk solids, whole milk*) and count products where Open Food Facts
**forgot** the `milk` tag."""))

cells.append(code("""milk_words = r"\\b(whey|casein|caseinate|milk powder|skimmed milk|skim milk|milk solids|whole milk)\\b"
noise = con.sql(f'''
    SELECT count(*) AS text_clearly_has_milk,
           count(*) FILTER (WHERE NOT contains_milk) AS but_no_milk_tag
    FROM english_ingr
    WHERE regexp_matches(lower(ingredients_text), '{milk_words}')
''').df()
noise["pct_missing_tag"] = (100 * noise.but_no_milk_tag / noise.text_clearly_has_milk).round(1)
noise"""))

cells.append(code("""con.sql(f'''
    SELECT allergens_en AS contains_tags, substr(ingredients_text, 1, 150) AS ingredients_start
    FROM english_ingr
    WHERE regexp_matches(lower(ingredients_text), '{milk_words}') AND NOT contains_milk
      AND hash(code) % 1000 = 11
    ORDER BY code LIMIT 6
''').df()"""))

cells.append(code("""wheat = con.sql('''
    SELECT count(*) AS text_says_wheat_flour,
           count(*) FILTER (WHERE NOT contains_wheat_gluten) AS but_no_gluten_tag
    FROM english_ingr
    WHERE regexp_matches(lower(ingredients_text), '\\\\bwheat flour\\\\b')
''').df()
wheat["pct_missing_tag"] = (100 * wheat.but_no_gluten_tag / wheat.text_says_wheat_flour).round(1)
wheat"""))

cells.append(md("""### A lesson we learned the hard way
At first we used the column called `allergens` and found that ~72% of milk products had **no** milk tag.
We checked a few products on the real Open Food Facts website and they **did** have the milk tag. The `allergens`
column only holds what volunteers typed by hand; the full list is in `allergens_en`. So **always double-check
a surprising number before believing it**. The numbers above use the correct column.

### Why label noise matters for us
- **For measuring:** if the "correct answer" is missing an allergen, our app may correctly say *"milk!"* and still be scored
  as **wrong**. So our scores will look **worse than reality** in some places. We will hand-check a small sample later
  to see how big this effect is.
- **For training (Phase 3):** a model learns from labels. Wrong labels teach it wrong lessons.
- **For safety:** an **empty** allergen tag does **not** mean "no allergens". Often it means *"nobody filled it in"*.
  That is one more reason our app must say **CAUTION** when it is unsure, and must never trust a missing tag as "safe".

## Summary
The numbers above all come from running this notebook on the real data. Next step: split the data into
**train / validation / test** sets."""))

nb = nbf.v4.new_notebook(cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}})
out = Path(__file__).resolve().parents[2] / "notebooks" / "01_explore_data.ipynb"
nbf.write(nb, out)
print(f"Wrote {out}")
