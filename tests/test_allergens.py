"""Tests for the allergen name lists. Run: .venv/bin/python -m pytest -q"""
import pytest

from label_checker.allergens import CORE_KEYS, build_allergen, core_allergens, taxonomy_names, TAXONOMY_FILE


def test_there_are_exactly_nine_core_allergens():
    assert set(CORE_KEYS) == {"milk", "egg", "peanut", "tree_nuts", "soy", "wheat_gluten", "fish",
                              "shellfish", "sesame"}


def test_hidden_names_from_the_rulebook_are_present():
    core = core_allergens()
    assert "whey" in core["milk"].names and "casein" in core["milk"].names and "ghee" in core["milk"].names
    assert "semolina" in core["wheat_gluten"].names and "maida" in core["wheat_gluten"].names
    assert "tahini" in core["sesame"].names
    assert "worcestershire" in core["fish"].names


def test_look_alikes_are_listed_as_not_names():
    core = core_allergens()
    assert "cocoa butter" in core["milk"].not_names
    assert "coconut" in core["tree_nuts"].not_names
    assert "buckwheat" in core["wheat_gluten"].not_names


def test_no_word_is_both_a_name_and_a_not_name():
    for a in core_allergens().values():
        assert not set(a.names) & set(a.not_names), a.key


def test_user_typed_core_names_map_to_core():
    assert build_allergen("Gluten").key == "wheat_gluten"
    assert build_allergen("peanuts").level == "core"
    assert build_allergen("Dairy").key == "milk"


def test_other_allergy_is_never_core_and_keeps_user_names():
    kiwi = build_allergen("kiwi", extra_names=["Chinese gooseberry"])
    assert kiwi.level in {"taxonomy", "user"}
    assert "chinese gooseberry" in kiwi.names and "kiwi" in kiwi.names


@pytest.mark.skipif(not TAXONOMY_FILE.exists(), reason="taxonomy file not downloaded")
def test_family_tree_finds_hidden_names_for_mustard():
    names = [n.lower() for n in taxonomy_names("mustard")]
    assert "mustard seed" in names and "dijon mustard" in names
    assert build_allergen("mustard").level == "taxonomy"
