"""Phase 5: build the folder that is deployed to Vercel (free Hobby plan).

On Vercel the PHONE reads the photo (Tesseract.js, web/phone_ocr.js) and sends only text, because Vercel cannot
install the Tesseract program. Vercel serves:
  public/            -> the phone page (index.html at "/", other files at "/static/...")
  api/index.py       -> a Python function running our FastAPI checker for every "/api/..." request
  src/, models/, data/  -> code + small models + word lists, bundled into the function (vercel.json includeFiles)

Run:     .venv/bin/python scripts/build_vercel.py
Deploy:  cd deploy/vercel && npx vercel@66.6.0 deploy --prod
"""
import json
import shutil
from importlib.metadata import version

from label_checker.data import ROOT

OUT = ROOT / "deploy" / "vercel"
if OUT.exists():
    shutil.rmtree(OUT)
(OUT / "src").mkdir(parents=True)

shutil.copytree(ROOT / "src" / "label_checker", OUT / "src" / "label_checker",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"))
(OUT / "models").mkdir()
for f in ["ml_model.joblib", "extractor.joblib", "thresholds.json"]:
    shutil.copy2(ROOT / "models" / f, OUT / "models" / f)
(OUT / "data" / "processed").mkdir(parents=True)
shutil.copy2(ROOT / "data" / "processed" / "word_counts.json", OUT / "data" / "processed")
shutil.copytree(ROOT / "data" / "raw" / "taxonomy", OUT / "data" / "raw" / "taxonomy")

# phone page: index.html at "/", everything else at "/static/..."
(OUT / "public" / "static").mkdir(parents=True)
for f in (ROOT / "web").iterdir():
    if f.is_file():
        shutil.copy2(f, OUT / "public" / ("index.html" if f.name == "index.html" else f"static/{f.name}"))

(OUT / "api").mkdir()
(OUT / "api" / "index.py").write_text('''"""Vercel Python function: our FastAPI checker. The phone reads photos (no Tesseract program on Vercel)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
os.environ.setdefault("LABEL_CHECKER_OCR", "none")

from label_checker.api import app  # noqa: E402,F401
''')

packages = ["fastapi", "pydantic", "python-multipart", "pillow", "numpy", "scipy", "scikit-learn", "joblib",
            "pytesseract"]
(OUT / "requirements.txt").write_text("".join(f"{p}=={version(p)}\n" for p in packages))
(OUT / ".python-version").write_text("3.12\n")

(OUT / "vercel.json").write_text(json.dumps({
    "rewrites": [{"source": "/api/(.*)", "destination": "/api/index"}],
    "functions": {"api/index.py": {"includeFiles": "{src,models,data}/**", "maxDuration": 60}},
}, indent=2) + "\n")
(OUT / ".vercelignore").write_text("__pycache__\n*.pyc\n.DS_Store\n")

total = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
print(f"Built {OUT} ({total / 1e6:.1f} MB, {sum(1 for f in OUT.rglob('*') if f.is_file())} files)")
