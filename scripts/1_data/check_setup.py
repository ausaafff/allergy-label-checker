"""Phase 0 smoke test: checks that Python, our packages, and Tesseract OCR all work.

Run with:  .venv/bin/python scripts/1_data/check_setup.py
"""
import importlib
import sys

from PIL import Image, ImageDraw, ImageFont

print(f"Python version: {sys.version.split()[0]}")

# 1) Can we import every package we installed?
packages = ["duckdb", "pandas", "pyarrow", "matplotlib", "pytesseract", "PIL", "pytest"]
for name in packages:
    module = importlib.import_module(name)
    version = getattr(module, "__version__", "ok")
    print(f"  [OK] {name} {version}")

# 2) Can Python find the Tesseract program?
import pytesseract

print(f"Tesseract version: {pytesseract.get_tesseract_version()}")

# 3) Can Tesseract read text? We draw a tiny fake label IN MEMORY (never saved to disk).
image = Image.new("RGB", (700, 120), "white")
draw = ImageDraw.Draw(image)
try:
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 48)
except OSError:
    font = ImageFont.load_default()
draw.text((20, 30), "INGREDIENTS: MILK", fill="black", font=font)

text = pytesseract.image_to_string(image).strip()
print(f"OCR read: {text!r}")

if "MILK" in text.upper():
    print("\nAll checks passed. Setup is ready!")
else:
    print("\nOCR ran but did not read 'MILK' correctly. Something needs fixing.")
    sys.exit(1)
