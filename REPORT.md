# Allergy Label Risk Checker: Final Report

- **Live app:** https://allergy-label-checker.vercel.app (free hosting, works on any phone browser). It includes every
  feature in this report, including the Phase 7 barcode, diet and medicine checks.
- **Code:** https://github.com/ausaafff/allergy-label-checker
- **Rebuild every result:** `./reproduce.sh` (see section 9)

> Not medical advice. Always check the real label.

---

## 1. The problem

People with food allergies must read every ingredient list, and that is harder than it sounds:

- **Hidden names.** *Whey* and *casein* are milk, *tahini* is sesame, *besan* is chickpea, *kaju* is cashew.
- **"May contain" lines.** Factory warnings are easy to miss in small print.
- **Many allergies at once.** One person may need to check for five different things on every pack.

**Goal:** a phone app where you save your allergies once, take a photo of the ingredients, and get a clear answer:

| Result | Meaning |
|---|---|
| 🔴 **Don't eat this** (AVOID) | One of your allergens is in the ingredients or in a "Contains:" statement |
| 🟡 **Be careful** (CAUTION) | Only in a "may contain" warning, a word that might be a damaged allergen name, or an unclear ingredient |
| 🟢 **Looks safe** (SAFE) | None of your allergens found in a clearly read label |
| 📷 **Couldn't read the label** | The photo was too poor to judge, so take it again |

The app always shows **which word** caused the warning, so the user knows exactly what to look at on the pack.

**Rules we followed throughout:**
1. Missing an allergen is much worse than a false alarm. When unsure, warn.
2. Photos are never saved.
3. Everything is free: free data, free tools, free hosting.
4. Never invent numbers. Every number in this report comes from a script in `scripts/`.

---

## 2. The data

### 2.1 Source
**Open Food Facts** is a free, volunteer-made database of food products (ODbL licence). We downloaded the official
export: **4,929,745 products**. Each product has an ingredient text and allergen tags
(`allergens_en` = contains, `traces_en` = may contain).

> **What went wrong first:** the suggested Hugging Face file could not be read over our connection (stalled for
> 3+ hours). We switched to the official CSV export of the same data. A second mistake: the `allergens` column looked
> like the answer column but is mostly empty. Using it gave a fake "72% of milk products missing their tag". The
> right column is `allergens_en`, which we checked against the live Open Food Facts website.

### 2.2 Cleaning (`scripts/1_data/clean_data.py`, results in `reports/cleaning_counts.csv`)

| Step | Products / texts left |
|---|---|
| All products | 4,929,745 |
| Has an ingredient list | 1,339,406 |
| Placeholder texts removed ("undefined" etc.) | 1,302,813 |
| English only | 629,602 |
| Cosmetics removed (shampoo ingredient words) | 621,817 |
| Duplicate barcodes removed | 621,809 |
| Identical texts merged into one example | 489,732 |
| Texts whose labels disagreed with no clear majority removed | **488,416** |

**Important decisions:**
- **Identical texts are merged.** Otherwise the same text could land in both training and test data, and the test
  would be "cheating".
- **Labels that disagree** (the same text tagged differently on different products) are settled by a 2/3 majority
  vote. Our first idea, deleting every disagreeing group, was wrong: it deleted key examples such as "almonds".
- **Very short ("Milk") and very long lists were kept**, because real labels look like that.

### 2.3 Label noise
**Label noise** means some answers in the data are wrong. Open Food Facts tags are mostly created by Open Food Facts'
own software reading the same text, so they miss things (for example *tahini* without a sesame tag). Our scores
against Open Food Facts are therefore **"agreement with Open Food Facts"**, not perfect truth. To get a cleaner answer
key we also built our own reference set (2.5).

### 2.4 Train / validation / test split (`scripts/1_data/split_data.py`)
- **Train (80%)** is used to learn.
- **Validation (10%)** is used to tune and choose.
- **Test (10%)** is used **once at the end**, like a final exam nobody has seen.

A simple random split would leak almost-identical texts (the same recipe from the same brand) into the test set.
We therefore:
1. grouped near-duplicates (texts ≥ 97% similar, `find_near_duplicates.py`: 10,470 pairs),
2. kept each **brand** entirely in one part (brand-held-out), and
3. balanced all 18 allergen labels to exactly 80 / 10 / 10.

Result: train 390,733, validation 48,841, test 48,842. An independent check (`reports/split_similarity.txt`) shows
test texts with a ≥ 99% similar training text: **0.0%** with our split vs **0.8%** with a simple random split.

### 2.5 AI-checked reference set (`reference/`)
200 products from the test split were labelled by Claude (an AI), not by a human, following a written rulebook
(`reference/RULEBOOK.md`). They were labelled blind (without looking at Open Food Facts tags) and frozen in git
(commit `c9240b6`) before any evaluation. 20 hidden repeats got identical answers (20/20).

Compared with these labels, Open Food Facts found **90.7%** of "contains" allergens and **64.9%** of "may contain"
ones (`reports/reference_vs_off.md`).

**Caveat:** an AI is not a human expert, and the same rulebook was later used to build the rule checker, so the
rules are expected to agree with it (see 4.2).

---

## 3. Methods

The checker has five parts. Each one is a file in `src/label_checker/`.

```
photo ─► OCR ─► find the ingredient list ─► parser ─► rules + ML ─► result per allergy
         ocr.py    extract.py                parser.py   matcher.py
                                                         pipeline.py
```

### 3.1 Allergen name lists (`allergens.py`)
- **9 main allergens:** milk, egg, peanut, tree nuts, soy, wheat/gluten, fish, shellfish, sesame. Each has a list of
  hidden names (whey, casein, ghee…), look-alikes that are **not** the allergen (*coconut milk*, *buckwheat*,
  *peanut-free*), and "unsure" words (plain *lecithin* could be soy or egg).
- **Specific foods** (cashew, almond, prawn, salmon…) belong to a main group. *Cashew* found → AVOID. Only the
  group word ("nuts") found → CAUTION.
- **Any other allergy** (kiwi, mustard, chickpea…) uses the Open Food Facts ingredient family tree plus ready-made
  Indian/EU name lists (*besan*, *chana*, *rai*…). The app calls this a **"basic check"**.

### 3.2 Parser (`parser.py`)
Splits a label into ingredients (respecting brackets) and finds the **"may contain"** and **"Contains:"** sentences.

### 3.3 Matcher: the rules (`matcher.py`)
- Whole-word name matching. A name is ignored when it is part of a look-alike.
- **Misspellings** (e.g. *pearut*) are allowed only when the word is rare in our training data and close to an
  allergen name. Without this guard, *salt* would look like *malt*.
- Results: ingredients or "Contains:" → AVOID; may-contain / unsure / misspelling → CAUTION.

### 3.4 Machine learning (`scripts/3_ml/train_ml.py`)
- **TF-IDF** turns text into numbers by counting small letter pieces (2–5 letters). Logistic regression then
  learns which pieces point to each allergen, giving one small model per allergen.
- Because it looks at letter pieces, it still recognises *mi1k p0wder* when OCR damages a word. To teach it that,
  one third of the training texts were damaged on purpose (`ocr_noise.py`).
- Each model's threshold was chosen on validation to favour **recall**.
- In the app, a warning that only the ML model finds is shown as **CAUTION**, never AVOID, because it is a guess.

### 3.5 Reading photos (`ocr.py`, `extract.py`, `quality.py`)
- **OCR** (Optical Character Recognition) turns a photo into text.
  - Tesseract is the classic free engine.
  - Apple Vision is built into macOS.
  - Tesseract.js runs Tesseract inside the phone's browser.
- **Image clean-up:** soft grey works best. Sharpening hurt on textured packs (tuned on 40 validation photos). Sideways
  photos are rotated automatically.
- **Finding the ingredient list:** OCR reads the whole pack (nutrition table, adverts…). A small line classifier
  (TF-IDF + logistic regression) trained on the Open Food Facts *ingredient-detection* dataset (CC BY-SA 4.0) picks
  out the ingredient lines. The rest of the text is also scanned: an allergen mentioned only elsewhere on the pack
  gives CAUTION.
- **Can we trust the photo?** If fewer than 15 real food words were read, or no ingredient list was found, the
  result is **"Couldn't read the label"**. Photo-quality tips (blur, dark, glare, too small) help the user retake it.

### 3.6 The app (`web/`, `api.py`)
- **Page:** a mobile web page (HTML/CSS/JavaScript), styled light and soothing.
- **Checker:** a small FastAPI server (Python).
- **Hosting:** free on Vercel. Free Vercel servers cannot run Tesseract, so **the phone reads the photo itself**
  (Tesseract.js) and only the text is sent to the server. On a Mac, the same app reads photos with Apple Vision.
- **Flow:** welcome → pick allergies once (saved only on the phone, no account) → the app then opens straight to a big
  **Scan** button → result card plus one line per allergy, with the reason behind a tap.

### 3.7 Phase 7 additions (the student asked for these after the report's first version)
Every addition followed the same pattern: **a written rulebook first** (frozen in git, changes only in a dated
"Changes" list), then code, then measurement on **validation** data, fixes, and **one** test run.

- **Barcode scan** (`barcode.py`, `/api/check-barcode`): the phone reads the barcode (ZXing library, because iPhone
  Safari has no built-in reader) or the user types the number. The server checks the check digit and looks the
  product up in the free Open Food Facts database; only the number is sent. Database text can be incomplete, so a
  barcode result can only become more careful: OFF's own allergen tags disagreeing with the text → CAUTION, fewer
  than 3 ingredients → never green. The entry's last-updated date is shown.
- **Diets** (`reference/DIET_RULEBOOK.md`, `diets.py`): vegan, vegetarian (Indian meaning: **no egg**, as on FSSAI
  labels), eggetarian, Jain (no onion, garlic, potato or other roots, honey, alcohol) and halal (Codex CAC/GL
  24-1997). Two word lists per diet: clearly forbidden → AVOID; depends how it was made (E471, rennet, gelatin
  for halal) → CAUTION. Names come from the Open Food Facts ingredient file (vegan/vegetarian = yes/no/maybe) plus
  hand lists with Indian names. "May contain" lines are ignored for diets (factory cross-contamination cannot be
  checked).
- **Better phone text reader** (`web/phone_ocr.js`, `scripts/7_features/phone_ocr_batch.py`): settings made
  measurable and tested by running the real phone code in headless Chrome.
- **Medicines** (`reference/MEDICINE_RULEBOOK.md`, `medicines.py`, `/api/check-medicine`): rules taken from the full
  text of *Drug allergy: a 2022 practice parameter update* (Khan et al., J Allergy Clin Immunol 2022;150:1333-93);
  every rule cites a numbered statement (CBS) or table. Drug names and families come from the U.S. National Library
  of Medicine (RxNorm/RxClass, FDA drug classes), downloaded once. Same drug or same chemical family → "Don't take
  this without asking your doctor"; published cross-reactions (e.g. penicillin → cephalosporins with the same side
  chain, Table XII) → "Ask first"; carbapenems, dissimilar cephalosporins and non-antibiotic sulfonamides are not
  flagged because the guideline says they are usually fine (CBS 12, 13, 17, Table XIV). Food allergies and diets
  are also checked in the fillers. Green only if the fillers are listed. Indian brand-name lists were **not** used
  (unclear origin and licence); the app reads the printed active-ingredient line.

---

## 4. Results

**Recall** = of the real allergens, how many did we warn about? (Like a smoke alarm: did it ring for every real
fire?) **Precision** = of our warnings, how many were real? (How many rings were real fires?) For allergies,
**recall matters most.**

### 4.1 Typed text: rules vs ML (test split, run once; `reports/phase3_final_results.md`)

| Text | System | Recall | Precision | Allergens missed |
|---|---|---|---|---|
| clean | rules (AVOID only) | 96.6% | 87.2% | 1,961 |
| clean | rules (any warning) | 99.1% | 79.3% | 544 |
| clean | ML | 97.5% | 85.0% | 1,450 |
| clean | **rules + ML** | **99.3%** | 78.0% | **414** |
| 8% simulated OCR damage | rules (any warning) | 92.6% | 76.5% | 871 |
| 8% simulated OCR damage | ML | 95.8% | 83.0% | 489 |
| 8% simulated OCR damage | **rules + ML** | **98.0%** | 74.6% | **238** |

**Which is better, honestly?**
- On clean text **the rules win**: they know exact hidden names and give a precise reason.
- On damaged text **ML wins**, because letter pieces survive broken words.
- **Rules + ML misses the fewest allergens everywhere** (73% fewer misses than rules alone at 8% damage), at the
  cost of a few points of precision. Given rule 1, that is the system the app uses.

Validation and test scores agreed within about 0.5 points, so tuning on validation did not over-fit.

### 4.2 Reference set (195 real lists, AI-checked)

| System | Recall ("contains") | Missed |
|---|---|---|
| rules | 99.7% | 1 |
| ML | 95.5% | 14 |
| rules + ML | 100% | 0 |
| *Open Food Facts' own tags* | *90.7%* | *29* |

The rules' near-perfect score is **circular** (same rulebook). ML, trained on Open Food Facts data, is the more
independent check.

### 4.3 Other allergies (validation; `reports/other_allergens_validation.csv`, `indian_allergens_validation.csv`)

| Allergy | Recall: automatic names | Recall: + added names |
|---|---|---|
| celery | 94.6% | 95.4% |
| mustard | 88.8% | 88.8% |
| lupin | 34.6% | 63.5% |
| sulphites | 38.1% | 92.6% |
| chickpea (India-sold products, 41 cases) | 31.7% | **100%** (*besan*, *chana*) |
| all Indian set, India-sold (92 cases) | 62.0% | **100%** |

Small numbers for India: a good sign, not proof.

### 4.4 Real photos

**Step results**

| Step | Result |
|---|---|
| Image clean-up (validation photos) | ingredient words read: 42.6% → 55.6% |
| Ingredient-list finder (136 English test lists) | recall 96.5%, precision 86.5% (simple rules: 90.2% / 73.9%) |

**Full pipeline on 91 test photos with checked labels** (Tesseract, `reports/phase4_photo_results.md`)

| | Recall (any warning) |
|---|---|
| Same labels as **typed text** | 98.2% |
| From the **photo** | **68.0%** |
| Photo, English-tagged only (75) | 75.7% |

**Why photos failed** (152 misses)

| Cause | Share |
|---|---|
| Allergen word garbled or not in the photo | 37.5% |
| OCR read almost nothing (glare, blur, curved packs) | 28.3% |
| Photo was a non-English pack | 27.0% |
| Checker missed a word that was read correctly | **1.3%** |

**The checker works. Reading the photo is the weak link.**

**OCR engines compared** (40 validation photos, `reports/ocr_engine_comparison.csv`)

| Engine | Words read | Allergen recall | Wrong "safe" answers |
|---|---|---|---|
| **Apple Vision** (Mac) | 74.8% | **84.6%** | **3.7%** |
| Tesseract (server) | 53.4% | 71.2% | 8.2% |
| Tesseract.js (**phone, used by the live app**) | 51.4% | 65.4% | 10.2% |
| RapidOCR (earlier run, `reports/mobile_photo_improvements.md`; engine later removed) | 44.4% | 61.5% | 13.0% |

On 11 extra web images chosen by the student (answers written down before running), Apple Vision missed no allergen
and was exactly right on 10/11.

### 4.5 The live app
On Vercel: page loads in under 1 s, a text check takes about 0.5 s, and reading one photo in the browser took about
2.6 s on a Mac CPU (phones vary; the first photo also downloads the reader once). 218 automatic tests pass (`tests/`),
plus a fake-camera check of the barcode scanner (`scripts/7_features/barcode_camera_check.mjs`).

### 4.6 Barcode scan (300 VALIDATION products, live database; `reports/barcode_results.md`)

| Measure | Result |
|---|---|
| Product found with an English ingredient list | 99.0% (India 30/30), optimistic: every product was in OFF when we downloaded it |
| Barcode result LESS careful than checking the typed text | **0 of 2,673** allergen checks |
| Allergens listed by OFF that got a warning | **420/420** (text check alone: 396/420; the 24 extra came from OFF's own tags) |
| Products shown green | 29.0% |

An "entry older than 5 years → never green" rule made 37% of products yellow and caught **no** extra allergen, so
the student dropped it (the date is still shown).

### 4.7 Diets (48,841 VALIDATION lists; `reports/diet_results.md`, `reports/diet_sample_results*.md`)

| Check | Result |
|---|---|
| OFF says *not vegan* → app warns | 99.5% |
| OFF says *not vegetarian* → app warns (eggetarian, because OFF allows egg) | 98.5% |
| Pack says vegan / vegetarian / halal → app says red (wrong alarm) | 5.8% / 1.9% / 0.5% |
| AI-checked Jain sample (39 lists, labelled blind, **before** fixes) | 36/39 same colour, 3 less careful |
| AI-checked halal sample (39 lists, **before** fixes) | 29/39 same colour, 7 less careful |

After fixing what the sample showed, both reach 38/39, but that is **not independent** (fixes were made on it).
OFF's diet tags come from the same text and ingredient file, so they measure agreement, not truth.

### 4.8 Phone text reader (`reports/phone_ocr_results.md`)

| Setting | Validation (40 photos) allergen recall | **Test (200 photos, once)** | Test false SAFE |
|---|---|---|---|
| Page mode 6 (kept) | 65.4% | **85.9%** | 6.7% |
| Page mode 4 (looked best on validation) | 76.9% | 85.4% | 7.9% |

**The validation gain did not hold on test**: 40 photos were too few to choose between close settings. The app
keeps page mode 6. Outcome: no accuracy improvement, but a repeatable way to measure the phone reader.

### 4.9 Medicines (real US labels from openFDA; `reports/medicine_results_*.md`)

| Measure | Validation | **Test (once)** |
|---|---|---|
| Official active ingredients found | 88.8% | **88.0%** |
| Fillers list found | 93.3% | **94.9%** |
| Family allergy warned (e.g. penicillin allergy + amoxicillin label) | 100% | **100%** (NSAIDs 83/84) |
| False red (no family member on the label) | 0% | **0%** |

The one miss was a label whose text has no drug names at all; the app answered "medicine not recognised: ask your
pharmacist", not green. Antibiotic labels were few (2–10 per family). No Indian number: there is no free, licensed
answer key for Indian strips.

---

## 5. Design decisions and changes from the original plan

| Original plan | What we did | Why |
|---|---|---|
| India + a small sample of products | **All 4.9 M products** | More data; India is still measured separately |
| Simple train/test split | **Brand-held-out split** | A random split leaks near-identical texts |
| Streamlit web app | **Mobile web app (PWA style)** | Built for phones: camera, big buttons, saved profile |
| Server reads photos | **Phone reads photos** (Tesseract.js) | Free hosting cannot run Tesseract; Hugging Face Docker now needs a paid plan, and Render's free tier took 21–120 s per photo |
| Editable OCR text box on every result | **Removed** (typing is a separate option) | Student's feedback: too much text. Replaced by "Couldn't read the label → Retake" |
| Photo result never green before the user checks the text | **Green straight away** if the photo was read clearly | Student's decision: the extra step made the app pointless to use |
| Allergies outside the 9 never green | **May be green**, marked "not found (basic check)" | Same reason; the card says what was searched |
| (same row, refined after review 2026-11-27) | Green only when we have a name list (food family or ready-made list); an allergy we know **only by the typed word** (paraben, nickel, latex, kiwi) shows **yellow** when not found, and is also found inside longer words ("paraben" in "methylparaben") | A typed "paraben" gave green on a label with methylparaben; skin/chemical names hide inside longer words |
| Cashew = "other allergy" | **Specific food** inside tree nuts | Student's real-phone test: a cashew label only gave CAUTION |
| Barcode: old database entry never green | **Date shown only** | Measured: yellow for 37% of products, no extra allergen caught |
| Vegan: sugar "maybe" (bone char) | **Ignored** | Sugar is in 56% of lists; flagging it would make half of all products yellow |
| Diets: every "maybe" word and every flavouring | **General words ignored; only *natural* flavouring counts** (vegan, halal) | Measured: vegetarian green 41% → 53% while products OFF calls non-vegan are still warned 99.5% (`reports/diet_results.md`) |
| Native phone app for Apple's text reader | **Not built** | Student declined Xcode / 7-day reinstalls and the Shortcut workaround |
| Medicines never green | **Green only if the fillers are listed** | Student's decision; strips with "Excipients q.s." stay yellow |
| Paracetamol for an aspirin/NSAID allergy; lactose filler for milk | **Yellow** | Guideline: reactions only in very sensitive people at 650–1000 mg; filler reactions "very rare" (CBS 34) |
| Indian medicine brand names | **Not used** | Only list found has no stated origin; the app reads the printed ingredient line |

The last three changes trade some safety for usability. **They are the student's conscious decisions** and are
listed again as limitations below.

---

## 6. Mistakes the system makes

1. **Photos read badly.** On the live phone reader, about 1 in 10 "safe" answers for an allergen came from photos
   where the typed label actually had that allergen (validation photos, 10.2%). The "couldn't read" rule catches the
   worst photos, but not all.
2. **Non-English packs** are read as English text and mostly fail.
3. **False alarms.** About 1 in 5 warnings on typed text is not a real allergen (precision ~78%). Examples: misspelling
   guesses (*kafir* ≈ kefir), "nuts" in a warning for a cashew allergy, US meat labels that use "may contain" for
   recipe variation.
4. **Known gaps found at test time and deliberately not fixed before reporting:**
   - *"cereals"* in factory warnings.
   - *"Treenuts"* written as one word. This was fixed later in Phase 4, so the reported test numbers are pre-fix.
5. **Basic-check allergies** only find the names we know. Lupin found only 63.5% even with added names.
6. **Diets:** halal is often yellow (any meat, gelatin or natural flavouring needs a certificate the label cannot
   show); "live cultures" are not flagged for Jain; a missing comma can hide a natural flavouring; "NOODLES:" as a
   heading gives a vegetarian caution.
7. **Barcode:** the database can be incomplete or out of date (one popular spread's English text was just
   "sugar, palm oil"); the tag cross-check and short-list rule catch many, not all, such cases.
8. **Medicines:** the app cannot know how severe a past reaction was, and the guideline's advice depends on it;
   brand names without an ingredient line are not recognised.

**Mistakes made while building (and caught):**
- A bad edit overwrote the phone reader file (`web/phone_ocr.js`) with Python code and was committed. The test run
  crashed before reading any photo; the file was rebuilt, re-checked on validation (identical numbers) and a test
  now guards it.
- An old parser bug cut "or"/"and" from the start of words ("orange" → "ange", "organic" → "ganic"). Fixed; the
  Phase 2 validation scores changed by at most one product.
- **The barcode camera broke on the student's real iPhone, twice, and both times the cause was our own change.**
  Settings meant to help the reader made it stop on the first camera frame that had no barcode ("picture for a
  second, then blank"). Our simulated-camera tests had missed this because they always showed the barcode from the
  first frame. An audit then found two more problems: a slow first download of the barcode reader could crash a
  restart, and the restart switched to a low-resolution camera while the user was still tapping "Allow camera". All
  were fixed. A saved test (`scripts/7_features/barcode_camera_check.mjs`, now part of `reproduce.sh`) shows grey
  frames before the barcode, and it fails when either old bug is put back.
- The first medicine measurement (43.6%) was mostly wrong because of the measuring script (homeopathic products,
  "calcium carbonate" shortened to "carbonate"); fixed before the test run.
- A full-code review by a stronger AI model (2026-11-27) found inputs that came out green by mistake, all fixed
  with a test each (`tests/test_review_fixes.py`): a medicine allergy typed as a brand ("Augmentin") was green on
  a generic co-amoxiclav strip (unknown names are now never green); a family allergy ("penicillin") was green when
  OCR misspelled the drug ("Amoxycilin"); words between "made in a factory" and "uses" were dropped; basic-check
  allergies were green on empty text; "non-GMO chicken" passed as vegetarian; "corn fed chicken" passed as halal;
  diets ignored text outside the ingredient list; "Nutella" was not tree nut/milk. Also: the page shows green only
  for an explicit SAFE, CDN scripts carry integrity hashes, photo uploads stay in memory. A second review of the data,
  scoring and phone-reader code found no safety bug but fixed: the diet report counted OFF's "vegan status unknown"
  as "OFF says vegan" (corrected: OFF-vegan lists green 83.5%, red 2.3%, not 57.4% / 12.6%); a re-run of the phone
  test would have overwritten the psm-4 row; the phone reader now frees image memory after each scan and runs
  Tesseract.js code hosted with the page (no CDN code sees the photo; validation results identical). Validation after the fixes:
  rules any-warning misses 555 -> 545; diet numbers moved by at most 0.2 points. Test-split numbers are pre-fix.

## 7. Limitations

- **The answer keys are imperfect.** Open Food Facts tags contain errors, and the reference set was labelled by an AI,
  not a human expert.
- **OCR damage in Phase 3 was simulated.** Real photos (Phase 4) are much harder.
- **The photo tests are small** (200 test photos, 40 validation photos). Most are Open Food Facts uploads, not fresh
  phone photos. The student's own photos were used for fixes, so they are no longer an independent test.
- **English labels only.** Hindi and other scripts are not supported.
- **The ML models cover only the 9 main allergens.** Other allergies use name lists only.
- **Usability over safety.** The app is green straight from a photo and has no editable text box (section 5).
- **It is not a medical device.** The warning stays in the app.
- **Phase 7 limits:** the barcode found-rate is optimistic (all products were already in the database); the diet
  answer keys share our ingredient file and the Jain/halal sample is small (39) and AI-checked; medicines were
  measured on typed US labels only (no medicine photos, no Indian strips); RxNorm drug data changes over time, so a
  rebuild can differ slightly.
- **Small data-pipeline gaps** (found by the second review, 2026-11-27; measured, not changed, because changing the
  cleaning or split would mean a new split, retraining and a second use of the test set):
  - about 0.5% of test examples (266) have a near-twin in train that differs only in spaces or digits
    ("almondmilk" / "almond milk"). The 97% near-duplicate search keeps each pair from one side only, and the
    word-set rule treats "almondmilk" as a new word. Test scores may be very slightly optimistic.
  - one French list (a cashew/peanut snack) passed the English filter because another product with the same
    barcode was English (language detection is joined by barcode before duplicate barcodes are removed).

## 8. Future work

### 8.1 Improving the checker

Ordered by how much each would help:

1. **Better phone OCR.** Tuning Tesseract.js did not help on test photos (section 4.8). The real gain needs a
   stronger reader: the phone's own (iOS Live Text / Android ML Kit, through a small native app or an iPhone
   Shortcut) or a free container host. On the Mac, Apple Vision raised recall from 65% to 85%.
2. **Live camera guidance:** detect the ingredient block, blur and glare *before* taking the photo, and allow two or
   more photos per pack (round packs).
3. **A fresh, independent test** of 50–100 new phone photos, with answers written down first and a human check of the
   AI labels.
4. **More languages:** Hindi labels (Tesseract has `hin`) and multilingual packs. Detect the language and pick the
   matching names.
5. **Larger name lists for basic-check allergies**, using Wikidata synonyms and user-submitted names reviewed
   before use.
6. **Barcode + photo together:** barcode scan is built (section 4.6); comparing the database text with a photo of
   the pack would catch out-of-date entries. Two sources are safer than one.
7. **Learn from mistakes:** an opt-in "this was wrong" button (text only, never photos) to grow the test set.
8. **A stronger model** (a small transformer) for damaged text. It must still run free and fast.

### 8.2 Skincare and chemical allergens

Many people react to chemicals in skincare, soap, shampoo, hair dye and other daily products. The same app idea
works for them, and it fits our design well:

- **Labels are more standard than food labels.** Cosmetics list ingredients with fixed **INCI names** (the official
  international ingredient names, e.g. *Methylisothiazolinone*, *Parfum*, *Linalool*). A fixed vocabulary is easier
  to match than free-text food labels.
- **Free data exists.** **Open Beauty Facts** is the sister database of Open Food Facts for cosmetics, with the same
  kind of export and licence. Our download, cleaning and split pipeline can be reused.
- **We already detect cosmetics.** During data cleaning we recognised cosmetic products by their INCI words in order
  to *remove* them. The same idea can be used to *recognise* them.

**Common skin allergens to cover first:**

| Group | Examples of label names |
|---|---|
| Preservatives (isothiazolinones) | methylisothiazolinone (MI), methylchloroisothiazolinone (MCI) |
| Formaldehyde releasers | DMDM hydantoin, quaternium-15, imidazolidinyl urea |
| Fragrance allergens | linalool, limonene, geraniol, citral, eugenol, "parfum / fragrance" |
| Parabens | methylparaben, propylparaben |
| Hair dye | p-phenylenediamine (PPD), toluene-2,5-diamine |
| Others | lanolin, cocamidopropyl betaine, propylene glycol |

**What is different from food:**

- **"Fragrance / parfum" hides many chemicals**, like a "may contain" line on food. It should give **Be careful**.
- **Reactions are usually slower and milder** (contact dermatitis rather than anaphylaxis). The wording can be
  calmer, but the rule "when unsure, warn" stays.
- **Many users have a patch-test result list from a dermatologist.** Letting them type or photograph that list
  would set up their profile in one step.
- **Some allergens are never listed** (e.g. nickel in metal parts), so the app must say what it cannot check.
- **Photos are harder:** tiny text on curved bottles, and the list is often only on the outer box.
- **It must be measured before it is trusted:** a new AI- or human-checked reference set from Open Beauty Facts,
  test data used once, exactly as for food. Until then it is a "basic check".

### 8.3 Growing beyond a niche app

The app currently helps a small group (people with food allergies who photograph labels). Ranked by impact for the
effort, these additions would make it useful to many more people:

| # | Idea | Why it matters |
|---|---|---|
| 1 | ~~Barcode scan~~ **built in Phase 7** (food; Open Beauty Facts for skincare is still open) | Instant and needs no OCR, our weakest link |
| 2 | ~~Diets~~ **built in Phase 7** (vegan, vegetarian, eggetarian, Jain, halal); lactose-free / gluten-free still open | Turns "people with allergies" into "anyone who reads labels"; very relevant in India |
| 3 | **Family profiles** (me, my child, my parent) | Parents are the biggest group checking labels for someone else |
| 4 | **Hindi and regional-language interface** | The matcher already knows Indian ingredient names; the interface should speak the user's language too |
| 5 | **History and a "safe for me" list** (stored only on the phone) | No need to rescan products bought every week |
| 6 | **Native phone OCR** (iOS Live Text / Android ML Kit); not built (student declined a native app) | The biggest photo-accuracy jump (Apple Vision: 85% vs 65% for the current phone reader) |
| 7 | **Accessibility**: read the result aloud, large text | Elderly users and people with poor eyesight |
| 8 | ~~Medicines~~ **built in Phase 7** (drug allergies, families, guideline cross-reactions, food in fillers); Indian strips and medicine photos still need testing | Was in the original brief as "later" |
| 9 | **Give back**: send label photos and corrected text to Open Food Facts (**built, hidden**: it sends from the phone with the user's own OFF login and is tested only against OFF's test server; it goes live after a real staging test and OFF's API form) | Improves the free data everyone, including this app, relies on |

Each new feature should follow the same rules as the rest of the project: free tools and data, nothing stored off
the phone, and every claim measured on data that was not used to build it.

## 9. How to reproduce

```bash
./reproduce.sh --dry-run   # list all 41 steps
./reproduce.sh             # run them (several hours)
```

The full run includes downloading 1.5 GB, cleaning and splitting the data, the notebooks, rules, ML training,
both final evaluations and the photo tests. The final test evaluations were first run **once**, from scripts
committed to git before their first run. Re-running them now measures the current code, which has later fixes, so
a few numbers may differ slightly.

**Reproduction run (2026-11-27), all steps with the current code.** The numbers in this report are the frozen
first-run results; the re-run gave:

| Result | Frozen (first run) | Re-run |
|---|---|---|
| Train / validation / test split | md5 `3c263ec5…` | **identical** |
| Phase 3 test, rules any warning: missed | 544 | 540 |
| Phase 3 test, rules + ML: missed | 414 | 412 |
| Reference set, any warning: missed | 5 | 4 |
| Phase 4 photos (91), recall / precision | 68.0% / 78.9% | 68.4% / 82.8% |
| Diets, barcode, phone settings (validation), medicines | — | **identical** |

The small gains come from fixes made after the first runs (Phase 4 names such as "treenut"; the Phase 7 parser fix
for words starting with "or"/"and"). Only "seconds" columns changed otherwise (the Mac was busy). One step was not
repeated: the phone reader's one-time **test-photo** run (`reports/phone_ocr_test.csv`). The first attempt ran the
8.6 GB Mac out of memory in one long browser session; the second was very slow, mostly because of a bug found later
in a code audit (a 10-minute safety timer kept each browser session waiting after its work; now fixed). The phone
reader code is unchanged since that run, and the script now restarts the browser every 25 photos.

**Project map:**

| Folder | Contents |
|---|---|
| `src/label_checker/` | the checker: allergens, parser, matcher, OCR, list finder, photo quality, pipeline, API |
| `scripts/1_data … 7_features/` | one folder per phase; every result is made by one of these |
| `reports/` | all result tables (CSV / Markdown) quoted in this report |
| `reference/` | rulebooks (allergens, diets, medicines) + AI-checked reference labels (frozen) |
| `notebooks/` | data exploration and data quality |
| `web/` | the phone app |
| `tests/` | 218 automatic tests (`.venv/bin/python -m pytest`) |

## 10. Credits

- **Food data and photos:** [Open Food Facts](https://world.openfoodfacts.org) (ODbL / CC BY-SA).
- **Ingredient-list detection data:** Open Food Facts *ingredient-detection* dataset (CC BY-SA 4.0).
- **Medicine data:** This product uses publicly available data from the U.S. National Library of Medicine (NLM),
  National Institutes of Health; NLM is not responsible for the product and does not endorse it (RxNorm, RxClass).
  Real medicine labels for testing: openFDA (public domain).
- **Medicine rules:** Khan DA et al. *Drug allergy: A 2022 practice parameter update.* J Allergy Clin Immunol
  2022;150(6):1333-93.
- **Diet sources:** Open Food Facts ingredient taxonomy; FSSAI vegetarian definition; Codex Alimentarius CAC/GL
  24-1997 (halal).
- **Tools:**
  - Tesseract and Tesseract.js (Apache 2.0); ZXing barcode reader (Apache 2.0)
  - DuckDB, pandas, scikit-learn, FastAPI
  - Vercel free tier
