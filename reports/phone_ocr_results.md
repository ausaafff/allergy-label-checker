# Phone text reader (Tesseract.js in the browser): Part 3 results

Script: `scripts/7_features/phone_ocr_batch.py` (runs the real `web/phone_ocr.js` in headless Chrome; scores like
`scripts/4_photos/compare_ocr_engines.py`: allergen recall vs the typed list with the full checker, false SAFE).

## Tuning (40 VALIDATION photos, `reports/phone_ocr_tuning.csv`)
Round 1 tried page modes (psm 3/4/6/11), bigger images, Sauvola black-and-white, sharpening, two readings joined,
and the legacy engine (OEM 3: identical to baseline, because the free `best_int` model has no legacy part, so it was
not really tested). psm 4 looked best: allergen recall 65.4% -> 76.9%, missed 18 -> 12, false SAFE 10.2% -> 7.6%,
2.5 -> 1.5 s/photo. Round 2 (3 combinations only, to limit fitting to 40 photos) did not beat psm 4 alone.
Sauvola made false SAFE worse (13.2%).

## One run on the 200 TEST photos (`reports/phone_ocr_test.csv`), chosen setting committed first

| Setting | Allergen recall | Missed | False SAFE | s/photo |
|---|---|---|---|---|
| psm 6 (old) | 85.9% | 54 | 6.7% | 2.5 |
| psm 4 (chosen on validation) | 85.4% | 56 | 7.9% | 1.4 |

**The validation gain did not hold on test**: with 40 photos (47 allergen cases) the difference was mostly luck.
Psm 4 is only faster. The student chose safety: the app keeps **psm 6**. This choice used the test result, so it is
stated here. Outcome of Part 3: **no accuracy improvement**; we gained a repeatable way to measure the phone reader.

Lessons: (1) 40 tuning photos are too few to pick between close settings; (2) choosing by word recall (Phase 4) and
by allergen recall (here) can pick different settings, so measure what matters for safety; (3) a bad edit once
overwrote `web/phone_ocr.js` (caught because the test run crashed before reading any photo; fixed and verified by
re-running validation, now guarded by `tests/test_web_files.py`).
