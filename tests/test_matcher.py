"""Tests for the matcher and SAFE / CAUTION / AVOID logic (hand-made examples)."""
from label_checker.allergens import build_allergen, core_allergens
from label_checker.matcher import AVOID, CAUTION, SAFE, check

CORE = core_allergens()
ALL9 = list(CORE.values())


def status(text, key):
    return check(text, [CORE[key]]).per_allergen[key].status


def test_hidden_name_is_avoid():
    assert status("Sugar, whey powder, salt", "milk") == AVOID
    assert status("Chickpeas, tahini, lemon", "sesame") == AVOID
    assert status("Maida, sugar, salt", "wheat_gluten") == AVOID


def test_plural_is_found():
    assert status("Roasted almonds, salt", "tree_nuts") == AVOID


def test_look_alikes_are_not_flagged():
    assert status("Sugar, cocoa butter, cocoa mass", "milk") == SAFE
    assert status("Coconut, sugar", "tree_nuts") == SAFE
    assert status("Rice flour, buckwheat, salt", "wheat_gluten") == SAFE
    assert status("Gluten-free oats, honey", "wheat_gluten") == SAFE
    assert status("Peanut butter, salt", "milk") == SAFE
    assert status("Nutmeg, cinnamon", "tree_nuts") == SAFE


def test_peanut_butter_is_still_peanut():
    assert status("Peanut butter, salt", "peanut") == AVOID


def test_may_contain_is_caution():
    assert status("Oats, sugar. May contain traces of peanuts.", "peanut") == CAUTION


def test_contains_beats_may_contain():
    assert status("Milk chocolate (milk powder). May contain milk.", "milk") == AVOID


def test_contains_statement_is_avoid():
    assert status("Natural flavour. Contains: soy.", "soy") == AVOID


def test_lecithin_without_source_is_caution_but_with_source_is_not():
    assert status("Sugar, emulsifier (lecithin)", "soy") == CAUTION
    assert status("Sugar, sunflower lecithin", "soy") == SAFE
    assert status("Sugar, soy lecithin", "soy") == AVOID


def test_misspelling_is_caution_not_avoid():
    r = check("Sugar, wehy powder, salt", [CORE["milk"]]).per_allergen["milk"]
    assert r.status == CAUTION and r.findings[0].kind == "fuzzy"


def test_common_words_are_not_treated_as_misspellings():
    assert status("Sea salt, mild spices", "wheat_gluten") == SAFE      # salt is not malt
    assert status("Mild salsa, tomato", "milk") == SAFE                 # mild is not milk


def test_basic_check_allergy_not_found_is_safe_but_marked():
    # Changed by the student's decision (2026-11-25): basic-check allergies may be green, clearly marked.
    kiwi = build_allergen("kiwi", extra_names=["chinese gooseberry"])
    r = check("Apple, banana, sugar", [kiwi])
    assert r.overall == SAFE and "basic check" in r.per_allergen["kiwi"].reason.lower()


def test_not_core_allergy_found_is_avoid():
    kiwi = build_allergen("kiwi")
    assert check("Kiwi, sugar", [kiwi]).overall == AVOID


def test_overall_is_the_worst():
    r = check("Wheat flour, sugar. May contain sesame.", [CORE["wheat_gluten"], CORE["sesame"], CORE["fish"]])
    assert r.per_allergen["wheat_gluten"].status == AVOID
    assert r.per_allergen["sesame"].status == CAUTION
    assert r.per_allergen["fish"].status == SAFE
    assert r.overall == AVOID


def test_empty_label_is_caution_not_safe():
    assert check("", ALL9).overall == CAUTION


def test_every_finding_has_a_reason():
    r = check("Wheat flour, whey", ALL9)
    assert "whey" in r.per_allergen["milk"].reason


def test_non_wheat_flours_are_not_gluten():
    # Bugs found on validation labels: "flour" fired on these.
    for text in ["Buckwheat flour, water", "Mustard flour, vinegar", "Partially defatted peanut flour",
                 "Corn masa flour, lime", "Gluten-free flour blend (rice, tapioca)", "Glutinous rice flour, sugar"]:
        assert status(text, "wheat_gluten") == "SAFE", text


def test_plain_and_rye_flour_are_still_gluten():
    assert status("Flour, water, salt", "wheat_gluten") == "AVOID"
    assert status("Fine rye flour, water", "wheat_gluten") == "AVOID"


def test_fish_species_names_are_fish():
    # Gap found on validation labels.
    for text in ["Whiting, sodium tripolyphosphate", "Fresh eggs, pike 13%, salt", "Pollack extract, sugar",
                 "codfish powder", "Hilsa, salt", "Pomfret, spices"]:
        assert status(text, "fish") == "AVOID", text


def test_words_containing_fish_names_are_not_fish():
    assert status("Pineapple, sugar", "fish") == "SAFE"      # 'pine' / 'apple' are not fish
    assert status("Sole proprietor: ACME Ltd. Sugar", "fish") == "SAFE"


def test_user_added_e_number_is_found():
    sulphites = build_allergen("sulphites", extra_names=["e223", "sodium metabisulphite"])
    assert check("Dried apricots, preservative (E223)", [sulphites]).overall == AVOID


def test_e_number_does_not_change_lecithin_rule():
    assert status("Sugar, emulsifier (e322)", "soy") == SAFE          # unchanged behaviour for the core 9


def test_treenuts_written_as_one_word():
    assert status("Sugar. May contain traces of Soy&TreeNuts.", "tree_nuts") == CAUTION


def test_eu_gluten_wording():
    assert status("Rice. May contain cereals containing gluten.", "wheat_gluten") == CAUTION


# --- single foods inside a tested group (student's phone test: "cashew" gave CAUTION) ---

def test_cashew_member_found_is_avoid():
    cashew = build_allergen("cashew")
    assert cashew.level == "member" and cashew.group == "tree_nuts"
    assert check("Roasted Cashews (85%), salt", [cashew]).overall == AVOID
    assert check("Kaju katli: kaju, sugar, ghee", [build_allergen("kaju")]).overall == AVOID


def test_cashew_general_nut_words_are_caution():
    cashew = build_allergen("cashew")
    r = check("Oats, sugar. May contain nuts.", [cashew]).per_allergen["cashew"]
    assert r.status == CAUTION and "may include cashew" in r.reason


def test_cashew_other_nut_is_not_a_cashew_warning():
    assert check("Almonds, salt", [build_allergen("cashew")]).overall == SAFE


def test_cashew_no_nuts_at_all_is_safe():
    assert check("Rice, water, salt", [build_allergen("cashew")]).overall == SAFE


def test_prawn_member_and_coconut_not_a_nut():
    assert check("Jhinga masala: prawns, onion", [build_allergen("prawn")]).overall == AVOID
    assert check("Coconut, sugar", [build_allergen("cashew")]).overall == SAFE


def test_cashew_caution_when_ocr_glues_tree_nuts():
    # Phone OCR read "Soy & Tree Nuts" as "Soy&TreeNuts" on the student's protein-bar photo.
    r = check("Peanut protein. May contain traces of Soy&TreeNuts.", [build_allergen("cashew")]).per_allergen["cashew"]
    assert r.status == CAUTION
