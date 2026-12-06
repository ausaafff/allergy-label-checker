# AI-checked reference set vs Open Food Facts labels

Labels in `reference/labels.csv` were made blind by Claude (an AI) following `reference/RULEBOOK.md`,
and frozen in git (commit `c9240b6`) **before** `reference/key.csv` or any Open Food Facts label was looked at.

## 1. Self-consistency (20 hidden repeats)
- 20 / 20 repeated products received identical answers (360 / 360 yes/no decisions).
- **Caveat:** for an AI reading the *exact same text* twice, identical answers are expected. This shows the
  rulebook was applied the same way each time; it is much weaker evidence than a human repeating themselves.

## 2. Agreement on 195 real ingredient lists
(200 products minus 5 marked "not an ingredient list"; the 20 repeats are not counted twice.)

| | Open Food Facts found | OFF missed | OFF extra (not in my labels) |
|---|---|---|---|
| **contains** | 282 of 311 (**90.7%**) | 29 | 27 |
| **may contain** | 61 of 94 (**64.9%**) | 33 | 34 |

## 3. Every "contains" disagreement, reviewed (56 cases)

| Category | Count | Examples |
|---|---|---|
| **OFF missed an allergen that is plainly listed** | 21 | "sea bream fillet" → no fish; "whole milk" → no milk; "egg whites", "provolone cheese", "dried whey", "soya lecithin", "100% peanut"; OCR/typos: "pearut", "soy lecithen", "sesam" |
| **OFF counted a "may contain" warning as "contains"** | 21 | R194 curry: whole may-contain list (milk, egg, peanut, tree nuts, soy, fish, sesame) became "contains"; R128, R169, R047, R099 … |
| **Other OFF mistakes** | 3 | R058: no wheat anywhere in the text; R150: "fill it with … cheese" (a serving suggestion) → milk; R210: artificial "butter" flavouring → milk |
| **Rulebook difference** (both defensible) | 10 | soybean oil counted as soy by our rulebook (4); oats (2: we count non-gluten-free oats, OFF did not on R177; OFF counts gluten-free oats on R161); pine nuts and almond oil counted as tree nuts (2); "wheat grass" counted as wheat (1); coconut declared as a tree nut on a US label (1) |
| **Cannot tell** (text cut off) | 1 | R170: "CONTAINS 2% OR LESS O…" |

**Cases where my label broke the rulebook:** none found on re-review. *This review was done by the same AI
that made the labels, so it is not independent.* Labels were not changed.

"May contain" disagreements were not reviewed one by one.

## 4. What this means for the project
- Open Food Facts' "contains" tags are right most of the time, but **not a perfect answer key**. In our sample, most
  disagreements were Open Food Facts mistakes, especially (a) missing plainly listed allergens and
  (b) turning "may contain" warnings into "contains".
- So **scores measured against Open Food Facts tags will under-rate a correct checker**: if our app correctly says
  "may contain sesame" where OFF says "contains sesame", it gets counted as wrong.
- Therefore we report results on **both**: the large test split (OFF labels) and this reference set (checked labels).
- Our rulebook makes a few **safety-first choices** that differ from Open Food Facts (e.g. soybean oil counts as soy).
  These are stated openly, not hidden.
- The sample is small: per-allergen numbers are tiny (e.g. 9 shellfish products), so read them as rough.
- The 80 rare-allergen products were picked using OFF tags, which favours products OFF already detected;
  the true OFF miss rate is probably a little higher than shown here.
