"""Cases from the 2026-11-27 full-code review: each one used to come out green (or lose text)."""
import pytest

from label_checker.allergens import build_profile_allergen
from label_checker.diets import build_diet, check_diet
from label_checker.matcher import check
from label_checker.medicines import analyse_medicine
from label_checker.pipeline import analyse_text

CO_AMOXICLAV = ("Each film coated tablet contains: Amoxycillin Trihydrate IP eq. to Amoxycillin 500 mg, Potassium "
                "Clavulanate IP eq. to Clavulanic acid 125 mg. Excipients: microcrystalline cellulose, magnesium stearate")
MISREAD = ("Each tablet contains: Amoxycilin trihydrate IP 500 mg, Potassium clavulanate 125 mg. "
           "Excipients: magnesium stearate, colloidal silica.")


@pytest.mark.parametrize("allergy, text", [
    ("Augmentin", CO_AMOXICLAV),          # brand allergy, generic box: we can't know -> never green
    ("penicillin", MISREAD),              # family allergy + one misread member
    ("beta-lactam", MISREAD),
])
def test_medicine_never_green(allergy, text):
    assert analyse_medicine(text, [allergy])[0].overall == "CAUTION"


def test_known_drug_not_on_label_still_green():
    assert analyse_medicine(CO_AMOXICLAV, ["ibuprofen"])[0].overall == "SAFE"


def test_factory_phrase_keeps_middle_words():
    r = check("Made in a factory in Kerala from mustard seeds, celery and milk powder which also uses "
              "traditional methods", [build_profile_allergen("mustard", []), build_profile_allergen("celery", [])])
    assert {v.status for v in r.per_allergen.values()} == {"CAUTION"}


def test_may_contain_ends_at_ingredients_heading():
    r = check("May contain traces of nuts Ingredients: wheat flour, milk, peanuts", [build_profile_allergen("peanut", [])])
    assert r.overall == "AVOID"


@pytest.mark.parametrize("text", [".", "12345", "ingredients:"])
def test_basic_check_not_green_on_empty_text(text):
    assert check(text, [build_profile_allergen("mustard", [])]).overall == "CAUTION"


@pytest.mark.parametrize("text, diet, expected", [
    ("non-gmo chicken, rice, salt", "vegetarian", "AVOID"),
    ("organic non-gmo whole milk powder, sugar", "vegan", "AVOID"),
    ("no added hormones beef", "vegetarian", "AVOID"),
    ("no pork, rice", "halal", "SAFE"),
    ("corn fed chicken, salt", "halal", "CAUTION"),
    ("beef with vegetables, salt", "halal", "CAUTION"),
    ("chicken (halal), salt", "halal", "SAFE"),
    ("chicken processed in thailand, rice", "vegetarian", "CAUTION"),
    ("chicken processed in thailand, rice", "halal", "CAUTION"),
])
def test_diet_review_cases(text, diet, expected):
    assert check_diet(text, build_diet(diet)).status == expected


def test_diet_checks_whole_text_too():
    a = analyse_text("INGREDIENTS: Sugar, wheat flour\nPreparation of fruit: strawberry, gelatine (pork)\n"
                     "Nutrition per 100g", [build_profile_allergen("milk", [])], diets=["vegetarian"], use_ml=False)
    assert a.verdicts["diet_vegetarian"].status == "CAUTION"


def test_nutella_is_hazelnut_and_milk():
    r = check("Wafer, Nutella, salt", [build_profile_allergen(n, []) for n in ("tree nuts", "hazelnut", "milk")])
    assert {v.status for v in r.per_allergen.values()} == {"AVOID"}


def test_chemical_name_found_inside_longer_words():
    from label_checker.allergens import build_profile_allergen as b
    text = "Each tablet contains Cetirizine 10 mg. Excipients: lactose, methylparaben, propylparaben"
    assert analyse_medicine(text, [], food=[b("paraben", [])])[0].overall == "AVOID"
    assert analyse_medicine(text, [], food=[b("nickel", [])])[0].overall == "CAUTION"   # not found -> yellow
    assert analyse_medicine(text, [], food=[b("lupin", [])])[0].overall == "SAFE"       # ready-made list: basic check
