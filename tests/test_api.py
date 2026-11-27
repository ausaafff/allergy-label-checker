"""Tests for the web API (no real server needed: FastAPI's TestClient calls it directly)."""
import io
import json

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from label_checker.api import app

client = TestClient(app)


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"]


def test_allergens_lists_core_nine_and_presets():
    r = client.get("/api/allergens").json()
    assert len(r["core"]) == 9 and any(p["name"] == "sulphites" for p in r["presets"])
    assert r["disclaimer"] == "Not medical advice. Always check the real label."


def test_check_text_avoid_with_reason():
    r = client.post("/api/check-text", json={"text": "Ingredients: sugar, whey powder.", "allergies": [{"name": "milk"}]})
    v = r.json()["verdicts"][0]
    assert r.json()["overall"] == "AVOID" and "whey" in v["reasons"][0]


def test_basic_check_allergy_not_found_is_marked():
    r = client.post("/api/check-text", json={"text": "apple, banana", "allergies": [{"name": "mango"}]}).json()
    assert r["overall"] == "SAFE" and r["verdicts"][0]["evidence"] == "not found (basic check)"
    # no food family and no ready-made list (kiwi, latex): we only know the typed word -> never green
    r = client.post("/api/check-text", json={"text": "apple, banana", "allergies": [{"name": "kiwi"}]}).json()
    assert r["overall"] == "CAUTION" and r["verdicts"][0]["evidence"] == "not found (name search only)"


def test_allergy_names_shows_list_and_level():
    r = client.post("/api/allergy-names", json={"name": "chickpea"}).json()
    assert r["level"] != "core" and "besan" in r["names"]


def test_check_photo_in_memory():
    img = Image.new("RGB", (1400, 220), "white")
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 56)
    except OSError:
        font = ImageFont.load_default()
    ImageDraw.Draw(img).text((30, 70), "INGREDIENTS: WHEAT FLOUR, SUGAR, SALT", fill="black", font=font)
    buf = io.BytesIO(); img.save(buf, format="PNG")
    r = client.post("/api/check-photo", files={"photo": ("label.png", buf.getvalue(), "image/png")},
                    data={"allergies": json.dumps([{"name": "wheat"}])})
    assert r.status_code == 200
    assert r.json()["verdicts"][0]["status"] in {"AVOID", "CAUTION"}     # never SAFE for a wheat label


def test_bad_allergies_field_is_rejected():
    r = client.post("/api/check-photo", files={"photo": ("x.png", b"123", "image/png")}, data={"allergies": "milk"})
    assert r.status_code == 422


def test_phone_mode_when_server_cannot_read_photos(monkeypatch):
    monkeypatch.setenv("LABEL_CHECKER_OCR", "none")
    assert client.get("/api/health").json()["photo_ocr"] == "phone"
    r = client.post("/api/check-photo", files={"photo": ("x.png", b"123", "image/png")},
                    data={"allergies": json.dumps([{"name": "milk"}])})
    assert r.status_code == 503


def test_short_typed_text_is_checked_not_called_unreadable():
    r = client.post("/api/check-text", json={"text": "Milk", "allergies": [{"name": "milk"}]}).json()
    assert r["overall"] == "AVOID" and r["notes"] == []


# ---- diets (Phase 7)
def test_allergens_lists_diets_with_descriptions():
    r = client.get("/api/allergens").json()
    assert [d["key"] for d in r["diets"]] == ["vegan", "vegetarian", "eggetarian", "jain", "halal"]
    assert "egg" in r["diets"][1]["description"].lower()


def test_check_text_diet_only():
    r = client.post("/api/check-text", json={"text": "Ingredients: sugar, gelatine, citric acid", "diets": ["vegetarian"]}).json()
    v = r["verdicts"][0]
    assert r["overall"] == "AVOID" and v["level"] == "diet" and v["name"] == "Vegetarian" and "gelatine" in v["reasons"][0]


def test_check_text_allergy_and_diet_together():
    r = client.post("/api/check-text", json={"text": "Ingredients: rice, aloo, salt", "allergies": [{"name": "milk"}],
                                             "diets": ["jain"]}).json()
    assert {v["name"]: v["status"] for v in r["verdicts"]} == {"Milk": "SAFE", "Jain": "AVOID"}


def test_unknown_diet_or_empty_profile_rejected():
    assert client.post("/api/check-text", json={"text": "rice", "diets": ["paleo"]}).status_code == 422
    assert client.post("/api/check-text", json={"text": "rice"}).status_code == 422


def test_unreadable_photo_text_never_green_for_diets():
    r = client.post("/api/check-text", json={"text": "x", "diets": ["vegan"], "from_photo": True}).json()
    assert r["overall"] == "CAUTION"


# ---- medicines (Phase 7, Part 4)
def test_check_medicine_drug_allergy_with_guideline_reason():
    r = client.post("/api/check-medicine", json={
        "text": "Each capsule contains: Cefalexin 500 mg. Excipients: magnesium stearate, talc.",
        "drug_allergies": ["penicillin"]}).json()
    v = r["verdicts"][0]
    assert r["kind"] == "medicine" and r["overall"] == "CAUTION" and v["level"] == "drug" and "Table XII" in v["reasons"][0]
    assert r["medicine"] == {"actives": ["cefalexin"], "fillers_listed": True}
    assert "doctor or pharmacist" in r["disclaimer"]


def test_check_medicine_food_and_q_s():
    r = client.post("/api/check-medicine", json={"text": "Each tablet contains: Paracetamol IP 650 mg. Excipients q.s.",
                                                 "allergies": [{"name": "milk"}]}).json()
    assert r["overall"] == "CAUTION" and r["verdicts"][0]["evidence"] == "fillers not listed"


def test_drug_allergy_lookup():
    r = client.post("/api/drug-allergy", json={"name": "Amoxycillin"}).json()
    assert r["drugs"] == ["amoxicillin"] and r["families"] == ["Penicillins"]
    assert client.post("/api/drug-allergy", json={"name": "zzzqx"}).json()["known"] is False


def test_allergens_lists_drug_presets_and_nlm_credit():
    r = client.get("/api/allergens").json()
    assert any(p["key"] == "nsaid" for p in r["drug_presets"]) and "National Library of Medicine" in r["credits"]


def test_food_check_needs_a_food_allergy_or_diet():
    # audit finding: medicine allergies alone gave an empty yellow food card
    r = client.post("/api/check-text", json={"text": "Ingredients: milk", "drug_allergies": ["penicillin"]})
    assert r.status_code == 422 and "switch to Medicine" in r.json()["detail"]
    r = client.post("/api/check-barcode", json={"barcode": "3017620422003", "drug_allergies": ["penicillin"]})
    assert r.status_code == 422
