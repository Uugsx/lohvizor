"""«Retina Display» это сам MacBook, а «Display für iPhone 13» и «дисплей» к телефону это запчасть."""
import pytest

from lotvizor.compare import relevant


@pytest.mark.parametrize(("title", "query", "keep"), [
    ("MacBook Pro 14 M3 Liquid Retina Display", "macbook pro", True),
    ("Samsung S23 Dynamic AMOLED display", "samsung s23", True),
    ("Display für iPhone 13 OLED", "iphone 13", False),
    ("Дисплей для iPhone 13", "iphone 13", False),
    ("iPhone 13 дисплей оригинал", "iphone 13", False),
])
def test_display_word(title, query, keep):
    assert relevant(title, query, []) is keep
