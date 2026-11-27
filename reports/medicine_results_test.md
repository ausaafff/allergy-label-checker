# Medicine reader on real US labels (TEST)

openFDA labels, cached in `data/raw/openfda/` (Rx leaflet descriptions + OTC Drug Facts, oral). 897 labels in this half (479 Rx, 418 OTC; 115 homeopathic labels excluded). Answer key: `openfda.substance_name` (FDA product file).
Script: `scripts/7_features/evaluate_medicines.py`.

| Measure | Result |
|---|---|
| Official active substances found | 999/1,135 (88.0%) |
| Labels with ALL actives found | 789/897 (88.0%) |
| Labels with NO active recognised (-> yellow 'medicine not recognised') | 46/897 (5.1%) |
| Fillers list found (labels that have one) | 851/897 (94.9%) |

## Drug-family allergy check (end to end)

| Allergy | Labels with a family member | Warned | Labels without | False RED |
|---|---|---|---|---|
| penicillin | 10 | 10/10 (100.0%) | 887 | 0/887 (0.0%) |
| cephalosporin | 4 | 4/4 (100.0%) | 893 | 0/893 (0.0%) |
| sulfa | 2 | 2/2 (100.0%) | 895 | 0/895 (0.0%) |
| nsaid | 84 | 83/84 (98.8%) | 813 | 0/813 (0.0%) |
| quinolone | 6 | 6/6 (100.0%) | 891 | 0/891 (0.0%) |
| macrolide | 3 | 3/3 (100.0%) | 894 | 0/894 (0.0%) |
| tetracycline | 3 | 3/3 (100.0%) | 894 | 0/894 (0.0%) |

## Most-missed official substances (top 25)

- dimethicone: 16
- polyethylene glycol 3350: 7
- dimethicone unspecified: 6
- divalproex sodium: 4
- zinc: 4
- nickel: 4
- citric acid: 3
- amino acids: 3
- barley malt: 3
- rizatriptan benzoate: 2
- cholestyramine: 2
- clopidogrel bisulfate: 2
- sevelamer carbonate: 2
- amphetamine aspartate monohydrate: 2
- dextroamphetamine saccharate: 2
- calcium fluoride: 2
- ferrosoferric phosphate: 2
- magnesium chloride: 2
- magnesium sulfate heptahydrate: 2
- silicon dioxide: 2
- sodium nitrate: 2
- sulfur: 2
- menthol unspecified form: 2
- rubidium: 2
- sennosides: 2

## The one family "miss" (read by hand, not fixed: test data)
An OTC powder with aspirin + caffeine: the openFDA text of its label is just "Active ingredients (in each powder)"
followed by the inactive ingredients: the drug names are missing from the label text itself. The app found no
active ingredient and answered YELLOW "medicine not recognised: ask your pharmacist" (rule M17), not green.

## Limits
- US labels (English, typed text, no OCR); Indian strips: no free licensed answer key, so no measured number.
- Few antibiotic labels (penicillin 10, cephalosporin 4, sulfa 2, quinolone 6, macrolide 3): the 100% there is
  based on small numbers; the cross-reaction rules themselves are covered by tests from the guideline tables.
- Remaining "missed substances" are partly answer-key salt names (benzoate, malate, bisulfate) not stripped.
