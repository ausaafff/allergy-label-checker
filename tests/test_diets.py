"""Tests for diets: each rule here comes from reference/DIET_RULEBOOK.md."""
import pytest

from label_checker.diets import DIET_KEYS, build_diet, check_diet


def status(text, diet):
    return check_diet(text, build_diet(diet)).status


@pytest.mark.parametrize("text, diet, expected", [
    # vegan
    ("Ingredients: sugar, cocoa butter, cocoa mass", "vegan", "SAFE"),          # sugar ignored, cocoa butter is not milk
    ("Ingredients: flour, whey powder", "vegan", "AVOID"),
    ("Ingredients: oats, honey", "vegan", "AVOID"),
    ("Ingredients: water, natural flavouring", "vegan", "CAUTION"),           # vegan + halal only
    ("Ingredients: flour, emulsifier (E471)", "vegan", "CAUTION"),
    ("Ingredients: flour, emulsifier (E471 (vegetable))", "vegan", "SAFE"),   # source named
    ("Ingredients: hydrolysed groundnut protein, salt", "vegan", "SAFE"),
    ("Ingredients: coconut milk, rice", "vegan", "SAFE"),
    # vegetarian = Indian meaning (no egg)
    ("Ingredients: flour, egg, sugar", "vegetarian", "AVOID"),
    ("Ingredients: sugar, gelatine, citric acid", "vegetarian", "AVOID"),
    ("Ingredients: yoghurt, colour (carmine)", "vegetarian", "AVOID"),
    ("Ingredients: milk, sugar, honey", "vegetarian", "SAFE"),
    ("Ingredients: water, natural flavouring", "vegetarian", "SAFE"),       # ignored for vegetarian
    ("Ingredients: milk, rennet (microbial)", "vegetarian", "SAFE"),
    ("Ingredients: milk, salt, rennet", "vegetarian", "CAUTION"),
    ("Ingredients: aubergine (eggplant), oil", "vegetarian", "SAFE"),
    ("Ingredients: rice. May contain: egg, fish.", "vegetarian", "SAFE"),   # may-contain = cross-contamination
    # eggetarian
    ("Ingredients: egg, milk, salt", "eggetarian", "SAFE"),
    ("Ingredients: egg, chicken stock", "eggetarian", "AVOID"),
    # Jain
    ("Ingredients: potatoes, sunflower oil, salt", "jain", "AVOID"),
    ("Ingredients: rice, aloo, peas", "jain", "AVOID"),
    ("Ingredients: spices (onion powder, cumin)", "jain", "AVOID"),
    ("Ingredients: rice, turmeric, salt", "jain", "CAUTION"),               # families differ
    ("Ingredients: milk, sugar, cardamom", "jain", "SAFE"),
    ("Ingredients: milk, sugar, honey", "jain", "AVOID"),
    # halal
    ("Ingredients: pork, salt, spices", "halal", "AVOID"),
    ("Ingredients: tomato, red wine, salt", "halal", "AVOID"),
    ("Ingredients: chicken, salt", "halal", "CAUTION"),                     # needs a certificate
    ("Ingredients: sugar, gelatine (halal)", "halal", "SAFE"),
    ("Ingredients: sugar, fish gelatine", "halal", "SAFE"),
    ("Ingredients: salmon, salt", "halal", "SAFE"),                         # fish is halal
    ("Ingredients: sorbitol (sugar alcohol), mint", "halal", "SAFE"),
    ("Ingredients: water, apple cider vinegar", "halal", "SAFE"),
    # fixes after measuring on validation (rulebook Changes 2026-11-26)
    ("Ingredients: pasteurised cow's milk, salt", "eggetarian", "SAFE"),     # the animal's milk is not meat
    ("Ingredients: goat cheese, salt", "vegetarian", "CAUTION"),             # cheese -> rennet caution only
    ("Ingredients: cow's milk, sugar", "vegan", "AVOID"),
    ("Ingredients: fat-free milk, sugar", "vegan", "AVOID"),                 # 'fat-free' does not cancel milk
    ("Ingredients: rice, salt. Our products do not contain pork.", "halal", "SAFE"),
    ("Ingredients: oats, dairy-free milk (oat)", "vegan", "SAFE"),
    ("Ingredients: corn, salt. Made in a facility that also handles milk and egg.", "vegan", "SAFE"),
    ("Ingredients: potato, chicken flavour, salt", "vegetarian", "CAUTION"),
    ("Ingredients: potato, chicken fat, salt", "vegetarian", "AVOID"),
    ("Ingredients: king oyster mushrooms, soy sauce", "vegetarian", "SAFE"),
    ("Ingredients: tapioca starch, sugar", "jain", "CAUTION"),
    # student's decisions after measuring (2026-11-27)
    ("Ingredients: orange juice, water, vitamin A", "vegetarian", "SAFE"),   # general 'maybe' words ignored
    ("Ingredients: water, sugar, flavouring", "vegan", "SAFE"),              # only NATURAL flavouring counts
    ("Ingredients: water, sugar, flavouring", "halal", "SAFE"),
    ("Ingredients: water, sugar, natural flavouring", "halal", "CAUTION"),
    ("Ingredients: rice, chocolate", "vegan", "CAUTION"),                    # chocolate may hide milk: kept
    # fixes after the AI-checked Jain/halal sample (2026-11-27)
    ("Ingredients: water, whey, high fructose corn syrup", "jain", "CAUTION"),   # 'corn' in NEXT item is no source
    ("Ingredients: flour, emulsifiers (481 (i), 472e)", "jain", "CAUTION"),     # bare INS number
    ("Ingredients: red wine vinegar, water", "halal", "CAUTION"),
    ("Ingredients: red wine vinegar, water", "jain", "CAUTION"),
    ("Ingredients: sugar, natural vanilla flavour", "halal", "CAUTION"),
    ("Ingredients: sugar, natural and artificial flavor", "halal", "CAUTION"),
    ("Ingredients: milk, salt, microbial and animal enzymes", "halal", "CAUTION"),
    ("Ingredients: eggs, turkey bacon (turkey)", "halal", "CAUTION"),           # not pork, but meat
    ("Ingredients: eggs, turkey bacon (turkey)", "vegetarian", "AVOID"),
    ("Ingredients: cream (milk), lactase enzyme", "halal", "SAFE"),
    ("Ingredients: water, free-range chicken egg, oil", "halal", "SAFE"),
    ("Ingredients: water, free-range chicken egg, oil", "vegetarian", "AVOID"),
])
def test_rulebook(text, diet, expected):
    assert status(text, diet) == expected


def test_reason_names_the_word():
    r = check_diet("Ingredients: sugar, gelatine, water", build_diet("vegetarian"))
    assert "gelatine" in r.reason and r.evidence == "gelatine"


def test_safe_says_what_is_not_checked():
    assert "sugar" in check_diet("Ingredients: rice", build_diet("vegan")).reason


def test_misspelled_avoid_word_is_caution():
    assert status("Ingredients: sugar, gelatnie, water", "vegetarian") in ("CAUTION", "AVOID")


def test_empty_text_is_not_safe():
    assert all(status("", d) == "CAUTION" for d in DIET_KEYS)
