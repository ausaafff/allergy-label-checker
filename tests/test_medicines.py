"""Tests for medicine labels: each case comes from reference/MEDICINE_RULEBOOK.md (2022 drug allergy guideline)."""
import pytest

from label_checker.allergens import build_profile_allergen
from label_checker.medicines import analyse_medicine, build_drug_allergy, family_of, read_label

FULL = "Excipients: microcrystalline cellulose, magnesium stearate, talc."   # fillers listed -> green possible


def drug_status(text, allergy):
    a, _ = analyse_medicine(text, drug_allergies=[allergy])
    return next(iter(a.verdicts.values())).status


@pytest.mark.parametrize("text, allergy, expected", [
    # M1 own drug, M2 same family (incl. Indian spellings and WHO name stems)
    (f"Each capsule contains: Amoxycillin IP 500 mg. {FULL}", "amoxicillin", "AVOID"),
    (f"Each capsule contains: Amoxycillin IP 500 mg. {FULL}", "penicillin", "AVOID"),
    (f"Each capsule contains: Flucloxacillin 250 mg. {FULL}", "penicillin", "AVOID"),      # stem -cillin
    (f"Each tablet contains: Ibuprofen 400 mg. {FULL}", "aspirin", "AVOID"),               # M11 COX-1 NSAID
    (f"Each tablet contains: Nimesulide 100 mg. {FULL}", "ibuprofen", "AVOID"),            # India, ATC M01AX17
    (f"Each tablet contains: Sulphamethoxazole 400 mg, Trimethoprim 80 mg. {FULL}", "sulfa", "AVOID"),   # M9
    # M3 / M4: penicillin -> cephalosporins by R1 side chain (Table XII; CBS 12, 13)
    (f"Each capsule contains: Cefalexin 500 mg. {FULL}", "penicillin", "CAUTION"),
    (f"Each capsule contains: Cefadroxil 500 mg. {FULL}", "amoxicillin", "CAUTION"),
    (f"Each tablet contains: Cefuroxime axetil 500 mg. {FULL}", "penicillin", "SAFE"),
    (f"Each capsule contains: Cefalexin 500 mg. {FULL}", "penicillin v", "SAFE"),       # not an aminopenicillin
    # M5 / M6: cephalosporin allergy -> penicillins
    (f"Each capsule contains: Amoxicillin 500 mg. {FULL}", "cephalexin", "CAUTION"),
    (f"Each tablet contains: Cefixime 200 mg. {FULL}", "cephalexin", "AVOID"),               # same family
    # M7 carbapenems, M8 aztreonam (CBS 17, 18)
    (f"Each vial contains: Meropenem 1 g. {FULL}", "penicillin", "SAFE"),
    (f"Each vial contains: Aztreonam 1 g. {FULL}", "penicillin", "SAFE"),
    (f"Each vial contains: Aztreonam 1 g. {FULL}", "ceftazidime", "CAUTION"),
    # M10: sulfa allergy and NON-antibiotic sulfonamides / sulfites (Table XIV)
    (f"Each tablet contains: Furosemide 40 mg. {FULL}", "sulfa", "SAFE"),
    (f"Each tablet contains: Ferrous sulfate 200 mg. {FULL}", "sulfa", "SAFE"),
    # M12 / M13: NSAID allergy -> COX-2 inhibitors and paracetamol
    (f"Each tablet contains: Etoricoxib 90 mg. {FULL}", "nsaid", "CAUTION"),
    (f"Each tablet contains: Celecoxib 200 mg. {FULL}", "aspirin", "CAUTION"),
    (f"Each tablet contains: Paracetamol IP 650 mg. {FULL}", "aspirin", "CAUTION"),
    # an aspirin allergy is NOT about clopidogrel (rulebook Changes: chemical families only)
    (f"Each tablet contains: Clopidogrel 75 mg. {FULL}", "aspirin", "SAFE"),
    # M16 / M17 green rule
    ("Each tablet contains: Paracetamol IP 650 mg. Excipients q.s.", "penicillin", "CAUTION"),   # fillers not listed
    (f"Each tablet contains: Paracetamol IP 650 mg. {FULL}", "penicillin", "SAFE"),
    (f"Some text without any medicine name. {FULL}", "penicillin", "CAUTION"),                  # not recognised
])
def test_rulebook(text, allergy, expected):
    assert drug_status(text, allergy) == expected


def test_reasons_cite_the_guideline():
    a, _ = analyse_medicine(f"Each capsule contains: Cefalexin 500 mg. {FULL}", drug_allergies=["penicillin"])
    assert "Table XII" in next(iter(a.verdicts.values())).reasons[0]


def test_lactose_is_caution_for_milk_in_medicines():                       # M14 (student's decision)
    a, _ = analyse_medicine("Each tablet contains: Ibuprofen 200 mg. Inactive ingredients: lactose monohydrate, "
                            "povidone.", food=[build_profile_allergen("milk", [])])
    assert a.verdicts["milk"].status == "CAUTION" and "lactose" in a.verdicts["milk"].reasons[0].lower()


def test_food_allergen_in_fillers_is_red():
    a, _ = analyse_medicine("Each capsule contains: Vitamin D3 1000 IU. Excipients: arachis oil, gelatin.",
                            food=[build_profile_allergen("peanut", [])])
    assert a.verdicts["peanut"].status == "AVOID"


def test_diet_in_fillers():                                                 # M15
    a, _ = analyse_medicine("Each capsule contains: Omeprazole 20 mg. Excipients: gelatin, sucrose.",
                            diets=["vegetarian"])
    assert a.overall == "AVOID"


def test_unreadable_photo_never_green():
    a, _ = analyse_medicine("x", drug_allergies=["penicillin"], from_photo=True)
    assert a.overall == "CAUTION"


def test_families_and_spellings():
    assert family_of("cephradine") == "cephalosporin" and family_of("meropenem") == "carbapenem"
    assert family_of("aspirin") == "nsaid" and family_of("clopidogrel") is None
    assert build_drug_allergy("Paracetamol").drugs == frozenset({"acetaminophen"})
    assert read_label("Excipients q.s.").fillers is None


def test_typed_name_not_in_drug_list_is_searched_as_typed():
    # audit finding: a brand name typed as an allergy was never looked for (Augmentin label came out green)
    t = ("Augmentin 625 Duo. Each tablet contains: Amoxycillin IP 500 mg, Clavulanic acid 125 mg. "
         "Excipients: microcrystalline cellulose, magnesium stearate.")
    assert drug_status(t, "Augmentin") == "AVOID"
