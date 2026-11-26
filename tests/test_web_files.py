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
    assert s.startswith("/* Reading a photo ON THE PHONE") and "const PhoneOCR" in s and 'psm: "4"' in s
