"""Цена в запросе: «$500», «500 долларов», «5 mln so'm», «5 mln gacha»."""
import pytest

from lotvizor.bot import split_price


@pytest.mark.parametrize(("text", "price"), [
    ("iphone 13 до $500", (None, 500.0, "USD")),
    ("iphone 13 under $500", (None, 500.0, "USD")),
    ("iphone 13 до 500 долларов", (None, 500.0, "USD")),
    ("iphone 13 до 5 mln so'm", (None, 5e6, "UZS")),
    ("iphone 13 до 5 млн сўм", (None, 5e6, "UZS")),
    ("iphone 13 5 mln gacha", (None, 5e6, "UZS")),
    ("iphone 13 5 000 000 so'm gacha", (None, 5e6, "UZS")),
    ("iphone 13 500$ gacha", (None, 500.0, "USD")),  # «13» это модель, а не «13 500»
])
def test_price_words(text, price):
    query, got = split_price(text, "UZS")
    assert query == "iphone 13"
    assert got == price


@pytest.mark.parametrize("text", ["camry от 2010 года", "iphone 13 до 5", "iphone 13 pro max 256"])
def test_not_a_price(text):
    assert split_price(text, "UZS") == (text, None)
