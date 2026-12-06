#!/usr/bin/env bash
# ONE command that rebuilds every result in this project, in order.
#
#   ./reproduce.sh            run everything (several hours: big download, near-duplicate search, photo download)
#   ./reproduce.sh --dry-run  only list the steps
#
# Downloads are skipped when the files are already on disk. Everything else is re-run.
# Note: the final TEST evaluations (Phase 3 and 4) were first run ONCE, before later fixes. Re-running them now
# measures the CURRENT code, so a few numbers can differ slightly from the frozen ones in REPORT.md.
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
DRY=${1:-}
n=0

step() {                       # step "description" command...
  n=$((n + 1)); local what=$1; shift
  echo; echo "== [$n] $what"; echo "   $*"
  [ "$DRY" = "--dry-run" ] && return 0
  local t0=$SECONDS; "$@"; echo "   done in $((SECONDS - t0)) s"
}
missing() { [ "$DRY" = "--dry-run" ] || [ ! -e "$1" ]; }   # true if the file must still be downloaded

# ---- Phase 0: setup
step "Check setup (Python packages + Tesseract)"           $PY scripts/1_data/check_setup.py

# ---- Phase 1: data
if missing data/raw/off_products.parquet || missing data/raw/taxonomy/ingredients.json; then
  step "Download Open Food Facts (~1.5 GB) + taxonomy"     $PY scripts/1_data/download_data.py
fi
step "Clean the data"                                      $PY scripts/1_data/clean_data.py
step "Find near-duplicate texts"                           $PY scripts/1_data/find_near_duplicates.py
step "Brand-held-out train / validation / test split"      $PY scripts/1_data/split_data.py
step "Independent check: no near-copies across splits"     $PY scripts/1_data/check_split_similarity.py 2000
step "Same check on a simple random split (comparison)"    $PY scripts/1_data/check_split_similarity.py 2000 random
step "Write notebook 1 (explore)"                          $PY scripts/1_data/make_explore_notebook.py
step "Write notebook 2 (data quality)"                     $PY scripts/1_data/make_quality_notebook.py
for nb in notebooks/01_explore_data.ipynb notebooks/02_data_quality.ipynb; do
  step "Execute $nb"                                       $PY -m jupyter nbconvert --to notebook --execute --inplace "$nb"
done

# ---- Phase 2: rule-based checker (validation only)
step "Word counts for misspelling detection (train only)"  $PY scripts/2_rules/build_word_counts.py
step "Score the rules on validation"                       $PY scripts/2_rules/evaluate_rules.py validation
step "Other allergens (celery, mustard, lupin, sulphites)" $PY scripts/2_rules/evaluate_other_allergens.py
step "Indian allergen names"                               $PY scripts/2_rules/evaluate_indian_allergens.py

# ---- Phase 3: machine learning
step "Rules under simulated OCR damage"                    $PY scripts/3_ml/rules_under_ocr_noise.py
step "Train TF-IDF + logistic regression (9 models)"       $PY scripts/3_ml/train_ml.py
step "Compare rules / ML / both on validation"             $PY scripts/3_ml/evaluate_ml.py
step "FINAL test + reference-set evaluation"               $PY scripts/3_ml/final_evaluation.py

# ---- Phase 4: photos
if missing data/raw/photos/manifest.csv; then
  step "Download 200 test photos (slow server)"            $PY scripts/4_photos/download_photos.py
fi
if missing data/raw/photos_val; then
  step "Download 40 validation photos (for tuning)"        $PY scripts/4_photos/download_photos.py --tuning
fi
if missing data/raw/ingredient_detection/ingredient_detection_dataset_train.jsonl.gz; then
  mkdir -p data/raw/ingredient_detection
  for f in ingredient_detection_dataset_train.jsonl.gz ingredient_detection_dataset_test.jsonl.gz README.md; do
    step "Download ingredient-detection data: $f" curl -fL -o "data/raw/ingredient_detection/$f" \
      "https://huggingface.co/datasets/openfoodfacts/ingredient-detection/resolve/main/$f"
  done
fi
step "Tune image clean-up for OCR (validation photos)"     $PY scripts/4_photos/tune_ocr.py
step "Train the ingredient-list finder"                    $PY scripts/4_photos/train_extractor.py
step "Compare OCR engines (validation photos)"             $PY scripts/4_photos/compare_ocr_engines.py
step "Tune photo-quality tips (validation photos)"         $PY scripts/4_photos/tune_quality.py
step "FINAL photo evaluation (200 test photos)"            $PY scripts/4_photos/evaluate_photos.py

# ---- Phase 5: app package
step "Drug names + allergy families (NLM RxNav, internet)"  $PY scripts/7_features/build_drug_data.py
step "Build the Vercel app folder"                         $PY scripts/5_app/build_vercel.py

# ---- Phase 7: new features
step "Barcode scan on 300 validation products (live OFF, cached)" $PY scripts/7_features/evaluate_barcode.py
step "Diets on validation (OFF tags + pack claims)"         $PY scripts/7_features/evaluate_diets.py
step "Diets vs AI-checked Jain/halal sample"               $PY scripts/7_features/compare_diet_sample.py
step "Phone OCR settings on 40 validation photos (Chrome)" $PY scripts/7_features/phone_ocr_batch.py
# (heavy: 400 photo readings in Chrome; the script restarts the browser every 25 photos to stay within memory.
#  It was not repeated in the 2026-11-27 reproduction run; see REPORT.md section 9.)
step "Phone OCR: one run on test photos"                    $PY scripts/7_features/phone_ocr_batch.py --test
step "Medicine reader on openFDA labels (validation)"       $PY scripts/7_features/evaluate_medicines.py
step "Medicine reader on openFDA labels (test, once)"       $PY scripts/7_features/evaluate_medicines.py --test

# ---- unit tests (at the end: they need the data, models and drug list built above)
step "Unit tests"                                          $PY -m pytest -q
step "Barcode camera check (fake camera, Chrome, internet)" node scripts/7_features/barcode_camera_check.mjs

# ---- Phase 6: report
step "Make REPORT.pdf from REPORT.md"                      $PY scripts/6_report/make_pdf.py

echo; echo "All $n steps finished. Results are in reports/."
