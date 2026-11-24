# Allergy Label Risk Checker

Take a photo of a food label, choose your allergies, and get a result:
**SAFE** (green), **CAUTION** (yellow), or **AVOID** (red). The app also shows which ingredient caused the warning and why.

> ⚠️ **Not medical advice. Always check the real label.**

Covers English labels and 9 allergens: milk, egg, peanut, tree nuts, soy, wheat/gluten, fish, shellfish, sesame.

## Safety rules
- Missing an allergen is worse than a false alarm. When the app is unsure, it says **CAUTION**.
- Photos are processed in memory only and are **never saved**.

## Setup (macOS, Apple Silicon)
1. Install Tesseract OCR (skip this if you already have it): `brew install tesseract`
2. Create the virtual environment and install packages:
   ```bash
   /opt/homebrew/bin/python3.12 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
3. Check that everything works:
   ```bash
   .venv/bin/python scripts/check_setup.py
   ```
   It should end with `All checks passed. Setup is ready!`

## Folder map
| Folder | What goes there |
|---|---|
| `data/raw/` | Downloaded data (not saved in git, too big) |
| `data/processed/` | Cleaned data and train/validation/test splits (not in git) |
| `notebooks/` | Jupyter notebooks for exploring data |
| `src/label_checker/` | The project's Python code |
| `scripts/` | Small runnable helper scripts |
| `tests/` | Automatic tests |
| `reports/` | Results tables and the final report |

## Progress
- [x] Phase 0: Setup
- [ ] Phase 1: Get and understand the data
- [ ] Phase 2: Rule-based checker
- [ ] Phase 3: Machine learning model
- [ ] Phase 4: Reading real photos (OCR)
- [ ] Phase 5: Streamlit web app
- [ ] Phase 6: Report

## Credits
Food data comes from [Open Food Facts](https://world.openfoodfacts.org/), a free, open database made by volunteers.
The data is available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/).
