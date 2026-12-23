"""«Айфон 13 Про Макс» по-русски тоже Pro Max: не смешивается с обычным iPhone 13."""
import pytest

from lohvizor.compare import relevant
from lohvizor.match import variant
from lohvizor.normalize import title_has


@pytest.mark.parametrize(("title", "kind"), [
    ("Айфон 13 Про Макс 256", {"pro", "max"}),
    ("Iphone 13 про макс", {"pro", "max"}),
    ("айфон 15 промакс", {"pro", "max"}),
    ("iPhone 13 Про 128", {"pro"}),
    ("Айфон 13 мини", {"mini"}),
    ("iPhone 14 Плюс", {"plus"}),
    ("Samsung S23 Ультра", {"ultra"}),
    ("Айфон 13", set()),
])
def test_russian_variant_words(title, kind):
    assert variant(title) == kind


def test_pro_max_does_not_spoil_base_model_prices():
    assert relevant("Айфон 13 128", "iphone 13", [])
    assert not relevant("Айфон 13 Про Макс 256", "iphone 13", [])
    assert relevant("Айфон 13 Про Макс 256", "iphone 13 pro max", [])


def test_airpods_in_russian():
    assert title_has("Аирподс про 2", "airpods pro")


def test_uzbek_latin_iphone():
    assert title_has("Ayfon 13 pro max 256", "iphone 13")
    assert title_has("Aifon 11", "айфон 11")
