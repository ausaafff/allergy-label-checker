"""Phase 5, step 4: build the folder that is deployed to the cloud (Render free tier; Hugging Face Docker Spaces
now need a paid PRO plan, found 2026-11-25).

Creates deploy/space/ (git-ignored) with ONLY what the online app needs:
  src/label_checker/ (code), web/ (phone page), models/ (ML model 16 MB, list finder 2 MB, thresholds),
  data/processed/word_counts.json, data/raw/taxonomy/*.json, Dockerfile, requirements.txt, README.md.
Big training files (data, train_X.npz ...) are NOT included.

Run:     .venv/bin/python scripts/build_space.py
Test:    cd deploy/space && docker build -t label-checker . && docker run -p 7860:7860 label-checker
"""
import shutil
from importlib.metadata import version

from label_checker.data import ROOT

OUT = ROOT / "deploy" / "space"
if OUT.exists():
    shutil.rmtree(OUT)
(OUT / "src").mkdir(parents=True)

shutil.copytree(ROOT / "src" / "label_checker", OUT / "src" / "label_checker",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.egg-info"))
shutil.copytree(ROOT / "web", OUT / "web")
(OUT / "models").mkdir()
for f in ["ml_model.joblib", "extractor.joblib", "thresholds.json"]:
    shutil.copy2(ROOT / "models" / f, OUT / "models" / f)
(OUT / "data" / "processed").mkdir(parents=True)
shutil.copy2(ROOT / "data" / "processed" / "word_counts.json", OUT / "data" / "processed")
shutil.copytree(ROOT / "data" / "raw" / "taxonomy", OUT / "data" / "raw" / "taxonomy")

# exact versions from our environment, so the saved models load the same way online
packages = ["fastapi", "uvicorn", "python-multipart", "pydantic", "pillow", "numpy", "scipy", "scikit-learn",
            "joblib", "pytesseract"]
(OUT / "requirements.txt").write_text("".join(f"{p}=={version(p)}\n" for p in packages))

(OUT / "Dockerfile").write_text("""\
# Allergy Label Checker - cloud version (Hugging Face Spaces, Docker)
FROM python:3.12-slim

# Tesseract = the free OCR program (Apple Vision only exists on Macs, so the cloud uses Tesseract)
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \\
    && rm -rf /var/lib/apt/lists/*

# Hugging Face runs the app as user 1000
RUN useradd -m -u 1000 user
WORKDIR /app
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=user . .
USER user

# ONE thread for Tesseract and the maths libraries: on a tiny shared CPU (0.1 CPU on Render free), several
# threads fighting over the CPU made one photo take 200-500 s instead of ~40 s.
ENV PYTHONPATH=/app/src LABEL_CHECKER_OCR=tesseract PYTHONUNBUFFERED=1 \\
    OMP_THREAD_LIMIT=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
EXPOSE 7860
# --no-access-log: request details are not logged (photos are never saved or logged)
# Render (and others) tell the app which port to use in $PORT; default 7860.
CMD ["sh", "-c", "uvicorn label_checker.api:app --host 0.0.0.0 --port ${PORT:-7860} --no-access-log"]
""")

(OUT / "README.md").write_text("""\
---
title: Allergy Label Checker
emoji: 🥜
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
license: cc-by-sa-4.0
short_description: Photo of a food label -> SAFE / CAUTION / AVOID for your allergies
---

# Allergy Label Checker (student project)

**Not medical advice. Always check the real label.**

Take a photo of a food label; the app reads the ingredients and checks them against your allergies
(9 tested allergens + any other allergy you add). Photos are processed in memory and never saved.
Your allergy list is stored only on your phone.

Data: Open Food Facts (ODbL / CC BY-SA), including the ingredient-detection dataset (CC BY-SA 4.0).
""")

# Render "Blueprint": one-click setup of a FREE Docker web service from this folder's GitHub repo.
(OUT / "render.yaml").write_text("""\
services:
  - type: web
    name: allergy-label-checker
    runtime: docker
    plan: free
    healthCheckPath: /api/health
    envVars:
      - key: LABEL_CHECKER_OCR
        value: tesseract
""")
(OUT / ".gitignore").write_text("__pycache__/\n*.pyc\n.DS_Store\n")

total = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
print(f"Built {OUT} ({total / 1e6:.1f} MB, {sum(1 for f in OUT.rglob('*') if f.is_file())} files)")
print((OUT / "requirements.txt").read_text())
