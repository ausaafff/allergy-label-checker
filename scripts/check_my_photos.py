"""Check YOUR OWN label photos with the full pipeline (Phase 4, last part).

1. Put photos (jpg/png/heic not supported -> export as jpg) into the folder  my_photos/  in the project.
   That folder is git-ignored: your photos are never committed. This script only READS them.
2. Optional: create my_photos/expected.csv with two columns, to get a score:
       file,allergens
       biscuits.jpg,"milk;wheat_gluten;soy"
       chips.jpg,""
   (allergen names: milk, egg, peanut, tree_nuts, soy, wheat_gluten, fish, shellfish, sesame)
3. Run:  .venv/bin/python scripts/check_my_photos.py [auto|tesseract|apple_vision|rapidocr]   (auto = Apple Vision on a Mac)
Output: printed per photo + reports/my_photos_results.md (text only, no images).
"""
import csv
import os
import sys

os.environ["OMP_THREAD_LIMIT"] = "2"

from label_checker.allergens import CORE_KEYS, core_allergens
from label_checker.data import ROOT
from label_checker.pipeline import analyse_photo

FOLDER = ROOT / "my_photos"
ENGINE = sys.argv[1] if len(sys.argv) > 1 else "auto"
profile = list(core_allergens().values())
files = sorted(p for p in FOLDER.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}) if FOLDER.exists() else []
if not files:
    print(f"No photos found. Put .jpg/.png photos into: {FOLDER}")
    raise SystemExit(0)

expected = {}
if (FOLDER / "expected.csv").exists():
    with open(FOLDER / "expected.csv") as fh:
        expected = {r["file"]: set(filter(None, r["allergens"].split(";"))) for r in csv.DictReader(fh)}

lines, tp, fn, fp = [f"# My photos: results (OCR engine: {ENGINE})\n"], 0, 0, 0
for f in files:
    a = analyse_photo(f.read_bytes(), profile, engine=ENGINE)
    flagged = {k for k in CORE_KEYS if a.verdicts[k].status != "SAFE"}
    out = [f"## {f.name}: overall {a.overall}",
           f"- letters read: {sum(c.isalpha() for c in a.ocr_text)}, list found by: {a.extraction.method}",
           f"- ingredient list read: {' '.join(a.extraction.text.split())[:400]}"]
    out += [f"- {v.allergen.display_name}: {v.status}: {v.reasons[0]}" for v in a.verdicts.values() if v.status != "SAFE"]
    out += [f"- note: {n}" for n in a.notes]
    if f.name in expected:
        exp = expected[f.name]
        tp += len(exp & flagged); fn += len(exp - flagged); fp += len(flagged - exp)
        out.append(f"- expected: {sorted(exp) or 'none'} | MISSED: {sorted(exp - flagged) or 'none'} | "
                   f"extra warnings: {sorted(flagged - exp) or 'none'}")
    print("\n".join(out) + "\n")
    lines += out + [""]
if expected:
    summary = (f"\nScore on photos with expected.csv: recall {tp / max(tp + fn, 1):.1%} "
               f"(missed {fn}), precision {tp / max(tp + fp, 1):.1%} (extra warnings {fp})")
    print(summary)
    lines.append(summary)
(ROOT / "reports" / f"my_photos_results_{ENGINE}.md").write_text("\n".join(lines) + "\n")
print(f"Saved reports/my_photos_results_{ENGINE}.md ({len(files)} photos)")
