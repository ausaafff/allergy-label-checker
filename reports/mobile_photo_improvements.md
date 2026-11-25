# Doing better with mobile photos

## 1. OCR engine comparison (40 VALIDATION photos, no test photos)
`scripts/4_photos/compare_ocr_engines.py` -> `reports/ocr_engine_comparison.csv`. Allergen recall = of the allergens the
checker finds in the typed text, how many got a warning from the photo (full pipeline).

| Engine | Words read | Allergen recall | Found in text itself | Missed | Wrong green SAFE | s/photo |
|---|---|---|---|---|---|---|
| Tesseract | 53.4% | 71.2% | 32 | 15 | 8.5% | 0.8 |
| RapidOCR (PaddleOCR models) | 44.4% | 61.5% | 23 | 20 | 13.0% | 1.3 |
| **Apple Vision (macOS)** | **74.8%** | **84.6%** | **40** | **8** | **3.8%** | 0.7 |

Lesson: the first version of this measurement counted "CAUTION for everything" on typed texts that are not
readable ingredient lists as real allergens; that favoured the worst engine. Fixed before choosing.
Remaining Apple Vision misses: photos in another language (French, Slovenian/Italian) than the typed text,
and one list that was cut short.

## 2. Student's new images (11 web images, truth read by Claude BEFORE running, commit 53e763e)
| Engine | Missed | Exactly right | Extra warnings | Precision |
|---|---|---|---|---|
| Tesseract | 0 | 6/11 | 31 | 35.4% |
| **Apple Vision** | 0 | **10/11** | 7 (all from one tiny 207x350 image flagged "could not read") | **70.8%** |
Phone photos (3, already used for fixes, so not independent): Apple Vision read "roasted almonds", "peanuts"
correctly on the sideways nut snack; false alarms "kafir" ~ kefir (milk), "baisa" ~ basa (fish).

## 3. Decision
Default OCR = Apple Vision on a Mac (chosen on validation photos, confirmed by the new images); Tesseract
elsewhere (`ocr.default_engine()`). Note: these images are mostly clean web images; more real phone photos
are needed for a fair picture.
