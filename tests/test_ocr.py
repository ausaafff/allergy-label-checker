"""OCR smoke tests: images are generated in memory (no photo is ever saved)."""
import io

from PIL import Image, ImageDraw, ImageFont

from label_checker.ocr import read_photo


def _label_png(text, fg="black", bg="white"):
    img = Image.new("RGB", (1400, 200), bg)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 56)
    except OSError:
        font = ImageFont.load_default()
    ImageDraw.Draw(img).text((30, 60), text, fill=fg, font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_reads_dark_text_on_light():
    assert "WHEAT" in read_photo(_label_png("INGREDIENTS: WHEAT FLOUR, MILK")).upper()


def test_reads_white_text_on_dark_background():
    assert "MILK" in read_photo(_label_png("INGREDIENTS: SUGAR, MILK", fg="white", bg="black")).upper()


def test_sideways_photo_is_rotated_and_read():
    img = Image.open(io.BytesIO(_label_png("INGREDIENTS: SUGAR, WHEAT FLOUR, MILK POWDER, SALT, PALM OIL, COCOA"))).rotate(90, expand=True)
    buf = io.BytesIO(); img.save(buf, format="PNG")
    vocab = {w: 1000 for w in ["ingredients", "sugar", "wheat", "flour", "milk", "powder", "salt", "palm", "oil", "cocoa"]}
    assert "WHEAT" in read_photo(buf.getvalue(), vocab=vocab).upper()
