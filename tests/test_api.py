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
    r = client.post("/api/check-text", json={"text": "apple, banana", "allergies": [{"name": "kiwi"}]}).json()
    assert r["overall"] == "SAFE" and r["verdicts"][0]["evidence"] == "not found (basic check)"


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
