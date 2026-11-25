"""Phase 1, step 3: clean the data so it is fair and honest for training and testing.

Every rule records how many products it removes, saved to reports/cleaning_counts.csv.

Rules (in order):
  1. Keep products that have an ingredient list with at least 3 letters.
  1b. Remove placeholder text such as "undefined" (a bug in some upload apps).
  2. Keep lists that are English:
       - lists with 4+ words: language detector says English
                              OR (>= 2 English food words AND 0 foreign food words)
       - lists with 1-3 words ("Milk", "Almonds."): the detector cannot judge one word,
         so instead EVERY word must be an "English food word" = a word that is common
         in the long English lists and rare in the long non-English lists.
  2b. Remove cosmetics / toiletries (>= 2 cosmetic-only words, e.g. 'aqua', 'parfum').
  3. Remove duplicate barcodes (keep the most recently edited one).
  4. Group products whose ingredient text is identical after "normalising"
     (lowercase, punctuation -> spaces). Each group becomes ONE example, so the
     same text can never be in both train and test (prevents "leakage").
  5. If products in a group disagree on an allergen, take the MAJORITY answer
     (YES if >= 2/3 of products say yes, NO if <= 1/3). If there is no clear
     majority, drop the group; it is saved to data/processed/conflicts.parquet.
  6. Labels: if an allergen is in both "contains" and "may contain", it counts
     as "contains" only (AVOID beats CAUTION).

Run:     .venv/bin/python scripts/1_data/clean_data.py
Output:  data/processed/clean.parquet, data/processed/conflicts.parquet,
         data/processed/group_members.parquet (barcode + brand of every product per example),
         reports/cleaning_counts.csv
"""
import csv
import time

import pyarrow as pa
import pyarrow.parquet as pq
from py3langid.langid import MODEL_FILE, LanguageIdentifier

from label_checker.data import ALLERGEN_TAGS, COSMETIC_WORDS, ROOT, connect

PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
LANGID_FILE = PROCESSED / "langid.parquet"
PROCESSED.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

# Only choose between languages that really appear on food labels.
# (Without this, lists of chemical names like "dextrose, sodium..." get called Latin.)
LABEL_LANGUAGES = ["en", "fr", "de", "es", "it", "nl", "pt", "sv", "no", "nb", "da", "fi", "pl",
                   "cs", "sk", "ro", "hu", "hr", "sl", "bg", "ru", "uk", "el", "tr", "ar", "he",
                   "ja", "zh", "ko", "th", "id", "ms", "hi", "lt", "lv", "et", "ca"]

con = connect()
counts = []  # (step, products_left, note)


def record(step, n, note=""):
    counts.append((step, n, note))
    print(f"{step:<55} {n:>10,}  {note}")


record("0. All products", con.sql("SELECT count(*) FROM products").fetchall()[0][0])

# ---- Rule 1: has a real ingredient list ----
con.sql("""
    CREATE TEMP TABLE step1 AS
    SELECT * FROM products
    WHERE has_ingredients AND length(regexp_replace(ingredients_text, '[^A-Za-z]', '', 'g')) >= 3
""")
record("1. Has an ingredient list (>= 3 letters)", con.sql("SELECT count(*) FROM step1").fetchall()[0][0])

PLACEHOLDERS = ("undefined", "null", "none", "n/a", "na", "unknown", "no visible", "not visible",
                "ingredients", "ingredients:", "ingredient", "-", ".")
con.sql(f"DELETE FROM step1 WHERE lower(trim(ingredients_text)) IN {PLACEHOLDERS}")
record("1b. Placeholder text removed ('undefined', ...)", con.sql("SELECT count(*) FROM step1").fetchall()[0][0])

# ---- Rule 2: English (language detector runs in Python, in batches to save memory) ----
if not LANGID_FILE.exists():
    ident = LanguageIdentifier.from_model_file(MODEL_FILE)
    ident.set_languages([lang for lang in LABEL_LANGUAGES if lang in ident.nb_classes])
    cur = con.execute("SELECT code, ingredients_text FROM step1")
    codes, langs, done, start = [], [], 0, time.time()
    while batch := cur.fetchmany(50_000):
        for code, text in batch:
            codes.append(code)
            langs.append(ident.classify(text.lower())[0])
        done += len(batch)
        print(f"   language detection: {done:,} done ({time.time() - start:.0f}s)", flush=True)
    pq.write_table(pa.table({"code": codes, "detected_lang": langs}), LANGID_FILE)

con.sql(f"""
    CREATE TEMP TABLE with_lang AS
    SELECT s.*, l.detected_lang,
           regexp_extract_all(lower(s.ingredients_text), '\\p{{L}}+') AS words,
           (l.detected_lang = 'en' OR (s.en_hits >= 2 AND s.other_hits = 0)) AS long_rule_english
    FROM step1 s JOIN read_parquet('{LANGID_FILE}') l USING (code)
""")
# Learn "English food words" from LONG lists (4+ words), where the language decision is reliable.
con.sql("""
    CREATE TEMP TABLE en_vocab AS
    SELECT word FROM (
        SELECT unnest(words) AS word, long_rule_english FROM with_lang WHERE len(words) >= 4
    )
    GROUP BY word
    HAVING count(*) FILTER (WHERE long_rule_english) >= 20
       AND count(*) FILTER (WHERE long_rule_english) >= 5 * count(*) FILTER (WHERE NOT long_rule_english)
""")
print(f"   learned {con.sql('SELECT count(*) FROM en_vocab').fetchall()[0][0]:,} English food words")
# Short lists: English only if EVERY word is in the learned English vocabulary.
con.sql("""
    CREATE TEMP TABLE short_english AS
    SELECT u.code
    FROM (SELECT code, unnest(words) AS word FROM with_lang WHERE len(words) BETWEEN 1 AND 3) u
    LEFT JOIN en_vocab v USING (word)
    GROUP BY u.code
    HAVING bool_and(v.word IS NOT NULL)
""")
con.sql("""
    CREATE TEMP TABLE step2 AS
    SELECT w.* EXCLUDE (words, long_rule_english)
    FROM with_lang w
    WHERE (len(w.words) >= 4 AND w.long_rule_english)
       OR w.code IN (SELECT code FROM short_english)
""")
record("2. Ingredient list is English", con.sql("SELECT count(*) FROM step2").fetchall()[0][0])

# ---- Rule 2b: not cosmetics ----
con.sql(f"""
    DELETE FROM step2
    WHERE len(regexp_extract_all(lower(ingredients_text), '{COSMETIC_WORDS}')) >= 2
""")
record("2b. Cosmetics / toiletries removed", con.sql("SELECT count(*) FROM step2").fetchall()[0][0])

# ---- Rule 3: one row per barcode ----
con.sql("""
    CREATE TEMP TABLE step3 AS
    SELECT * FROM step2
    QUALIFY row_number() OVER (PARTITION BY code ORDER BY last_modified_t DESC NULLS LAST) = 1
""")
record("3. Duplicate barcodes removed", con.sql("SELECT count(*) FROM step3").fetchall()[0][0])

# ---- Labels for our 9 allergens (rule 6: contains beats may-contain) ----
label_sql = []
for name, tags in ALLERGEN_TAGS.items():
    label_sql.append(f"list_has_any(allergen_list, {tags}) AS contains_{name}")
    label_sql.append(f"(list_has_any(trace_list, {tags}) AND NOT list_has_any(allergen_list, {tags})) AS may_contain_{name}")
label_cols = [f"contains_{n}" for n in ALLERGEN_TAGS] + [f"may_contain_{n}" for n in ALLERGEN_TAGS]
signature = " || ".join(f"{c}::int::varchar" for c in label_cols)  # e.g. '100000000...'

con.sql(f"""
    CREATE TEMP TABLE labelled AS
    SELECT code, ingredients_text, is_india, image_ingredients_url, last_modified_t,
           nullif(regexp_replace(lower(trim(split_part(coalesce(brands_tags, ''), ',', 1))), '^[a-z]{{2}}:', ''), '') AS brand,
           md5(trim(regexp_replace(lower(ingredients_text), '[^a-z0-9]+', ' ', 'g'))) AS text_group,
           {", ".join(label_sql)}
    FROM step3
""")
con.sql(f"ALTER TABLE labelled ADD COLUMN label_signature VARCHAR")
con.sql(f"UPDATE labelled SET label_signature = {signature}")

# ---- Rules 4 + 5: group identical texts; settle disagreements by majority vote ----
# For each allergen, "share" = fraction of the group's products that say YES.
#   share >= 2/3 -> YES,   share <= 1/3 -> NO,   in between -> no clear answer (group dropped).
# Example: 601 products say "almonds"; all 601 say tree nuts, 4 also say milk
#   -> tree_nuts share 1.00 (YES), milk share 0.007 (NO). The group is kept with the right labels.
share_cols = ", ".join(f"avg({c}::int) AS share_{c}" for c in label_cols)
con.sql(f"""
    CREATE TEMP TABLE groups AS
    SELECT text_group, count(*) AS n_products, count(DISTINCT label_signature) AS n_label_versions,
           bool_or(is_india) AS any_india, {share_cols}
    FROM labelled GROUP BY text_group
""")
n_groups = con.sql("SELECT count(*) FROM groups").fetchall()[0][0]
record("4. Identical texts merged (one example per text)", n_groups,
       "each example = one distinct ingredient text")

unclear = " OR ".join(f"(share_{c} > 1/3 AND share_{c} < 2/3)" for c in label_cols)
con.sql(f"ALTER TABLE groups ADD COLUMN unclear BOOLEAN")
con.sql(f"UPDATE groups SET unclear = ({unclear})")
n_disagree = con.sql("SELECT count(*) FROM groups WHERE n_label_versions > 1").fetchall()[0][0]
n_unclear = con.sql("SELECT count(*) FROM groups WHERE unclear").fetchall()[0][0]

# Final labels from the vote. "contains" beats "may contain" again after voting.
voted = []
for name in ALLERGEN_TAGS:
    voted.append(f"(g.share_contains_{name} >= 2/3) AS contains_{name}")
    voted.append(f"(g.share_may_contain_{name} >= 2/3 AND NOT g.share_contains_{name} >= 2/3) AS may_contain_{name}")

con.sql(f"""
    COPY (SELECT l.*, g.n_products FROM labelled l JOIN groups g USING (text_group) WHERE g.unclear
          ORDER BY text_group, code)
    TO '{PROCESSED / "conflicts.parquet"}' (FORMAT parquet)
""")
con.sql(f"""
    COPY (
        SELECT l.text_group, l.code, l.ingredients_text, g.n_products, g.any_india AS is_india,
               l.image_ingredients_url, (g.n_label_versions > 1) AS labels_were_voted,
               {", ".join(voted)}
        FROM labelled l JOIN groups g USING (text_group)
        WHERE NOT g.unclear
        QUALIFY row_number() OVER (PARTITION BY l.text_group ORDER BY l.last_modified_t DESC NULLS LAST, l.code) = 1
        ORDER BY l.text_group
    ) TO '{PROCESSED / "clean.parquet"}' (FORMAT parquet)
""")
# Every product (barcode + brand) behind each kept example. The split uses this so that
# all products of one brand end up in the same part (train, validation or test).
con.sql(f"""
    COPY (SELECT l.text_group, l.code, l.brand FROM labelled l JOIN groups g USING (text_group)
          WHERE NOT g.unclear ORDER BY l.text_group, l.code)
    TO '{PROCESSED / "group_members.parquet"}' (FORMAT parquet)
""")
n_clean = con.sql(f"SELECT count(*) FROM read_parquet('{PROCESSED / 'clean.parquet'}')").fetchall()[0][0]
record("5. Groups with no clear majority label removed", n_clean,
       f"{n_disagree:,} groups disagreed; {n_disagree - n_unclear:,} settled by majority vote; "
       f"{n_unclear:,} unclear -> conflicts.parquet")

with open(REPORTS / "cleaning_counts.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["step", "examples_left", "note"])
    w.writerows(counts)
print(f"\nSaved {PROCESSED / 'clean.parquet'} and {REPORTS / 'cleaning_counts.csv'}")
