# Diets vs the AI-checked sample (Jain, halal)

39 random VALIDATION lists (40-600 characters, so each could be judged carefully; 1 soap excluded).
Labels written blind and frozen before comparing (commit def521c). AI-checked, not human gold.
NOT independent any more: fixes were made after the first comparison on this sample. The independent result is `reports/diet_sample_results_before_fixes.md`.

## jain

- Same colour: 38/39.
- Should warn (red or yellow): 26; app warned: 25/26.
- App LESS careful than the label (dangerous direction): 1.
- App MORE careful (false alarm): 0.

  - Less careful #17: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. Families differ (e.g. dried ginger, mushrooms); we don't check natural flavourings.

## halal

- Same colour: 38/39.
- Should warn (red or yellow): 17; app warned: 16/17.
- App LESS careful than the label (dangerous direction): 1.
- App MORE careful (false alarm): 0.

  - Less careful #24: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. We can't see how meat was slaughtered: look for a halal certificate.

