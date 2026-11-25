# The student's own photos (3 iPhone photos, 2026-11-25)

Truth below = what Claude (an AI) read on the photos, not a human check.

| Photo | Label says | FIRST run (honest test result) | After fixes |
|---|---|---|---|
| IMG_9654 nut snack (photo taken sideways) | almonds, cashews, peanuts; facility processes nuts, whole grain, peanuts, seeds | **SAFE for everything: dangerous miss** (OCR read sideways text as junk) | AVOID peanut, tree nuts |
| IMG_9656 protein bar | peanut protein, milk chocolate, milk solids; may contain soy & tree nuts | milk + peanut AVOID, soy CAUTION; **missed tree nuts** (OCR "Soy&TreeNuts") | + tree nuts CAUTION (matches label) |
| IMG_9658 ketchup | none of the 9 | CAUTION wheat (false alarm: OCR "rasta" ~ "pasta") | unchanged false alarm |

**First run: 1 dangerous miss, 1 partial miss, 1 false alarm on 3 photos.** This is the honest result; after the
fixes below these 3 photos are no longer an independent test.

Fixes made because of these photos (and gaps already seen at the Phase 3 test):
1. `ocr.read_photo`: if the first reading has < 15 real food words, retry the photo rotated 90/270/180 degrees.
2. `pipeline.analyse_photo`: too few food words, or no ingredient list found -> never SAFE (CAUTION + "retake/correct").
   Cut-off 15 chosen on the 40 VALIDATION photos (flags 12/40, of which 7 were really badly read; a rough signal).
3. Name lists: "treenut(s)" as one word; "cereals containing gluten".
Validation regression check (rules): any-warning recall 99.0% (misses 564 -> 555); no allergen got worse.
NOTE: the Phase 3 and Phase 4 TEST numbers in other reports were measured BEFORE these fixes and were not re-run.
