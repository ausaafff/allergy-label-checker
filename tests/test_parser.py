"""Tests for the ingredient parser (hand-made examples, not taken from the test split)."""
from label_checker.parser import normalise, parse, split_items


def test_normalise_removes_bold_markers_and_case():
    assert normalise("Sugar, _WHEAT_ Flour, *Milk*") == "sugar, wheat flour, milk"


def test_brackets_become_separate_items():
    assert split_items("flour (wheat flour, malted barley), salt") == ["flour", "wheat flour", "malted barley", "salt"]


def test_percentages_are_removed():
    assert split_items("sugar 45%, milk 12.5%") == ["sugar", "milk"]


def test_e_numbers_are_kept_in_one_standard_form():
    # Needed for allergies like sulphites, whose hidden names are E220-E228.
    assert split_items(normalise("preservative (E 223), colour (INS 150d), sugar")) == ["preservative", "e223", "colour", "e150d", "sugar"]


def test_contains_less_than_is_not_an_allergen_statement():
    p = parse("Water, sugar, contains 2% or less of: salt, soy lecithin.")
    assert "soy lecithin" in p.ingredients and p.contains_statement == []


def test_may_contain_sentence_is_separated():
    p = parse("Oats, sugar. May contain traces of peanuts and nuts. Store in a cool place.")
    assert any("peanut" in x for x in p.may_contain)
    assert not any("peanut" in x for x in p.ingredients)
    assert "oats" in p.ingredients


def test_factory_warning_counts_as_may_contain():
    p = parse("Cocoa, sugar. Made in a factory that also handles milk and sesame.")
    assert any("milk" in x for x in p.may_contain) and not any("milk" in x for x in p.ingredients)


def test_contains_statement_is_found():
    p = parse("Wheat flour, butter, eggs. Contains: wheat, milk, egg.")
    assert "milk" in " ".join(p.contains_statement)


def test_decimal_point_does_not_end_the_warning():
    p = parse("Rice. May contain 0.5% sesame and soy.")
    assert any("soy" in x for x in p.may_contain)


def test_recipe_variation_is_not_a_warning():
    p = parse("May contain one or more of the following: watermelon, melon.")
    assert p.may_contain == [] and "watermelon" in p.ingredients


def test_empty_text_is_safe():
    assert parse("").ingredients == [] and parse(None).ingredients == []


# --- Regression tests for bugs found on real validation labels (paraphrased) ---

def test_warning_inside_brackets_does_not_swallow_the_rest_of_the_list():
    # Bug: "may contain brown sugar)" had no full stop, so ricotta/milk became "may contain".
    p = parse("Sauce (tomato, sugar, may contain brown sugar), ricotta cheese (whey, milk), salt")
    assert "ricotta cheese" in p.ingredients and "milk" in p.ingredients
    assert not any("milk" in x for x in p.may_contain)


def test_contains_and_may_contain_in_one_sentence_are_split():
    p = parse("Wheat flour, water, salt Contains: Wheat, Gluten May contain: Egg, Sesame seeds, Milk.")
    assert "egg" in p.may_contain and "milk" in p.may_contain
    assert "egg" not in " ".join(p.contains_statement)


def test_runaway_warning_is_cut_and_rest_returns_to_ingredients():
    junk = "may contain traces of milk " + "x " * 150 + "wheat flour, sugar"
    p = parse("Oats, salt, " + junk)
    assert "wheat flour" in " ".join(p.ingredients)
