# Medicine rulebook (Phase 7, Part 4)

Status: FROZEN 2026-11-27 (student's decisions included), written BEFORE any medicine code. Later changes go in a
dated "Changes" section at the end (same rule as `RULEBOOK.md` and `DIET_RULEBOOK.md`).

**Main source** (read in full text, official AAAAI PDF):
Khan DA, Banerji A, Blumenthal KG, et al. *Drug allergy: A 2022 practice parameter update.*
J Allergy Clin Immunol 2022;150(6):1333-93. doi:10.1016/j.jaci.2022.08.028. Below: "CBS n" = its numbered
consensus-based statement, "Table n" = its table. **A cross-reaction rule without a source is not used.**

**Drug names and families:** U.S. National Library of Medicine RxNorm / RxClass (RxNav API, free), using the FDA
"Established Pharmacologic Class" (EPC; U.S. government data) such as *Penicillin-class Antibacterial*.
Credit shown in the app: "This product uses publicly available data from the U.S. National Library of Medicine
(NLM), National Institutes of Health; NLM is not responsible for the product and does not endorse it."
Indian brand-name lists are NOT used (unclear origin/licence; student decision 2026-11-27): the app reads the
active-ingredient line printed on the strip ("Each tablet contains: Paracetamol IP 650 mg").

## What the scan reads
1. **Active ingredients:** any known drug name in the text (RxNorm ingredient names + Indian/British spellings,
   e.g. paracetamol = acetaminophen, amoxycillin = amoxicillin, cephalexin = cefalexin, salbutamol = albuterol,
   frusemide = furosemide, glibenclamide = glyburide, lignocaine = lidocaine, adrenaline = epinephrine,
   co-trimoxazole = sulfamethoxazole + trimethoprim). Small OCR misspellings allowed (like the food matcher).
2. **Fillers (excipients):** the text after "Excipients", "Inactive ingredients", "Other ingredients",
   "Also contains" or "Contains ... as excipient(s)".

## Profile
The user can add **drug allergies** (a drug, e.g. "amoxicillin", or a family, e.g. "penicillin", "cephalosporin",
"sulfa", "NSAID / aspirin"). Their food allergies and diets are also checked in the fillers.

## Rules

Wording for medicines: red = **"Don't take this without asking your doctor"**; yellow = **"Ask your doctor or
pharmacist first"**; green = **"None of your allergies found"** (never "safe to take").

| # | Situation | Result | Source |
|---|---|---|---|
| M1 | The drug you are allergic to is in the medicine | RED | (direct match) |
| M2 | A drug of the **same family** (same FDA EPC class, e.g. Penicillin-class Antibacterial) | RED | family = same class |
| M3 | **Penicillin** allergy -> a cephalosporin with an R1 side chain **identical to amoxicillin/ampicillin**: cefadroxil, cefaclor, cephalexin, cefprozil, cephradine, cefatrizine, cephaloglycin | YELLOW ("shares a side chain; about 16% cross-reacted on skin tests") | Table XII; meta-analysis in text: 16.45% aminocephalosporins vs 2.11% low-similarity |
| M4 | **Penicillin** allergy -> other cephalosporins (dissimilar side chain, e.g. cefazolin, ceftriaxone, cefuroxime) | not flagged (info line: "usually fine; your doctor decides") | CBS 12, CBS 13 |
| M5 | **Cephalosporin** allergy (named drug X) -> drugs with an R1 side chain identical to X (incl. amoxicillin/ampicillin for group 1) | YELLOW | Table XII; CBS 10, 11 |
| M6 | **Cephalosporin** allergy -> penicillins (not identical side chain) | YELLOW ("if your reaction was severe, a test is advised first") | CBS 15 (anaphylaxis: test first); CBS 14 (non-severe: can be given). The app cannot know severity -> yellow |
| M7 | Penicillin or cephalosporin allergy -> **carbapenems** (meropenem, imipenem, ertapenem) | not flagged (info line) | CBS 17 |
| M8 | Penicillin or cephalosporin allergy -> **aztreonam** | not flagged, EXCEPT **ceftazidime** allergy -> YELLOW | CBS 18; Table XII (ceftazidime/aztreonam identical R1) |
| M9 | **Sulfa (sulfonamide antibiotic)** allergy -> sulfonamide antibiotics (sulfamethoxazole, co-trimoxazole, sulfadiazine...) | RED | same family (M2) |
| M10 | Sulfa allergy -> **non-antibiotic sulfonamides** (furosemide, hydrochlorothiazide, celecoxib, glimepiride, topiramate, sumatriptan, tamsulosin, acetazolamide...); sulfites, sulfates, sulfur | not flagged (info line: "cross-reaction unlikely") | Table XIV ("Cross-reactivity is unlikely..."; sulfites/sulfates "no cross-reactivity") |
| M11 | **Aspirin / NSAID** allergy -> other NSAIDs that inhibit COX-1 (ibuprofen, diclofenac, naproxen, aceclofenac, mefenamic acid, ketorolac, piroxicam, nimesulide...) | RED | text: "All drugs that inhibit COX-1 cross-react" (cross-reactive types); app cannot know the type |
| M12 | Aspirin/NSAID allergy -> **selective COX-2** inhibitors (celecoxib, etoricoxib) | YELLOW ("usually tolerated") | CBS 22 |
| M13 | Aspirin/NSAID allergy -> **paracetamol/acetaminophen** | **YELLOW** ("usually tolerated; some very sensitive people react at 650-1000 mg") (student, 2026-11-27) | text: weak COX-1 inhibitors "may cause reactions in highly sensitive individuals ... at higher doses (650-1000 mg) but are typically mild" |
| M14 | **Food allergen in the fillers** (lactose -> milk, arachis oil -> peanut, soya oil/lecithin -> soy, wheat starch -> wheat, egg lecithin -> egg, fish oil, sesame oil) | same food checker as labels (RED/YELLOW), EXCEPT **lactose -> YELLOW** in medicines ("milk sugar, may have traces of milk protein; reactions are very rare; ask your pharmacist") (student, 2026-11-27) | food `RULEBOOK.md`; CBS 34: excipient reactions are "very rare" |
| M15 | **Diet in the fillers** (gelatin capsule, carmine, shellac, beeswax, alcohol...) | same diet checker | `DIET_RULEBOOK.md` |
| M16 | Nothing found **and the fillers are listed** and at least one active ingredient was recognised | GREEN | student decision 2026-11-26 |
| M17 | Nothing found but **no fillers list**, or **no active ingredient recognised** | YELLOW "Fillers not listed / medicine not recognised: ask your pharmacist" | student decision 2026-11-26 |
| M18 | Photo could not be read | "Couldn't read the label" + Retake | same as food |

## What the app CANNOT check (shown to the user)
- The **type and severity** of the user's past reaction (the guideline's advice depends on it: CBS 10-18).
- Severe delayed reactions (SJS/TEN, DRESS, organ reactions): the guideline's beta-lactam advice does not apply
  to them; anyone with such a history must ask their doctor for EVERY related drug.
- Brand names without an ingredient line; combination products whose ingredient line was not read.
- Whether a drug allergy is real: the guideline recommends allergy testing/"delabelling" (CBS 4); the app tells
  users that an allergist can test.

## How we will measure it
- Drug-name recognition: openFDA drug labels (free), split into validation/test by label id; answer key = the
  label's structured `openfda.generic_name` / `substance_name` fields (independent of our reader).
- Filler finding: openFDA labels' `inactive_ingredient` section (we hide the heading and check we find the list).
- Cross-reaction logic: tests written straight from Table XII, Table XIV, CBS 12-18 and 22.
- Indian strips: a small set of typed examples written from the printed-label format; no measured Indian accuracy
  (no free, licensed answer key).

## Changes (dated; the text above stays as frozen)

- **2026-11-27 (while building the drug data, before any measurement):** "same family" (M2) means one of the
  CHEMICAL allergy families only (penicillins, cephalosporins, carbapenems, monobactams, sulfonamide antibiotics,
  quinolones, macrolides, tetracyclines, aminoglycosides, lincosamides, NSAIDs), not ANY FDA class: aspirin is also a
  "Platelet Aggregation Inhibitor", which would wrongly have made clopidogrel red. Drugs outside these families get
  only M1 (exact drug). Family membership also uses the official WHO INN name stems (-cillin, cef-, -penem,
  -floxacin; WHO "The use of stems in the selection of INN") because the FDA list lacks older/non-US drugs
  (cephradine, cefatrizine, flucloxacillin), and a WHO ATC code for India-only NSAIDs (nimesulide M01AX17,
  aceclofenac M01AB16, etoricoxib M01AH05, lornoxicam M01AC05).
- **2026-11-27:** M3 applies to an allergy to penicillins in general or to amoxicillin/ampicillin; for another named
  penicillin (e.g. penicillin V) the group-1 cephalosporins do not share its R1 side chain (Table XII), so they are
  not flagged (CBS 12, 13).
- **2026-11-27:** "Excipients q.s." (quantity sufficient, common on Indian strips) counts as fillers NOT listed (M17).
- **2026-11-27 (after the openFDA VALIDATION run):** words that are never "the medicine" are a fixed list
  (`NOT_ACTIVE`: water, sugar, lactose, starch...) instead of "any common food word", which had hidden real actives
  (caffeine, menthol, zinc). Only the active part of the label (outside the fillers section) is searched for drugs.
