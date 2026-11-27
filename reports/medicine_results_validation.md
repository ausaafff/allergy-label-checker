# Medicine reader on real US labels (VALIDATION)

openFDA labels, cached in `data/raw/openfda/` (Rx leaflet descriptions + OTC Drug Facts, oral). 882 labels in this half (506 Rx, 376 OTC; 106 homeopathic labels excluded). Answer key: `openfda.substance_name` (FDA product file).
Script: `scripts/7_features/evaluate_medicines.py`.

| Measure | Result |
|---|---|
| Official active substances found | 946/1,065 (88.8%) |
| Labels with ALL actives found | 768/882 (87.1%) |
| Labels with NO active recognised (-> yellow 'medicine not recognised') | 68/882 (7.7%) |
| Fillers list found (labels that have one) | 823/882 (93.3%) |

## Drug-family allergy check (end to end)

| Allergy | Labels with a family member | Warned | Labels without | False RED |
|---|---|---|---|---|
| penicillin | 9 | 9/9 (100.0%) | 873 | 0/873 (0.0%) |
| cephalosporin | 5 | 5/5 (100.0%) | 877 | 0/877 (0.0%) |
| sulfa | 3 | 3/3 (100.0%) | 879 | 0/879 (0.0%) |
| nsaid | 67 | 67/67 (100.0%) | 815 | 0/815 (0.0%) |
| quinolone | 1 | 1/1 (100.0%) | 881 | 0/881 (0.0%) |
| macrolide | 1 | 1/1 (100.0%) | 881 | 0/881 (0.0%) |
| tetracycline | 9 | 9/9 (100.0%) | 873 | 0/873 (0.0%) |

## Most-missed official substances (top 25)

- dimethicone: 8
- rizatriptan benzoate: 5
- sennosides: 5
- polyethylene glycol 3350: 4
- amino acids: 4
- barley malt: 4
- divalproex sodium: 3
- sunitinib malate: 3
- dimethicone unspecified: 3
- clopidogrel bisulfate: 2
- eltrombopag olamine: 2
- isosorbide mononitrate: 2
- aluminum: 2
- citric acid: 2
- psyllium husk: 2
- ursodiol: 1
- omega-3-acid ethyl esters: 1
- cholestyramine: 1
- clindamycin palmitate hydrochloride: 1
- adefovir dipivoxil: 1
- benzoic acid: 1
- glycopyrrolate: 1
- atorvastatin calcium propylene glycol solvate: 1
- aluminum fluoride: 1
- ammonium carbonate: 1
