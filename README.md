# Allergy Label Risk Checker

Take a photo of a food label, and the app tells you if it is safe for **your** allergies:
🔴 **Don't eat this** · 🟡 **Be careful** · 🟢 **Looks safe**, together with the exact word that caused the warning.

**Try it:** https://allergy-label-checker.vercel.app  
**Full report** (data, methods, results, mistakes, future work): [REPORT.md](REPORT.md)

> ⚠️ **Not medical advice. Always check the real label.**

## Run it on your Mac
```bash
brew install tesseract
/opt/homebrew/bin/python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt && .venv/bin/pip install -e .
.venv/bin/python scripts/1_data/check_setup.py        # should end with "Setup is ready!"
.venv/bin/uvicorn label_checker.api:app --reload      # open http://localhost:8000
```
The app needs the trained models in `models/`. They are not in git, so build them once with `./reproduce.sh`.
On a Mac, photos are read with Apple Vision.

## Reproduce every result
```bash
./reproduce.sh --dry-run    # list the 30 steps
./reproduce.sh              # run everything (several hours: downloads + training)
```

## Project map
| Folder | Contents |
|---|---|
| `src/label_checker/` | the checker (allergen names, parser, matcher, OCR, list finder, API) |
| `scripts/1_data` … `5_app` | one folder per project phase |
| `reports/` | result tables used in REPORT.md |
| `reference/` | rulebook + AI-checked reference labels |
| `notebooks/` | data exploration |
| `web/` | the phone app |
| `tests/` | automatic tests: `.venv/bin/python -m pytest` |

## Update the live app
```bash
.venv/bin/python scripts/5_app/build_vercel.py && cd deploy/vercel && npx vercel@66.6.0 deploy --prod --yes
```

## Credits
Data and photos: [Open Food Facts](https://world.openfoodfacts.org) (ODbL / CC BY-SA), including the
ingredient-detection dataset (CC BY-SA 4.0). OCR: Tesseract / Tesseract.js.
