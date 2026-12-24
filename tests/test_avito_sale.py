"""Скидка на Avito: платить нужно меньше, чем написано в priceDetailed.value (наушники AKG, 24.12.2026)."""
from __future__ import annotations

import json

import pytest

from lohvizor.db import Db
from lohvizor.sources import avito


def price(full, **extra):
    detailed = {"value": full, **extra.pop("detailed", {})}
    items = [{"value": {"id": 1, "title": "Наушники AKG", "url": "/x_1", "priceDetailed": detailed, **extra}}]
    return avito.parse_api({"result": {"items": items}})[0]


def step(*parts, wrap=False):
    return {"PriceStep": [{"componentData": p} if wrap else p for p in parts]}


@pytest.mark.parametrize("wrap", [False, True])
def test_sale_price_wins_over_the_crossed_one(wrap):
    iva = step({"component": "price", "payload": {"price": {"value": 376, "string": "376 ₽"}}},
               {"component": "discount", "payload": {"old_string": "470 ₽", "percent": "−20%"}}, wrap=wrap)
    lot = price(470, iva=iva)
    assert lot.price == 376 and lot.raw["full_price"] == 470


def test_percent_alone_is_enough():
    assert price(550, iva=step({"component": "discount", "payload": {"old_string": "550 ₽", "percent": 31}})).price == 379  # столько же показал сайт
    assert price(470, detailed={"string": "376", "stringWithoutDiscount": "470 ₽"}).price == 376


def test_doubtful_numbers_keep_the_full_price():
    assert price(470).price == 470 and "full_price" not in price(470).raw
    # value уже со скидкой: второй раз не вычитаем
    assert price(376, iva=step({"component": "discount", "payload": {"old_string": "470 ₽", "percent": 20}})).price == 376
    # цена за месяц рассрочки это не скидка
    assert price(50000, iva=step({"component": "price", "payload": {"value": 4500}})).price == 50000
    assert price(None, iva={"PriceStep": None}).price is None


def test_unknown_sale_layout_is_kept_for_a_look():
    lot = price(470, iva=step({"component": "discountBadge", "payload": {"text": "376"}}))
    assert lot.price == 470 and "discountBadge" in lot.raw["price_step"]
    assert "price_step" not in price(470, iva=step({"component": "price", "payload": {"value": 470}})).raw


def test_sale_details_reach_the_base(tmp_path):
    db = Db(tmp_path / "a.sqlite3")
    for lot in (price(470), price(470, iva=step({"component": "discountBadge", "payload": {"text": "376"}}))):
        db.upsert_listing(lot.to_row(), "наушники akg", lot.price)
        kept = json.loads(db.conn.execute("SELECT raw FROM listings").fetchone()["raw"])
        assert list(kept) == (["price_step"] if "price_step" in lot.raw else [])
    db.close()
