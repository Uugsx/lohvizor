"""«500 ming so'm» это 500 тысяч сумов: «ming» значит «тысяча» по-узбекски."""
import pytest

from lohvizor.bot import parse_price, split_price


@pytest.mark.parametrize(("text", "price"), [
    ("airpods до 500 ming so'm", (None, 500_000.0, "UZS")),
    ("airpods 500 ming gacha", (None, 500_000.0, "UZS")),
    ("airpods до 800 минг сўм", (None, 800_000.0, "UZS")),
])
def test_ming(text, price):
    assert split_price(text, "UZS") == ("airpods", price)


def test_ming_range():
    assert parse_price("300-500 ming", "UZS") == (300_000.0, 500_000.0, "UZS")
