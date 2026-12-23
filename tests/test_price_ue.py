"""«у.е.» (условные единицы) на OLX.uz это доллары, так пишут цены машин."""
import pytest

from lotvizor.bot import parse_price, split_price


@pytest.mark.parametrize(("text", "query", "price"), [
    ("nexia 3 до 10000 у.е.", "nexia 3", (None, 10000.0, "USD")),
    ("cobalt до 12 000 y.e.", "cobalt", (None, 12000.0, "USD")),
    ("camry 70 до 25000 уе", "camry 70", (None, 25000.0, "USD")),
    ("gentra от 9000 у.е. до 12000 у.е.", "gentra", (9000.0, 12000.0, "USD")),
])
def test_ue_is_usd(text, query, price):
    assert split_price(text, "UZS") == (query, price)


def test_words_with_ye_are_not_dollars():
    assert parse_price("goodbye 5000", "UZS")[2] == "UZS"
    assert split_price("bye bye до 5000 сум", "UZS")[1] == (None, 5000.0, "UZS")
