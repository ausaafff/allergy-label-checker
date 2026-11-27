# Barcode scan: results (VALIDATION products, live Open Food Facts database)

Sample: 300 random validation products (30 sold in India). Profile: all 9 core allergens.
Live lookups made 2026-11-27; answers cached in `data/raw/barcode_eval/`.
Script: `scripts/7_features/evaluate_barcode.py`.

## 1. Can the product be checked by barcode?

| | All | India |
|---|---|---|
| Found in the database | 300/300 (100.0%) | 30/30 (100.0%) |
| Found AND has an English ingredient list (checkable) | 297/300 (99.0%) | 30/30 (100.0%) |
| Lookup failed (network) | 0 | 0 |

Note: every product in our dataset was in the database when the snapshot was taken, so 'not found' here means removed/merged since then; for products never added to Open Food Facts the found-rate in real life is LOWER.

## 2. Has the database text changed since our snapshot?

Live English text identical to the snapshot text (after lower-casing, ignoring punctuation): 297/297 (100.0%).

## 3. Barcode result vs checking the snapshot text (per allergen)

Same result: 2443/2673 (91.4%). Barcode MORE careful: 230/2673 (8.6%). Barcode LESS careful (dangerous direction): 0/2673 (0.0%).

## 4. Against Open Food Facts' own labels (snapshot; agreement with OFF, not truth)

Allergen-product pairs that OFF labels contains/may-contain: 420.
Any warning (CAUTION or AVOID) by barcode route: 420/420 (100.0%); by text route: 396/420 (94.3%).

## 5. How often the extra safety rules fire

| Rule | Products / pairs |
|---|---|
| Short list (< 3 ingredients) | 25/297 (8.4%) products |
| Old entry (> 5 years since update; shown as a date only, no longer changes the result) | 110/297 (37.0%) products |
| Database tag turned a 'not found' into CAUTION | 24/2673 (0.9%) pairs |
| 'Entry unsure' (short list) turned a 'not found' into CAUTION | 206/2673 (7.7%) pairs |
| Whole product green (all 9 SAFE): barcode route | 86/297 (29.0%) |
| Whole product green (all 9 SAFE): text route | 98/297 (33.0%) |

Age of entries (years since last update): median 1.8, 90th percentile 6.6, max 9.7.
