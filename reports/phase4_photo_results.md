# Phase 4: reading real photos (200 test photos from Open Food Facts)

Pipeline (fixed and committed before the run, commit `49e4d62`): image clean-up (`soft_gray`) → Tesseract OCR
(psm 6) → find the ingredient list (line model) → rules + ML + whole-text scan → SAFE / CAUTION / AVOID.
All numbers come from `scripts/4_photos/evaluate_photos.py` (full table: `reports/phase4_photo_results.csv`).

## 1. Step results
| Step | Data | Result |
|---|---|---|
| OCR clean-up choice | 36 English **validation** photos | ingredient words read: raw 42.6% → soft grey 55.6% |
| Find the ingredient list | ingredient-detection test (136 English, Google OCR text) | line model recall 96.5%, precision 86.5% (rules: 90.2% / 73.9%) |

## 2. End to end on test photos
| Photos | Answer key | Photo recall (any warning) | Typed-text recall (same checker) |
|---|---|---|---|
| 91 reference photos | AI-checked labels | **68.0%** (72 missed) | 98.2% (4 missed) |
| 75 reference photos tagged English | AI-checked labels | **75.7%** (42 missed) | 98.8% (2 missed) |
| 166 English photos | checker on typed text | 68.7% | (by definition 100%) |
| 20 India photos | checker on typed text | 61.3% | |

What each part adds (reference photos, any warning): whole-text scan **+11 points** (56.9% → 68.0%), ML **+2 points**,
list extraction ~0 for recall (it reduces false alarms for AVOID). These rows were for understanding only.

**Safety number:** when the photo pipeline said **SAFE** for an allergen, the typed text disagreed in
**152 of 1,427 cases (10.7%)**. The "could not read the label" warning fired on only 5 of 200 photos.

## 3. Why photos fail (all 152 misses, 62 of 200 photos)
| Cause | Share |
|---|---|
| OCR read almost nothing (< 150 letters: glare, blur, curved packs, tiny text) | 28.3% |
| Photo is not an English label (e.g. Turkish/Greek photo for an English typed text) | 27.0% |
| Allergen word not in the OCR text (garbled, e.g. "Edible Vegetanig Gt 4 cog") or not in the photo | 37.5% |
| Typed text only names the allergen in a statement/phrase | 5.9% |
| Word was read correctly but the checker missed it | **1.3%** (2 cases) |

**Conclusion:** the checker itself works (typed text 98%+); the weak link is **Tesseract reading phone photos**.
Seen failure types: glare on shiny plastic, textured backgrounds, curved tubs, white-on-dark text, photos of the
nutrition table instead of the ingredients, multilingual packs.

## 4. Consequences for the app (Phase 5)
- Never give a green SAFE straight from a photo: show the OCR text in an **editable box** and compute the result
  on the text the user has checked/corrected (as the brief asks).
- A stricter "could not find the ingredient list / too little text → retake the photo" rule (tune on the
  validation photos, not the test photos).
- Possible future improvement: a stronger free OCR engine (e.g. EasyOCR / PaddleOCR), at the cost of a large
  download (deep-learning libraries).

## 5. Credits
Ingredient-list detection data: Open Food Facts "ingredient-detection" dataset (Hugging Face), CC BY-SA 4.0.
Photos: Open Food Facts (ODbL / CC BY-SA).
