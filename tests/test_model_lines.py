"""Линейки Redmi Note и Galaxy Note, MacBook на разных чипах не смешиваются с соседними моделями."""
import pytest

from lotvizor import match
from lotvizor.compare import relevant


@pytest.mark.parametrize(("title", "query"), [
    ("Redmi Note 12", "xiaomi 12"),
    ("Xiaomi 12", "redmi note 12"),
    ("Redmi Note 12 Pro", "xiaomi 12 pro"),
    ("Galaxy Note 20 Ultra", "galaxy note 20"),
    ("MacBook Air M2", "macbook air m1"),
])
def test_neighbour_models_differ(title, query):
    assert not relevant(title, query, [])


@pytest.mark.parametrize(("title", "query"), [
    ("Redmi Note 12 Pro 256GB", "redmi note 12 pro"),
    ("Galaxy Note 20 Ultra 5G", "galaxy note 20 ultra"),
    ("MacBook Air M1 2020 8/256", "macbook air m1"),
])
def test_same_model_found(title, query):
    assert relevant(title, query, [])


def test_variant_keeps_all_marks():
    assert match.variant("Redmi Note 12 Pro") == {"note", "pro"}
    assert match.variant("iPhone 13 Pro Max") == {"pro", "max"}
    assert match.variant("iPhone 13, note: battery 90%") == frozenset()


def test_macbook_chip_is_generation():
    assert match.generation("MacBook Air M2 2022") == "macbook:m2"
    assert match.generation("MacBook Pro 14 M3 Pro") == "macbook:m3"
    assert match.generation("MacBook Air 2017") == ""
