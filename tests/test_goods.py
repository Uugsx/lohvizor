"""Модель любого товара по названию и скан раздела с добором цен."""
from types import SimpleNamespace

import pytest

from lotvizor import compare, flags, goods, hunt, sections, sources
from lotvizor.config import load
from lotvizor.db import Db
from lotvizor.models import Listing
from lotvizor.sources import avito

from .test_server import yaml_cfg
from .test_smoke import StubFx


@pytest.mark.parametrize(("a", "b"), [
    ("Видеокарта Gigabyte RTX 4060", "rtx-4060 palit 8gb ideal"),
    ("PALIT RTX3060Ti dual 8GB", "Продам RTX 3060 Ti"),
    ("Logitech G915 TKL клавиатура", "Клавиатура G-915 tkl logitech"),
    ("Беспроводная клавиатура Logitech MX Keys Mini", "Клавиатура logitech mx keys mini блютуз"),
    ("Проводные наушники AKG K 361 bt", "AKG K361-BT Bluetooth"),
    ("Наушники проводные AKG EO-IG955", "Наушники Samsung AKG EO IG955"),
    ("Проводные наушники аkg Samsung", "Наушники samsung akg"),
    ("Процессор i5-12400F", "Intel Core i5 12400f новый"),
    ("iPhone 13 128", "Айфон 13 256 гб"),
])
def test_same_goods(a, b):
    assert goods.key(a)
    assert goods.same(b, goods.squash(b), goods.key(a)) or goods.same(a, goods.squash(a), goods.key(b))


@pytest.mark.parametrize(("a", "b"), [
    ("Видеокарта RTX 3060", "Видеокарта RTX 3060 Ti"),
    ("Видеокарта RTX 3060", "Игровой ноутбук RTX 3060"),
    ("Клавиатура Logitech MX Keys", "Клавиатура Logitech MX Keys Mini"),
    ("SSD Samsung 990 1tb", "SSD Samsung 990 2tb"),
    ("Видеокарта RTX 3060", "Комплект RTX 3060 и i5-12400F"),
])
def test_other_goods(a, b):
    assert not goods.same(b, goods.squash(b), goods.key(a))


def test_search_without_model_compares_each_model_with_itself(tmp_path, monkeypatch):
    """«Наушники akg»: дешёвая K92 не должна считаться находкой только потому, что K361 дороже."""
    def fetch(key, fetcher, search, **kw):
        def lot(n, title, price):
            return Listing(source=key, ext_id=str(n), title=title, url=f"https://a/{n}", price=price, currency="RUB", seller=f"s{n}")
        yield from (lot(n, "Наушники AKG K92", 4000 + n) for n in range(6))
        yield from (lot(20 + n, "Наушники AKG K361", 9000 + n) for n in range(6))
        yield lot(50, "Наушники AKG K361", 7000)

    monkeypatch.setattr(sources, "fetch", fetch)
    monkeypatch.setattr(sections, "_asked", {})
    db = Db(tmp_path / "x.sqlite3")
    cfg = load(yaml_cfg(tmp_path))
    d = compare.run(cfg, db, StubFx(), None, None, "наушники akg", ["avito"], deep=True)
    assert d["mixed"]
    assert [x["lot"]["ext_id"] for x in d["markets"][0]["flips"]] == ["50"]
    assert [x["lot"]["ext_id"] for x in sections.local(cfg, db, "avito", "наушники akg")["flips"]] == ["50"]
    found = hunt.fitting(cfg, db, StubFx(), "avito", list(fetch("avito", None, None)), "наушники akg", [], 1000, lambda x: True)
    assert list(found) == ["avito:50"]
    db.close()


def test_budget_limits_purchase_but_not_the_market(tmp_path, monkeypatch):
    limits = []

    def fetch(key, fetcher, search, **kw):
        top = search.sources[key].price_max
        limits.append(top)
        rows = [(1, "Наушники AKG EO-IC100", 700), *((10 + n, "Наушники AKG EO-IC100", 1500) for n in range(6)), (30, "Наушники AKG K702", 9000)]
        for n, title, price in rows:
            if (not top and n != 1) or (top and price <= top):  # дешёвого среди свежих нет, его находит запрос с ценой
                yield Listing(source=key, ext_id=str(n), title=title, url=f"https://a/{n}", price=price, currency="RUB", seller=f"s{n}")

    monkeypatch.setattr(sources, "fetch", fetch)
    monkeypatch.setattr(sections, "_asked", {})
    db = Db(tmp_path / "x.sqlite3")
    row = compare.run(load(yaml_cfg(tmp_path)), db, StubFx(), None, None, "наушники akg", ["avito"], deep=True, budget=1000)["markets"][0]
    assert 1000 in limits
    assert [(x["lot"]["ext_id"], x["deal"]["buy_rub"], x["deal"]["sell_rub"]) for x in row["flips"]] == [("1", 700, 1500)]
    assert [x["ext_id"] for x in row["items"]] == ["1"]
    db.close()


def test_cheap_model_is_not_dropped_next_to_expensive_ones(tmp_path, monkeypatch):
    """Скриншот пользователя: на Avito 29 объявлений до 300 ₽, а программа показывала 0 из 0."""
    def fetch(key, fetcher, search, **kw):
        top = search.sources[key].price_max or 10**9
        rows = [*((n, "Проводные наушники аkg Samsung", 210 + n) for n in range(3)), *((10 + n, "Наушники samsung akg", 700) for n in range(6)),
                *((30 + n, "Наушники AKG K702", 9000) for n in range(20)), (60, "Наушники AKG EO IG955. Копия.", 200)]
        yield from (Listing(source=key, ext_id=str(n), title=title, url=f"https://a/{n}", price=price, currency="RUB", seller=f"s{n}")
                    for n, title, price in rows if price <= top)

    monkeypatch.setattr(sources, "fetch", fetch)
    monkeypatch.setattr(sections, "_asked", {})
    db = Db(tmp_path / "x.sqlite3")
    row = compare.run(load(yaml_cfg(tmp_path)), db, StubFx(), None, None, "наушники akg", ["avito"], deep=True, budget=300)["markets"][0]
    assert [x["ext_id"] for x in row["items"]] == ["0", "1", "2"]
    assert {x["lot"]["ext_id"] for x in row["flips"]} == {"0", "1", "2"}  # копия в находки не идёт
    assert all(x["deal"]["doubtful"] for x in row["flips"])  # втрое дешевле: с предупреждением
    assert {row["reasons"][x["uid"]]["why"] for x in row["items"]} == {"ok"}
    db.close()


def test_repeated_search_keeps_finds(tmp_path, monkeypatch):
    """Цены на модель добираются раз в сутки. Второй такой же поиск обязан показать те же находки."""
    asked = []

    def fetch(key, fetcher, search, **kw):
        wide = search.query == "наушники akg"
        asked.append(wide)
        rows = [(0, 210), *((n, 190) for n in range(20, 27))] if wide else [(n, 700) for n in range(1, 7)]
        yield from (Listing(source=key, ext_id=str(n), title="Наушники samsung akg" + " 1:1" * (n >= 20), url=f"https://a/{n}", price=price, currency="RUB", seller=f"s{n}")
                    for n, price in rows)

    monkeypatch.setattr(sources, "fetch", fetch)
    monkeypatch.setattr(sections, "_asked", {})
    db = Db(tmp_path / "x.sqlite3")
    runs = [compare.run(load(yaml_cfg(tmp_path)), db, StubFx(), None, None, "наушники akg", ["avito"], deep=True, budget=300)["markets"][0]
            for _ in range(2)]
    assert [[x["deal"]["profit_rub"] for x in row["flips"]] for row in runs] == [[490], [490]]
    assert asked.count(False) == 1  # второй раз площадку зря не спрашиваем
    db.close()


def test_every_listing_says_why_it_is_not_picked():
    def lot(n, title, price):
        return Listing(source="avito", ext_id=str(n), title=title, url="", price=price, currency="RUB", seller=f"s{n}"), float(price)

    market = [lot(n, "Наушники samsung akg", 700) for n in range(6)]
    own = [lot(10, "Наушники samsung akg", 300), lot(11, "Наушники samsung akg", 690), lot(12, "Наушники samsung akg", 20),
           lot(13, "Наушники samsung akg 1:1", 300), lot(14, "Наушники современные", 99), lot(15, "Наушники AKG K702", 300)]
    why = sections.reasons(own, [*market, *own])
    assert [why[x.uid]["why"] for x, _ in own] == ["ok", "dear", "ok", "flag", "model", "few"]
    assert why[own[1][0].uid]["sell_rub"] == 700
    finds = sections.scan_finds(own, [*market, *own])[0]
    assert [(x.uid, deal["odd"]) for x, deal in finds] == [(own[0][0].uid, False), (own[2][0].uid, True)]  # очень дешёвое последним


@pytest.mark.parametrize(("title", "text"), [
    ("Наушники проводные AKG EO-IG955 черные", "eo-ig955"), ("Наушники AKG K-44", "akg k-44"),
    ("Клавиатура Logitech G413", "logitech g413"), ("Наушники samsung akg", "samsung akg")])
def test_model_is_searched_the_way_people_write_it(title, text):
    assert set(goods.words(title).split()) == set(text.split())


def test_few_similar_show_their_prices():
    """Скриншот пользователя: завышенная цена выбрасывала нормальные 580 и 700 ₽."""
    lots = [(Listing(source="avito", ext_id=str(n), title="Наушники AKG EO-IG955", url="", price=p, currency="RUB"), float(p))
            for n, p in enumerate((206, 580, 700, 4000))]
    assert sections.reasons(lots[:1], lots) == {"avito:0": {"why": "few", "prices": [580, 700, 4000]}}
    more = [(Listing(source="avito", ext_id=str(9 + n), title="Наушники AKG EO-IG955", url="", price=600, currency="RUB"), 600.0) for n in range(3)]
    assert sections.reasons(lots[:1], [*lots, *more])["avito:0"] == {"why": "ok", "sell_rub": 600}


def test_ordinary_title_is_not_a_set_of_goods():
    for text in ("iPhone 13, Space Gray\nЦена 50000 р, доставка 300 р", "ThinkPad T14, Intel, SSD\nДоставка 500 руб. Цена 45000 руб"):
        assert "several" not in {kind for kind, _ in flags.find(text)}


def test_failed_cheap_request_is_reported(tmp_path, monkeypatch):
    def fetch(key, fetcher, search, **kw):
        if search.sources[key].price_max:
            raise RuntimeError("нет связи")
        yield Listing(source=key, ext_id="1", title="Наушники AKG K702", url="", price=9000, currency="RUB")
    monkeypatch.setattr(sources, "fetch", fetch)
    db = Db(tmp_path / "x.sqlite3")
    row = compare.run(load(yaml_cfg(tmp_path)), db, StubFx(), None, None, "наушники akg", ["avito"], deep=True, budget=300)["markets"][0]
    assert (row["partial"], row["count"], row["items"]) == (True, 1, [])
    db.close()


def test_avito_reads_next_pages(monkeypatch):
    pages = []

    def get_json(params):
        pages.append(params["page"])
        return params["page"]
    monkeypatch.setattr(avito, "parse_api", lambda page: [
        Listing(source="avito", ext_id=f"{page}-{n}", title="x", url="", price=1, currency="RUB") for n in range(50 if page < 3 else 10)])
    search = sources.simple_search("avito", "akg", 200)
    assert len(avito.fetch_relay(SimpleNamespace(get_json=get_json), search)) == 110
    assert pages == [1, 2, 3]


@pytest.mark.parametrize("title", ["Игровая клавиатура", "Монитор 27 дюймов 144hz", "Кабель usb type-c 2m", "Tojiboy", ""])
def test_no_model(title):
    assert goods.key(title) == ()


def test_section_scan_asks_for_missing_prices(tmp_path, monkeypatch):
    asked = []

    def lot(n, title, price):
        return Listing(source="olx", ext_id=str(n), title=title, url=f"https://olx.uz/{n}", price=price, currency="RUB", city="Ташкент", seller=f"s{n}")

    def fetch(key, fetcher, search, **kw):
        asked.append(search.query)
        if search.query == "клавиатура":
            yield lot(1, "Клавиатура Logitech G915", 6000)
            yield from (lot(10 + n, f"Клавиатура проводная {'абвгд'[n]}", 500) for n in range(5))
            yield lot(2, "Ноутбук, клавиатура с подсветкой в описании", 40_000)
        else:
            yield from (lot(100 + n, "Logitech G915", 10_000) for n in range(6))

    monkeypatch.setattr(sources, "fetch", fetch)
    monkeypatch.setattr(sections, "_asked", {})
    cfg = load(yaml_cfg(tmp_path))
    db = Db(tmp_path / "x.sqlite3")
    notes = []
    d = sections.run(cfg, db, StubFx(), None, "olx", 38, "", 200, q="клавиатура", note=notes.append)
    assert asked == ["клавиатура", "logitech g915"]
    assert [(x["lot"]["ext_id"], x["deal"]["sell_rub"]) for x in d["flips"]] == [("1", 10_000)]
    assert notes == ["узнаю цены на модели: 1 из 1"]
    sections.run(cfg, db, StubFx(), None, "olx", 38, "", 200, q="клавиатура")
    assert asked.count("logitech g915") == 1  # цены уже известны
    db.close()


def test_portal_is_its_own_device():
    """Portal — отдельный планшет, из семьи приставок его цена консоли не касается."""
    assert goods.key("Sony PlayStation 5 PS5 Portal Remote Player") == ("playstation-portal:5",)
    assert goods.key("PlayStation Portal для PS5") [0].startswith("playstation-portal")
    assert goods.key("Sony PlayStation 5 Slim 1TB")[0] == "playstation:5"
    assert goods.same("PlayStation 5 Slim", "PlayStation 5 PS5 Portal", goods.key("PlayStation 5 PS5 Portal")) is False
