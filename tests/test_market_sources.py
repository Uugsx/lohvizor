"""Разбор ответов магазинов и обхода: без сети, на снятых фикстурах.

Ответы Ozon и Wildberries сняты живыми запросами через хост перевода, страница
Vinted — через читалку. Поля проверяем по тем, что реально пришли, чтобы
переименование в API замечалось тестом, а не прогоном.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from lotvizor.sources import ozon, vinted, wildberries
from lotvizor.sources.bypass import translate_host, unwrap, via_translate

FIX = Path(__file__).parent / "fixtures"


def test_translate_host_replaces_dots():
    assert translate_host("https://www.ozon.ru/api/x?y=1") == "www-ozon-ru.translate.goog"


def test_via_translate_keeps_path_and_sets_lang():
    url = via_translate("https://search.wb.ru/exactmatch?query=a%20b", "de")
    assert url.startswith("https://search-wb-ru.translate.goog/exactmatch?")
    assert "query=a+b" in url
    assert "_x_tr_tl=de" in url
    assert "_x_tr_sl=ru" in url


def test_unwrap_cuts_html_wrapper():
    body = ('<html><head><meta content="X-Translated-By"></head><body>'
            '{"products": [{"id": 1}]}</body></html>')
    assert unwrap(body) == {"products": [{"id": 1}]}


def test_unwrap_plain_json():
    assert unwrap(' {"a": 1} ') == {"a": 1}


def test_unwrap_garbage_raises():
    with pytest.raises(RuntimeError):
        unwrap("<html>капча</html>")


def test_ozon_parse_takes_name_price_and_sku():
    items = ozon.parse(json.loads((FIX / "ozon.json").read_text(encoding="utf-8")))
    assert len(items) == 2
    first = items[0]
    assert first.source == "ozon" and first.currency == "RUB"
    assert first.ext_id.isdigit()
    assert "K240" in first.title  # имя, а не «999 ед осталось»
    assert first.price == 8390.0  # текущая цена, не зачёркнутая
    assert first.url.startswith("https://www.ozon.ru/product/")
    assert first.images and first.images[0].startswith("https://")


def test_ozon_skips_tile_without_price():
    state = {"widgetStates": {"tileGridDesktop-1": json.dumps(
        {"items": [{"sku": 5, "action": {"link": "/product/x-1/"}}]})}}
    assert ozon.parse(state) == []


def test_wildberries_parse_divides_kopecks():
    items = wildberries.parse(json.loads((FIX / "wildberries.json").read_text(encoding="utf-8")))
    assert items
    for item in items:
        assert item.source == "wildberries" and item.currency == "RUB"
        assert item.ext_id.isdigit()
        assert item.price and item.price < 100000
        assert item.url.startswith("https://www.wildberries.ru/catalog/")
        assert item.images and "wbbasket.ru" in item.images[0]


def test_wildberries_photo_bucket_grows_with_volume():
    # корзина и путь считаются от самого id: крупные vol уходят в старшие хосты
    big, small = {"id": 500_000_000}, {"id": 1_000_000}
    assert wildberries.photo(big) != wildberries.photo(small)
    assert "/vol5000/" in wildberries.photo(big)


def test_vinted_parse_markdown_cards():
    items = vinted.parse((FIX / "vinted.txt").read_text(encoding="utf-8"))
    assert len(items) >= 5
    first = items[0]
    assert first.source == "vinted" and first.currency == "EUR"
    assert first.url.startswith("https://www.vinted.lt/items/")
    assert "?" not in first.url  # referrer из ссылки убираем
    assert first.price and first.price > 0
    assert first.condition
    assert "brand:" not in first.title and "condition:" not in first.title
    assert not any("€" in part for part in [first.title])


def test_vinted_dead_card_is_skipped():
    text = ("[,,Мёртвый лот, brand: AKG, condition: Good, 10.00 €, 11.50 €]"
            "(https://www.vinted.lt/items/1-dead?referrer=catalog)\n\n"
            "This item is no longer available\n")
    assert vinted.parse(text) == []


def test_wildberries_dest_survives_empty_sources(monkeypatch):
    """Без extra в адрес уходило бы «None», и площадка отдавала бы пусто."""
    from lotvizor.config import Search, SourceQuery

    urls: list[str] = []

    def fake_get(fetcher, url, *a, **k):
        urls.append(url)
        return {"products": []}

    monkeypatch.setattr(wildberries, "get_json", fake_get)
    search = Search(name="simple", query="dyson", limit=30, sources={"wildberries": SourceQuery()})
    list(wildberries.fetch(None, search))
    assert "dest=None" not in urls[0]
    assert f"dest={wildberries.DEST}" in urls[0]

    urls.clear()
    search.sources["wildberries"].extra = {"dest": "-111"}
    list(wildberries.fetch(None, search))
    assert "dest=-111" in urls[0]


def test_wildberries_cheap_price_is_in_kopecks_too():
    assert wildberries._kopeck(50000) == 500
    assert wildberries._kopeck(150000) == 1500
