# Allergy Label Risk Checker

Scan a food label (photo or barcode) or a medicine label, and the app tells you if it fits **your** allergies and
diet: 🔴 **Don't eat / don't take this** · 🟡 **Be careful / ask first** · 🟢 **Looks safe / none found**, together
with the exact word that caused the warning.

- **Food:** the 9 main allergens with hidden names (whey = milk, besan = chickpea), plus any other allergy you type.
- **Barcode:** looks the product up in Open Food Facts (only the number is sent).
- **Diets:** vegan, vegetarian (no egg), eggetarian, Jain, halal.
- **Medicines:** your drug allergies, their drug families and known cross-reactions (2022 drug allergy guideline),
  and your food allergies/diet in the tablet fillers.

**Try it:** https://allergy-label-checker.vercel.app (Phase 5 version; barcode, diets and medicines are not
published yet)  
**Full report** (data, methods, results, mistakes, future work): [REPORT.md](REPORT.md)

> ⚠️ **Not medical advice. Always check the real label, and ask your doctor or pharmacist before taking a medicine.**

## Run it on your Mac
```bash
brew install tesseract
/opt/homebrew/bin/python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt && .venv/bin/pip install -e .
.venv/bin/python scripts/1_data/check_setup.py        # should end with "Setup is ready!"
.venv/bin/uvicorn label_checker.api:app --reload      # open http://localhost:8000
```
The app needs the trained models in `models/` and the drug list in `data/processed/drugs.json`. They are not in
git, so build them once with `./reproduce.sh`. On a Mac, photos are read with Apple Vision.

## Reproduce every result
```bash
./reproduce.sh --dry-run    # list the 39 steps
./reproduce.sh              # run everything (several hours: downloads, training, photo tests)
```

## Project map
| Folder | Contents |
|---|---|
| `src/label_checker/` | the checker (allergens, parser, matcher, OCR, list finder, barcode, diets, medicines, API) |
| `scripts/1_data` … `7_features` | one folder per project phase |
| `reports/` | result tables used in REPORT.md |
| `reference/` | rulebooks (allergens, diets, medicines) + AI-checked reference labels |
| `notebooks/` | data exploration |
| `web/` | the phone app |
| `tests/` | automatic tests: `.venv/bin/python -m pytest` |

## Update the live app
```bash
.venv/bin/python scripts/5_app/build_vercel.py && cd deploy/vercel && npx vercel@66.6.0 deploy --prod --yes
```

## Credits
Food data and photos: [Open Food Facts](https://world.openfoodfacts.org) (ODbL / CC BY-SA), including the
ingredient-detection dataset (CC BY-SA 4.0). Medicine data: this product uses publicly available data from the
U.S. National Library of Medicine (NLM), National Institutes of Health; NLM is not responsible for the product and
does not endorse it. Medicine test labels: openFDA. Medicine rules: Khan DA et al., *Drug allergy: A 2022 practice
parameter update*, J Allergy Clin Immunol 2022;150:1333-93. OCR: Tesseract / Tesseract.js. Barcodes: ZXing.
