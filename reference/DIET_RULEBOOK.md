# Diet rulebook (Phase 7, Part 2)

Status: decisions made 2026-11-26; FROZEN before diet code is written (changes go in a dated 'Changes' section).
Written BEFORE any diet code, like `RULEBOOK.md` for allergens. The code must follow this file.
Results use the same colours as allergies:

- **AVOID (red):** the ingredient is clearly not allowed in this diet (e.g. gelatin for vegetarians).
- **CAUTION (yellow):** it *depends* how the ingredient was made, or followers of the diet disagree (e.g. E471 can
  come from plants or animals). The app says why and asks the user to check (e.g. a vegan/veg/halal logo).
- **SAFE (green):** none of the names below were found. Wording: "Nothing against your diet was found."

## Where the names come from

1. **Open Food Facts ingredient taxonomy** (`data/raw/taxonomy/ingredients.json`): about 940 ingredients carry
   `vegan` / `vegetarian` = yes / no / maybe. A child ingredient inherits from its parents (e.g. *pork gelatin* ->
   *gelatin*). `no` -> AVOID, `maybe` -> CAUTION, unless this rulebook overrides it (section "Overrides").
2. **Hand-written lists in this file** for what the taxonomy does not cover (Jain root vegetables, halal, Indian names).
3. Definitions used:
   - **Vegan:** The Vegan Society's definition: no food from animals (meat, fish, shellfish, eggs, milk, honey,
     and animal-derived additives).
   - **Vegetarian (Indian meaning):** India's food labelling rules (FSSAI veg/non-veg green/brown dot) count **eggs as
     non-vegetarian**; milk products and honey are vegetarian. Most Indian users mean this.
   - **Eggetarian:** vegetarian + eggs (common in India; also the usual Western "lacto-ovo vegetarian").
   - **Jain:** vegetarian (no egg), **plus no honey, no root vegetables** (onion, garlic, potato, carrot, radish,
     beetroot, sweet potato, fresh ginger/turmeric...), no alcohol. Practice varies between families (e.g. dried
     ginger/turmeric, mushrooms, fermented foods), so those are CAUTION, not AVOID.
   - **Halal:** Codex Alimentarius "General guidelines for use of the term halal" (CAC/GL 24-1997): no pork or pig
     products, no blood, no alcohol/intoxicants, no carnivorous animals; meat must be slaughtered the halal way, which
     an ingredient list cannot show.

The app shows the user these short definitions, because a diet means different things to different people.

## Rules per diet

### Vegan
- AVOID: taxonomy `vegan: no` (meat, fish, shellfish, egg, milk + milk products like whey, casein, lactose, butter,
  ghee, paneer, honey, gelatin, E120 carmine, E904 shellac, E901 beeswax, isinglass, lard...).
- CAUTION: taxonomy `vegan: maybe` (E471, E472, natural flavouring, rennet/enzymes, vitamin D3, L-cysteine E920...).

### Vegetarian (no egg)
- AVOID: taxonomy `vegetarian: no` (meat, fish, shellfish, gelatin, animal rennet, E120 carmine, lard, collagen...)
  **plus egg** (egg, egg white, albumen, egg yolk, egg powder, E1105 lysozyme).
- CAUTION: taxonomy `vegetarian: maybe` (cheese/whey because of rennet, E471...). Natural flavouring ignored (override).

### Eggetarian
- Same as vegetarian, but eggs are allowed.

### Jain
- Everything in **vegetarian (no egg)**, plus:
- AVOID: honey; alcohol/wine/beer/rum/spirits; root vegetables and bulbs: onion, garlic, shallot, leek, spring
  onion, chives, potato, sweet potato, yam, carrot, radish, beetroot, turnip, fresh ginger, fresh turmeric, cassava,
  arbi/taro; Indian names: pyaz/pyaaz/kanda, lehsun/lasun, aloo/batata, gajar, mooli, shakarkand, adrak.
- CAUTION (families differ): dried ginger (sonth/saunth, ginger powder), turmeric powder, mushroom, yeast,
  vinegar, fermented foods; onion/garlic *powder* or *flavour* stays AVOID (still onion/garlic).

### Halal
- AVOID: pork, pig, bacon, ham, lard, pork gelatin, pepperoni (usually pork), salami (usually pork), blood,
  alcohol/wine/beer/rum/brandy/liqueur, E120 carmine is NOT here (scholars differ -> CAUTION).
- CAUTION: any meat or poultry (beef, chicken, mutton, lamb, turkey...): "Check for a halal certificate"; gelatin
  (not marked fish/bovine-halal), E471/E472 and other `vegan: maybe` animal-possible additives, E120 carmine, E920
  L-cysteine, rennet/enzymes in cheese, natural flavouring (may use alcohol as carrier), vanilla extract (alcohol),
  shellfish (schools differ).
- Fish is allowed.

## Overrides of the taxonomy (to keep the app useful)

The taxonomy is very careful; following it everywhere would make most products yellow. Counts are from the 48,841
VALIDATION ingredient lists:

| Ingredient | Taxonomy | In lists | Rule here | Why |
|---|---|---|---|---|
| sugar | vegan: maybe (bone char) | 56.3% | **IGNORED** (student, 2026-11-26) | flagging it makes half of all products yellow for vegans; listed under 'cannot check' |
| natural flavouring | vegan/veg: maybe | 25.0% | **CAUTION for vegan and halal only; ignored for vegetarian, eggetarian, Jain** (student, 2026-11-26) | vegan: may be animal-derived; halal: may use alcohol as a carrier |
| E471 / mono- and diglycerides | maybe | 4.2% | CAUTION | genuinely often animal fat |
| cheese, whey | vegetarian: maybe (rennet) | 9.4%, 11.6% | CAUTION for vegetarian/Jain | animal rennet is common in cheese |
| "vegetable" mono- and diglycerides | vegan: maybe | | SAFE | the label says the source |

## What the app CANNOT check (shown to the user)
- Halal/kosher slaughter, cross-contamination in the factory, cooking oil re-use: an ingredient list cannot show them.
- Hidden carriers (e.g. alcohol used to dissolve a flavouring) are usually not written on the label.
- Sugar filtered with bone char (vegan): not checked (it would flag half of all products).
- Natural flavouring for vegetarian/eggetarian/Jain: not checked.
- A **certification logo** (vegan, FSSAI green dot, halal) on the pack is stronger evidence than our check.

## How we will measure it
- Validation split only for tuning. Answer key = Open Food Facts' own `en:vegan` / `en:non-vegan` /
  `en:vegetarian` / `en:non-vegetarian` analysis tags (agreement with OFF, not truth; OFF's vegetarian includes egg,
  so compare it with our **eggetarian**). Jain and halal have no free answer key: an AI-checked sample with written
  reasons, labelled as such.

## Changes (dated; the text above stays as frozen)

- **2026-11-26 (while writing the code, before any measurement):** taxonomy `maybe` is used only where the taxonomy
  marks that exact ingredient (117 vegetarian / 126 vegan names), NOT inherited by children (774 / 895 names).
  Reason: inherited `maybe` made general words like "oil" and every fruit flavouring CAUTION. `no` is still
  inherited. Plain "flavouring" follows the student's natural-flavouring decision (CAUTION for vegan and halal
  only). A plant source named right next to a CAUTION word (e.g. "groundnut protein", "pea protein") counts like
  "vegetable".
- **2026-11-26 (after the first VALIDATION run, `reports/diet_results.md`):** fixes for look-alikes found when
  reading red results on products OFF or the pack calls vegan/vegetarian/halal:
  an animal's milk is not meat ("cow's milk", "goat cheese": vegan still red through milk/cheese);
  "free / not / does not contain / alternative to / vegan" right before or "-free" right after a word cancels it
  ("fat-free milk" still counts); factory sentences ("made in a facility that handles...") are skipped like
  'may contain'; a flavour NAMED after an animal food ("chicken flavour") is CAUTION, not AVOID; mushroom/plant
  names ("oyster mushroom", "turkey tail", "coconut meat") are look-alikes; Jain: tapioca/sabudana moved from AVOID
  to CAUTION (cassava root, families differ).
- **2026-11-27 (student's decisions after the VALIDATION run):** (1) general words the taxonomy marks `maybe`
  (juice, concentrate, fat, protein, coating, sauce, mustard, vitamin A, thiamin mononitrate, purée, jam, filling...;
  full list `GENERIC_MAYBE` in `diets.py`) are IGNORED; words that often hide milk or egg are KEPT (chocolate, pasta,
  noodle, bread, breadcrumbs, dough, crust). Measured on 12,000 validation lists: green vegetarian 41% -> 54%,
  warnings on OFF non-vegan products 99.8% -> 99.7%. (2) Only NATURAL flavouring causes CAUTION (vegan, halal);
  plain "flavour"/"flavouring"/"aroma" is ignored for every diet: halal green 39% -> 52%.
- **2026-11-27 (after the AI-checked Jain/halal sample, `reports/diet_sample_results_before_fixes.md`):** the next
  item counts as a source only if it is nothing but a qualifier ("rennet (microbial)"; before, "whey, corn syrup"
  cleared whey); bare additive numbers ("472e", "INS 471") mean the E-number; vinegar look-alikes only stop the
  alcohol rule (so "red wine vinegar" is CAUTION for halal and Jain); "natural ... flavour" with words between
  counts (vegan, halal); "animal" named -> never plant-made; turkey/chicken/beef bacon, ham, salami, pepperoni are not
  pork (halal CAUTION as meat); "chicken egg" is egg, not meat; lactase is microbial. Known gaps left: "live
  cultures" (fermented) for Jain; a missing comma can hide a natural flavour.
