"""Чехлы, стёкла и запчасти, написанные на OLX.uz по-узбекски или латиницей, не мешают цене телефона."""
import pytest

from lotvizor.compare import relevant


@pytest.mark.parametrize(("title", "query"), [
    ("iPhone 13 uchun chexol", "iphone 13"),
    ("Chexol iPhone 13", "iphone 13"),
    ("iPhone 13 g'ilof", "iphone 13"),
    ("iPhone 13 gʻilof", "iphone 13"),
    ("Steklo iPhone 13", "iphone 13"),
    ("iPhone 13 displey", "iphone 13"),
    ("Dyson Airwrap uchun nasadka", "dyson airwrap"),
    ("iPhone 13 uchun oyna", "iphone 13"),
])
def test_uzbek_accessories_dropped(title, query):
    assert not relevant(title, query, [])


@pytest.mark.parametrize("title", [
    "iPhone 13 holati yaxshi",
    "iPhone 13 128 gb sotiladi",
    "iPhone 13 + chexol sovg'a",
])
def test_phone_itself_kept(title):
    assert relevant(title, "iphone 13", [])


def test_searching_for_the_case_itself():
    assert relevant("iPhone 13 uchun chexol", "chexol iphone 13", [], accessories=True)
