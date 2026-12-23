"""Копии рядом с оригиналом: цена подделки не должна становиться обычной ценой."""
from __future__ import annotations

from lohvizor import flags
from lohvizor.compare import copy_cut


def test_flat_market_has_no_copies():
    assert copy_cut([100.0] * 8) == 0.0
    assert copy_cut([100, 110, 120, 130]) == 0.0  # разброс меньше трёх раз


def test_broken_market_is_cut_in_half():
    """AirPods в Казахстане: 17 500 ₸ рядом со 185 000 ₸ — половина выдачи это копии."""
    prices = [3116, 3561, 5876, 7122, 8011, 8012, 9793, 10683, 12286, 15135, 15135, 16025, 17100, 18500, 20000, 32940]
    cut = copy_cut([float(p) for p in prices])
    assert cut and 3116 < cut < 20000  # режем дешёвое, но не самоё дорогое


def test_too_few_prices_stay_whole():
    assert copy_cut([100.0, 900.0]) == 0.0


def test_airpods_premium_is_a_copy():
    assert flags.bad("AirPods Pro 2 Premium", "")
    assert flags.bad("Наушники AirPods 2 — Премиум", "")
    assert not flags.bad("Apple AirPods Pro 2 USB-C оригинал", "")
    assert not flags.bad("Samsung Galaxy S23 Ultra 256 ГБ", "")  # «премиум» без наушников не признак копии
