"""Tests for finding the ingredient list inside OCR text (hand-made examples)."""
from label_checker.extract import extract, extract_rules

OCR = """CHOCO CRUNCH 200g
Nutrition Facts Serving size 30g Calories 150
INGREDIENTS: Sugar, wheat flour, cocoa butter, whole milk powder, soy lecithin.
May contain peanuts and tree nuts.
Store in a cool dry place. Best before: see lid.
Manufactured by ACME Foods, www.acme.example"""


def test_rules_find_the_list_and_stop_at_next_section():
    e = extract_rules(OCR)
    assert e.text.lower().startswith("sugar, wheat flour")
    assert "store in a cool" not in e.text.lower() and "nutrition" not in e.text.lower()


def test_allergy_statement_after_the_list_is_kept():
    assert "may contain peanuts and tree nuts" in extract_rules(OCR).text.lower()


def test_ocr_damaged_marker_is_found():
    assert extract_rules("lNGREDlENTS: rice, salt. Store dry.").text.lower().startswith("rice, salt")


def test_no_marker_falls_back_to_whole_text():
    e = extract("rice, salt, water")
    assert e.method == "whole text" and e.text == "rice, salt, water"


def test_serving_suggestion_is_not_part_of_the_list():
    e = extract_rules("INGREDIENTS: sugar, wheat flour. Serving idea: top with sesame seeds.")
    assert "sesame" not in e.text.lower()


def test_ocr_damaged_heading_is_found():
    # Student's peanut-butter photo: OCR read "INGREDIENTS" as "INEREDIENTS".
    e = extract_rules("Nutrition 190 kcal\nINEREDIENTS: ROASTED PEANUTS, SUGAR, SALT.\nVisit us at jif.com")
    assert e.text.upper().startswith("ROASTED PEANUTS")


def test_blank_line_ends_the_list():
    e = extract_rules("Ingredients: almonds, cashews, peanuts\n\nA great addition to your cheese board.")
    assert "cheese" not in e.text.lower()
