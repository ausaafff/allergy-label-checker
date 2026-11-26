"""Tests for barcode scan. The database is faked, so these tests never use the internet."""
import time

import pytest
from fastapi.testclient import TestClient

from label_checker import barcode as bc
from label_checker.allergens import build_profile_allergen
from label_checker.api import app

client = TestClient(app)
NOW = time.time()
MILK = [{"name": "milk"}]


def product(text, allergens=(), traces=(), age_days=30, lang="en"):
    return {"product_name": "Test", "brands": "Brand", "lang": lang, "ingredients_text_en": text if lang == "en" else "",
            "ingredients_text": text, "allergens_tags": list(allergens), "traces_tags": list(traces),
            "last_modified_t": int(NOW - age_days * 86400)}


@pytest.fixture
def fake_db(monkeypatch):
    db = {}
    monkeypatch.setattr(bc, "fetch_product", lambda code, timeout=10.0: db.get(code))
    return db


def test_check_digit():
    assert bc.valid_barcode("3017620422003") and bc.valid_barcode("036000291452")   # EAN-13, UPC-A
    assert not bc.valid_barcode("3017620422004")      # one digit misread
    assert not bc.valid_barcode("12345") and not bc.valid_barcode("00000000")


def test_count_items_ignores_brackets():
    assert bc.count_items("flour (wheat, salt), sugar, milk powder") == 3


def test_database_tag_overrules_incomplete_text():
    p = product("sugar, palm oil, cocoa", allergens=["en:milk"])
    a, _ = bc.analyse_product("3017620422003", p, [build_profile_allergen("milk", [])])
    assert a.overall == "CAUTION" and a.verdicts["milk"].evidence == "database tag: contains"


def test_member_uses_group_tag():
    p = product("sugar, palm oil, cocoa", allergens=["en:nuts"])
    a, _ = bc.analyse_product("3017620422003", p, [build_profile_allergen("cashew", [])])
    assert a.verdicts["cashew"].status == "CAUTION"


def test_short_entry_never_safe_but_old_entry_can_be():
    prof = [build_profile_allergen("milk", [])]
    assert bc.analyse_product("3017620422003", product("sugar, palm oil"), prof)[0].overall == "CAUTION"
    old, info = bc.analyse_product("3017620422003", product("sugar, oil, salt", age_days=6 * 365), prof)
    assert old.overall == "SAFE" and info.age_years > 5 and info.last_modified      # date shown, result unchanged
    assert bc.analyse_product("3017620422003", product("sugar, oil, salt"), prof)[0].overall == "SAFE"


def test_api_avoid(fake_db):
    fake_db["8901058000290"] = product("wheat flour, palm oil, hydrolysed groundnut protein, salt")
    r = client.post("/api/check-barcode", json={"barcode": "8901058000290", "allergies": [{"name": "peanut"}]}).json()
    assert r["checkable"] and r["overall"] == "AVOID" and r["product"]["name"] == "Test"


def test_api_not_found_and_not_english(fake_db):
    r = client.post("/api/check-barcode", json={"barcode": "3017620422003", "allergies": MILK}).json()
    assert r["found"] is False and "Scan the label" in r["message"]
    fake_db["3017620422003"] = product("Zucker, Milch, Salz", lang="de")
    r = client.post("/api/check-barcode", json={"barcode": "3017620422003", "allergies": MILK}).json()
    assert r["found"] and not r["checkable"]


def test_api_bad_barcode():
    assert client.post("/api/check-barcode", json={"barcode": "3017620422004", "allergies": MILK}).status_code == 422


def test_database_diet_tag_overrules_silent_text(fake_db):
    p = product("sugar, cocoa, palm oil, salt")
    p["ingredients_analysis_tags"] = ["en:non-vegan", "en:vegetarian"]
    fake_db["3017620422003"] = p
    r = client.post("/api/check-barcode", json={"barcode": "3017620422003", "diets": ["vegan", "vegetarian"]}).json()
    st = {v["name"]: (v["status"], v["evidence"]) for v in r["verdicts"]}
    assert st["Vegan"] == ("CAUTION", "database: non-vegan") and st["Vegetarian"][0] == "SAFE"
