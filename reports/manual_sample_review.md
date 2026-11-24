# Manual review of the cleaned data (checked by Claude, an AI, not a human)

**Method:** read 100 random rows of `data/processed/clean.parquet`, one by one.
Rows chosen with `ORDER BY hash(code || '<seed>') LIMIT 100` so anyone can re-create the same sample.
Only the first ~70 characters of each ingredient list were shown, so a problem that appears only
later in a list can be missed.

| Problem | Sample 1 (seed `audit`, before cosmetics rule) | Sample 2 (seed `audit-2`, after cosmetics rule) | Sample 3 (seed `audit-3`, FINAL rules) |
|---|---|---|---|
| Not English | 0 / 100 | 1 / 100 (row 47: Dutch) | 0 / 100 |
| Cosmetics / toiletries | 4 / 100 (rows 24, 25, 41, 91) | 0 / 100 | 0 / 100 |
| No real ingredient list (warning text, codes, marketing, garbage OCR) | 3 / 100 (rows 9, 21, 93) | 3 / 100 (rows 33, 94 (cat food marketing), 95) | 3 / 100 (row 11 nutrition table, rows 60, 70 junk); row 1 borderline |
| OCR-damaged but still an ingredient list (kept on purpose) | several | several (rows 23, 43, 60, 73) | several |

**What we did about it:**
1. Sample 1 found the cosmetics problem, so we added cleaning rule 2b (≥ 2 cosmetic-only words → remove).
   Sample 2 was drawn fresh *after* that fix.
2. After that, the data-quality notebook revealed two more problems: the placeholder text "undefined"
   on 36,249 products, and one-word English lists like "Milk" or "Almonds." being lost by the language rule.
   We fixed both, and changed the conflicting-label rule to a majority vote.
3. Sample 3 was drawn fresh from the FINAL cleaned data.

**How to read these numbers:** 100 rows is a small sample. "1 / 100" means the true rate is
probably a few percent at most, not exactly 1%. These are rough checks, not precise measurements.

**Known remaining problems (not fixed):**
- About 3% of rows are probably not real ingredient lists. We found no simple, reliable rule to detect them.
- A small number of non-English lists remain.
- Pet food and a few non-food items can still be present.
- Short English lists are kept only if every word is a known English food word, so rare words can still be lost.
- Open Food Facts' own labels miss some hidden names (e.g. "Tahini" has no sesame tag).
