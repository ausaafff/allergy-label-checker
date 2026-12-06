# Phase 3: final results (rules vs ML vs rules + ML)

One-time evaluation with `scripts/3_ml/final_evaluation.py`, committed **before** its first run (commit `0da90fd`),
thresholds frozen from validation (`reports/frozen_thresholds.json`). Nothing was changed after seeing these numbers.

"Recall" = share of real allergens that got a warning. "Precision" = share of warnings that were real.

## 1. Test split (48,842 products never used for building or tuning)
Answer key: Open Food Facts "contains" labels (which have known mistakes, see `reports/reference_vs_off.md`).

| Text | System | Recall | Precision | Missed | False alarms |
|---|---|---|---|---|---|
| clean | rules (AVOID only) | 96.6% | 87.2% | 1,961 | 8,160 |
| clean | rules (any warning) | 99.1% | 79.3% | 544 | 14,929 |
| clean | ML | 97.5% | 85.0% | 1,450 | 9,949 |
| clean | **rules + ML** | **99.3%** | 78.0% | **414** | 16,149 |
| 3% simulated OCR damage | rules (any warning) | 96.6% | 77.4% | 404 | 3,312 |
| 3% simulated OCR damage | ML | 96.9% | 84.0% | 365 | 2,163 |
| 3% simulated OCR damage | **rules + ML** | **98.8%** | 75.9% | **137** | 3,677 |
| 8% simulated OCR damage | rules (any warning) | 92.6% | 76.5% | 871 | 3,346 |
| 8% simulated OCR damage | ML | 95.8% | 83.0% | 489 | 2,302 |
| 8% simulated OCR damage | **rules + ML** | **98.0%** | 74.6% | **238** | 3,912 |

(Damaged rows use a fixed 10,000-product test sample.) Test results match validation within ~0.5 points,
so the choices made on validation did not over-fit it.

## 2. AI-checked reference set (195 real ingredient lists)
| Answer key | System | Recall | Precision | Missed |
|---|---|---|---|---|
| checked "contains" | rules (AVOID only) | 99.7% | 93.9% | 1 |
| checked "contains" | ML | 95.5% | 80.7% | 14 |
| checked "contains" | rules + ML | 100% | 73.2% | 0 |
| checked "contains" | *Open Food Facts tags* | *90.7%* | *91.3%* | *29* |
| everything the label mentions (contains / may contain / unsure) | rules (any warning) | 98.8% | 97.1% | 5 |
| everything the label mentions | rules + ML | 98.8% | 95.5% | 5 |
| everything the label mentions | *Open Food Facts tags* | *89.5%* | *91.1%* | *43* |

**Important caveat (circularity):** the reference labels were made by Claude using `reference/RULEBOOK.md`, and the
rule checker was built from that same rulebook. So the rules are *expected* to agree with these labels; their high
score here is not independent evidence. ML (trained on Open Food Facts labels) is the more independent check.

**The 5 remaining misses:** 3 were labelled "unsure" (e.g. "imitation crab meat" might be fish; "seeds" might be
sesame) and 2 are real gaps in our name lists, found only now and **not fixed** (fixing after seeing test results
would make these numbers dishonest):
- R154: "Treenuts" written as one word (we only know "tree nut").
- R146: "cereals" in a factory warning (usually means gluten cereals).
Also seen: R125 "pearut buter" (OCR damage) was correctly flagged as a *possible* peanut (CAUTION).

## 3. Honest conclusion: which is better?
- **On clean text the rules win.** They know exact hidden names, give a precise reason, and ML alone misses more
  (1,450 vs 544 on test). ML alone is *not* better than the rules.
- **On damaged text ML wins.** At 8% simulated OCR damage ML alone misses 489 allergens vs 871 for the rules,
  because letter pieces still match when a word is broken.
- **The best system is the combination (rules + ML):** fewest missed allergens everywhere
  (clean 414, 8% damage 238 — 73% fewer than rules alone), at a cost of a few points of precision (more false alarms).
  Given the project's first rule (missing an allergen is worse than a false alarm), **rules + ML is the system to use**.
- **In the app:** a rule finding gives AVOID/CAUTION with the exact word; an ML-only finding is a guess, so it should
  give CAUTION ("possible milk, the text may be damaged"), never a confident AVOID.

## 4. Limits
- OCR damage is simulated; real photos are measured in Phase 4.
- Test answer key = Open Food Facts labels (they miss some allergens and turn some warnings into "contains").
- Reference set: small (195), labelled by an AI, and not independent from the rules (see caveat).
- ML only covers the 9 core allergens; any other allergy uses name lists only.
