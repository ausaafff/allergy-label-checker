"""Guard against broken front-end files (a bad edit once overwrote web/phone_ocr.js with Python code)."""
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "web"


@pytest.mark.parametrize("name", ["app.js", "phone_ocr.js"])
def test_js_is_valid_javascript(name):
    if not shutil.which("node"):
        pytest.skip("node not installed")
    r = subprocess.run(["node", "--check", str(WEB / name)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_phone_ocr_defines_reader_with_chosen_setting():
    s = (WEB / "phone_ocr.js").read_text()
    assert s.startswith("/* Reading a photo ON THE PHONE") and "const PhoneOCR" in s and 'psm: "6"' in s


def test_phone_ocr_code_is_hosted_with_the_page():
    # the phone reader loads Tesseract.js from web/vendor/ (no CDN code sees the photo): the files must exist
    s = (WEB / "phone_ocr.js").read_text()
    assert "/static/vendor/tesseract/" in s and "cdn.jsdelivr.net/npm/tesseract.js" not in s
    for f in ["tesseract.min.js", "worker.min.js", "tesseract-core-lstm.wasm.js", "tesseract-core-simd-lstm.wasm.js"]:
        assert (WEB / "vendor" / "tesseract" / f).stat().st_size > 50_000, f


def test_off_uploads_go_to_staging_until_approved():
    # Giving back (student's choice B): OFF requires testing on staging; the real database only after the student says so
    s = (WEB / "app.js").read_text()
    assert 'const OFF_WRITE = "https://world.openfoodfacts.net"' in s
    assert 'credentials: "omit"' in s and '$("share-pass").value = ""' in s     # no cookies, password never kept
