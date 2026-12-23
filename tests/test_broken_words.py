"""Сломанное «на запчасти» на разных языках не тянет обычную цену рабочего товара вниз."""
import pytest

from lohvizor.compare import relevant


@pytest.mark.parametrize("title", [
    "iPhone 13 донор",
    "iPhone 13 не включается",
    "iPhone 13 für Bastler",
    "iPhone 13 kaputt",
    "iPhone 13 na części",
    "iPhone 13 pour pièces",
    "iPhone 13 broken screen",
    "iPhone 13 za části",
])
def test_broken_dropped(title):
    assert not relevant(title, "iphone 13", [])


@pytest.mark.parametrize("title", [
    "iPhone 13 nicht kaputt",
    "iPhone 13 not broken",
    "iPhone 13 pas cassé",
    "iPhone 13 без ремонта, не донор",
    "iPhone 13 unbroken",
])
def test_working_kept(title):
    assert relevant(title, "iphone 13", [])


def test_searching_for_broken_on_purpose():
    assert relevant("iPhone 13 донор", "iphone 13 донор", [])
