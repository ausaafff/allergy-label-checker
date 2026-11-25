"""Photo-quality checks on images made in memory."""
from PIL import Image, ImageDraw, ImageFilter

from label_checker.quality import photo_metrics, photo_warnings


def _text_image(w=1200, h=800, bg=230, fg=20):
    img = Image.new("L", (w, h), bg)
    d = ImageDraw.Draw(img)
    for y in range(40, h - 40, 40):
        d.text((40, y), "INGREDIENTS: WHEAT FLOUR, SUGAR, MILK POWDER, SALT " * 3, fill=fg)
    return img.convert("RGB")


def test_sharp_bright_photo_has_no_warnings():
    assert photo_warnings(photo_metrics(_text_image())) == []


def test_blurry_photo_is_flagged():
    assert any("blurry" in w for w in photo_warnings(photo_metrics(_text_image().filter(ImageFilter.GaussianBlur(8)))))


def test_dark_photo_is_flagged():
    assert any("dark" in w for w in photo_warnings(photo_metrics(_text_image(bg=40, fg=10))))


def test_small_image_is_flagged():
    assert any("small" in w for w in photo_warnings(photo_metrics(_text_image(300, 200))))


def test_glare_is_flagged():
    img = _text_image()
    ImageDraw.Draw(img).rectangle([0, 0, 600, 400], fill="white")
    assert any("glare" in w for w in photo_warnings(photo_metrics(img)))
