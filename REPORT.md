# Allergy Label Risk Checker: Final Report

**Live app:** https://allergy-label-checker.vercel.app (free hosting, works on any phone browser)
**Rebuild every result:** `./reproduce.sh` (see section 9)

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
(commit `561eb6f`) before any evaluation. 20 hidden repeats got identical answers (20/20).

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
| **Apple Vision** (Mac) | 74.8% | **84.6%** | **3.8%** |
| Tesseract (server) | 53.4% | 71.2% | 8.5% |
| Tesseract.js (**phone, used by the live app**) | 51.4% | 65.4% | 10.2% |
| RapidOCR | 44.4% | 61.5% | 12.3% |

On 11 extra web images chosen by the student (answers written down before running), Apple Vision missed no allergen
and was exactly right on 10/11.

### 4.5 The live app
On Vercel: page loads in under 1 s, a text check takes about 0.5 s, and reading one photo in the browser took about
2.6 s on a Mac CPU (phones vary; the first photo also downloads the reader once). 77 automatic tests pass (`tests/`).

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
| Cashew = "other allergy" | **Specific food** inside tree nuts | Student's real-phone test: a cashew label only gave CAUTION |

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

## 8. Future work

### 8.1 Improving the checker

Ordered by how much each would help:

1. **Better phone OCR.**
   - Use the phone's own text reader: iOS Live Text and Android ML Kit, both free, through a small native app.
   - Or run Tesseract on a free container host. On the Mac, Apple Vision raised recall from 65% to 85%.
2. **Live camera guidance:** detect the ingredient block, blur and glare *before* taking the photo, and allow two or
   more photos per pack (round packs).
3. **A fresh, independent test** of 50–100 new phone photos, with answers written down first and a human check of the
   AI labels.
4. **More languages:** Hindi labels (Tesseract has `hin`) and multilingual packs. Detect the language and pick the
   matching names.
5. **Larger name lists for basic-check allergies**, using Wikidata synonyms and user-submitted names reviewed
   before use.
6. **Barcode scan:** look up the product in Open Food Facts and compare with the photo. Two sources are safer than one.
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
| 1 | **Barcode scan** (look up Open Food Facts / Open Beauty Facts; photo only as a fallback) | Instant and needs no OCR, our weakest link. Most packs have a barcode. **Biggest win.** |
| 2 | **Diets, not just allergies**: vegan, vegetarian, Jain (no onion/garlic), halal, lactose-free, gluten-free | Turns "people with allergies" into "anyone who reads labels"; very relevant in India |
| 3 | **Family profiles** (me, my child, my parent) | Parents are the biggest group checking labels for someone else |
| 4 | **Hindi and regional-language interface** | The matcher already knows Indian ingredient names; the interface should speak the user's language too |
| 5 | **History and a "safe for me" list** (stored only on the phone) | No need to rescan products bought every week |
| 6 | **Native phone OCR** (iOS Live Text / Android ML Kit) | The biggest photo-accuracy jump (Apple Vision: 85% vs 65% for the current phone reader) |
| 7 | **Accessibility**: read the result aloud, large text | Elderly users and people with poor eyesight |
| 8 | **Medicines** (lactose, gluten or peanut oil in tablets) | Was in the original brief as "later" |
| 9 | **Give back**: send label corrections to Open Food Facts | Improves the free data everyone, including this app, relies on |

Each new feature should follow the same rules as the rest of the project: free tools and data, nothing stored off
the phone, and every claim measured on data that was not used to build it.

## 9. How to reproduce

```bash
./reproduce.sh --dry-run   # list all 31 steps
./reproduce.sh             # run them (several hours)
```

The full run includes downloading 1.5 GB, cleaning and splitting the data, the notebooks, rules, ML training,
both final evaluations and the photo tests. The final test evaluations were first run **once**, from scripts
committed to git before their first run. Re-running them now measures the current code, which has later fixes, so
a few numbers may differ slightly.

**Project map:**

| Folder | Contents |
|---|---|
| `src/label_checker/` | the checker: allergens, parser, matcher, OCR, list finder, photo quality, pipeline, API |
| `scripts/1_data … 6_report/` | one folder per phase; every result is made by one of these |
| `reports/` | all result tables (CSV / Markdown) quoted in this report |
| `reference/` | rulebook + AI-checked reference labels (frozen) |
| `notebooks/` | data exploration and data quality |
| `web/` | the phone app |
| `tests/` | 77 automatic tests (`.venv/bin/python -m pytest`) |

## 10. Credits

- **Food data and photos:** [Open Food Facts](https://world.openfoodfacts.org) (ODbL / CC BY-SA).
- **Ingredient-list detection data:** Open Food Facts *ingredient-detection* dataset (CC BY-SA 4.0).
- **Tools:**
  - Tesseract and Tesseract.js (Apache 2.0)
  - DuckDB, pandas, scikit-learn, FastAPI
  - Vercel free tier
