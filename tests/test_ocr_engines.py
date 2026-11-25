"""Rebuilding text from OCR boxes: columns must not be glued together."""
from label_checker.ocr_engines import _boxes_to_text


def test_two_columns_are_kept_apart():
    # (top, bottom, left, right, text): ingredients column on the left, an advert column on the right
    boxes = [(0, 10, 0, 100, "Ingredients: almonds,"), (0, 10, 150, 260, "A great addition"),
             (12, 22, 0, 100, "peanuts, salt."), (12, 22, 150, 260, "to your cheese board.")]
    text = _boxes_to_text(boxes)
    assert "Ingredients: almonds,\npeanuts, salt." in text
    assert "almonds, A great" not in text


def test_single_column_reads_top_to_bottom():
    boxes = [(12, 22, 0, 100, "second line"), (0, 10, 0, 100, "first line")]
    assert _boxes_to_text(boxes) == "first line\nsecond line"


def test_stray_scrap_does_not_split_a_block():
    # a tiny scrap above the text must not split the first line from the rest
    boxes = [(0, 5, 60, 70, "ROI"), (10, 20, 0, 200, "Ingredients: peanut protein, milk chocolate,"),
             (22, 32, 0, 200, "milk solids, salt.")]
    text = _boxes_to_text(boxes)
    assert "Ingredients: peanut protein, milk chocolate,\nmilk solids, salt." in text
