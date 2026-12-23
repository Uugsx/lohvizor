"""Слова аксессуаров ищутся с начала слова: «Global version» и «в стоке» не чехол."""
import pytest

from lohvizor.compare import relevant


@pytest.mark.parametrize(("title", "query", "keep"), [
    ("Xiaomi Redmi Note 12 Global version", "redmi note 12", True),   # «obal» внутри «global»
    ("iPhone 13 128 stok", "iphone 13", True),                         # «tok » внутри «stok »
    ("Samsung S23 showcase", "samsung s23", True),                     # «case» внутри «showcase»
    ("iPhone 13 discover", "iphone 13", True),                         # «cover» внутри «discover»
    ("iPhone 13 + case", "iphone 13", True),                           # телефон с чехлом в придачу
    ("Чехол для iPhone 13", "iphone 13", False),
    ("Чехол для iPhone 13", "чехол iphone 13", True),                  # ищут сам чехол
    ("iPhone 13 чехлы", "iphone 13", False),
    ("iPhone 13 hülle", "iphone 13", False),
    ("iPhone 13 tok 128", "iphone 13", False),
    ("iPhoneケース 13", "iphone 13", False),                            # по-японски слитно
    ("iPhone 13 for parts", "iphone 13", False),
])
def test_accessory_words(title, query, keep):
    assert relevant(title, query, []) is keep
