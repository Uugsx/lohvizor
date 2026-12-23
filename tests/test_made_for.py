"""«Насадка для Dyson Airwrap», «Ремешок для Apple Watch»: вещь «для» товара не сам товар."""
import pytest

from lohvizor.compare import relevant


@pytest.mark.parametrize(("title", "query", "keep"), [
    ("Насадка для Dyson Airwrap", "dyson airwrap", False),
    ("Ремешок для Apple Watch 9", "apple watch 9", False),
    ("Зарядка для айфон 13", "iphone 13", False),
    ("Case for iPhone 13", "iphone 13", False),
    ("Hülle für iPhone 13", "iphone 13", False),
    ("Обмен на iPhone 13", "iphone 13", False),
    ("Dyson Airwrap Complete Long", "dyson airwrap", True),
    ("Стайлер для волос Dyson Airwrap", "dyson airwrap", True),   # «для волос», а не «для Dyson»
    ("iPhone 13 для студента", "iphone 13", True),
    ("Насадка для Dyson Airwrap", "насадка dyson", True),          # ищут саму насадку
])
def test_made_for(title, query, keep):
    assert relevant(title, query, []) is keep
