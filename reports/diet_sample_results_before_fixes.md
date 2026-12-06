# Diets vs the AI-checked sample (Jain, halal)

39 random VALIDATION lists (40-600 characters, so each could be judged carefully; 1 soap excluded).
Labels written blind and frozen before comparing (commit def521c). AI-checked, not human gold.

## jain

- Same colour: 36/39.
- Should warn (red or yellow): 26; app warned: 23/26.
- App LESS careful than the label (dangerous direction): 3.
- App MORE careful (false alarm): 0.

  - Less careful #10: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. Families differ (e.g. dried ginger, mushrooms); we don't check natural flavourings.
  - Less careful #33: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. Families differ (e.g. dried ginger, mushrooms); we don't check natural flavourings.
  - Less careful #40: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. Families differ (e.g. dried ginger, mushrooms); we don't check natural flavourings.

## halal

- Same colour: 29/39.
- Should warn (red or yellow): 17; app warned: 10/17.
- App LESS careful than the label (dangerous direction): 7.
- App MORE careful (false alarm): 3.

  - Less careful #2: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. We can't see how meat was slaughtered: look for a halal certificate.
  - Less careful #10: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. We can't see how meat was slaughtered: look for a halal certificate.
  - Less careful #24: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. We can't see how meat was slaughtered: look for a halal certificate.
  - Less careful #29: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. We can't see how meat was slaughtered: look for a halal certificate.
  - Less careful #32: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. We can't see how meat was slaughtered: look for a halal certificate.
  - Less careful #34: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. We can't see how meat was slaughtered: look for a halal certificate.
  - Less careful #40: label CAUTION, app SAFE (nothing found): Nothing against your diet was found. We can't see how meat was slaughtered: look for a halal certificate.
  - More careful #4: label CAUTION, app AVOID (turkey bacon): Not halal: 'bacon' found in 'turkey bacon'.
  - More careful #17: label SAFE, app CAUTION (lactase enzyme): Check 'lactase enzyme': it can come from animals or plants.
  - More careful #39: label SAFE, app CAUTION (free-range chicken egg): Check 'free-range chicken egg': look for a halal certificate.

