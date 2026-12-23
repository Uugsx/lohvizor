"""Машины на OLX.uz пишут по-русски, латиницей и по-узбекски: «Джентра», «Gentra», «Jentra»."""
import pytest

from lotvizor.compare import relevant
from lotvizor.normalize import norm_text


@pytest.mark.parametrize(("title", "query"), [
    ("Gentra 2019", "джентра"),
    ("Jentra 2020", "gentra"),
    ("Nexia 3", "нексия 3"),
    ("Neksiya 3 2018", "nexia 3"),
    ("Chevrolet Spark", "спарк"),
    ("Malibu 2", "малибу 2"),
    ("Lacetti 2012", "lasetti"),
    ("Toyota Camry 70", "камри 70"),
    ("Hyundai Sonata", "соната"),
    ("Kia K5", "киа к5"),
    ("Chevrolet Onix", "оникс"),
])
def test_car_names(title, query):
    assert relevant(title, query, [])


def test_other_generation_differs():
    assert not relevant("Nexia 2", "нексия 3", [])


def test_cobalt_spellings_are_one_word():
    assert norm_text("Шевроле Кобальт") == norm_text("Chevrolet Cobalt") == norm_text("shevrole kobalt")
