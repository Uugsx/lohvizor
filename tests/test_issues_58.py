"""Неточности 58-143 (ночной прогон). Пункты про страницу проверяет tests/ui/smoke.mjs."""
from __future__ import annotations

import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from lohvizor import compare, editions, flags, flip, goods, match, sections, server
from lohvizor.db import Db
from lohvizor.models import Listing

from .test_server import yaml_cfg
from .test_smoke import StubFx


@pytest.fixture
def web(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    yield api.lohvizor, TestClient(api, raise_server_exceptions=False)
    api.lohvizor.db.close()


def lot(title: str, uid: str = "1", price: float = 1000.0, source: str = "olx", **extra) -> Listing:
    return Listing(source=source, ext_id=uid, title=title, url=f"https://x/{uid}", price=price, currency="RUB", seller=uid, **extra)


# 91
def test_two_searches_at_once_do_not_lock_the_base(tmp_path):
    db, errors, gate = Db(tmp_path / "a.sqlite3"), [], threading.Barrier(6)

    def work() -> None:
        gate.wait()
        try:
            for n in range(60):
                db.upsert_listing(lot("iPhone 13", str(n)).to_row(), "iphone 13", 1000.0)
        except Exception as exc:
            errors.append(exc)
    threads = [threading.Thread(target=work) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    assert db.conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0] == 60
    db.close()


def test_failed_write_does_not_hold_the_base(tmp_path):
    db = Db(tmp_path / "a.sqlite3")
    db.upsert_listing(lot("iPhone 13").to_row(), "iphone 13", 1000.0)
    db.conn.execute("INSERT INTO price_log (uid, price, currency, ts) VALUES ('x', 1, 'RUB', 1)")
    with pytest.raises(sqlite3.IntegrityError):
        db.conn.execute("INSERT INTO listings (uid) VALUES ('olx:1')")
    assert not db.conn.in_transaction
    other = sqlite3.connect(tmp_path / "a.sqlite3", timeout=0.2)
    other.execute("DELETE FROM price_log")  # раньше тут было «database is locked»
    other.close()
    db.close()


# 121, 141
VERSIONS = [("PlayStation 5", "PlayStation 5 Digital"), ("PS5 с дисководом", "PS5 без дисковода"), ("Meta Quest 3", "Meta Quest 3S"),
            ("Google Pixel 7", "Google Pixel 7a"), ("Xbox One S 500GB", "Xbox One X 500GB"), ("Xbox Series X", "Xbox Series S"),
            ('MacBook Air M2 13"', 'MacBook Air M2 15"'), ("Apple Watch Series 8 41mm", "Apple Watch Series 8 45mm"),
            ("MacBook Pro 14 M3 Pro", "MacBook Pro 14 M3"), ("iPad Air 5 Cellular", "iPad Air 5 Wi-Fi"), ("DJI Mini 2", "DJI Mini 2 SE"),
            ("GoPro Hero 11 Black", "GoPro Hero 11 Black Mini"), ("Galaxy Tab S9", "Galaxy Tab S9 FE"), ("Nintendo Switch", "Nintendo Switch OLED")]


@pytest.mark.parametrize(("one", "two"), VERSIONS)
def test_versions_are_different_goods(one, two):
    assert goods.key(one) != goods.key(two)
    assert not goods.same(one, goods.squash(one), goods.key(two))
    assert not goods.same(two, goods.squash(two), goods.key(one))
    assert editions.clash(one, two) and not editions.clash(one, one)
    assert not match.pick(one, [{"title": two, "price_rub": 1}], 0.1, 3)


@pytest.mark.parametrize(("one", "two"), [("iPhone 13 128GB", "iPhone 13 256GB"), ("Nexia 3 2020", "Nexia 3 2015")])
def test_pairs_check_memory_and_year(one, two):
    assert not match.pick(one, [{"title": two, "price_rub": 1}], 0.1, 3)
    assert match.pick(one, [{"title": one, "price_rub": 1}], 0.1, 3)


def test_same_version_written_differently():
    assert goods.key("PS5 Digital") == goods.key("PlayStation 5 Digital Edition")
    assert goods.key("AirPods Pro") and goods.key("AirPods Pro") != goods.key("AirPods Pro 2")
    assert not editions.marks("PS5 + цифровые игры") and not editions.marks("Pixel 7 128GB")


def test_cheap_version_is_not_a_deal():
    market = [(lot("PlayStation 5 Slim", f"d{n}", 45000), 45000.0) for n in range(6)]
    market += [(lot("PlayStation 5 Digital", f"c{n}", 33000), 33000.0) for n in range(6)]
    assert sections.scan_finds(market, market)[0] == []
    assert flip.find(market, {}) == []


# 122
@pytest.mark.parametrize(("query", "good", "bad"), [
    ("macbook pro 14 m2 pro", "MacBook Pro 14 M2 Pro 16/512", "MacBook Pro 14 M2 16/512"), ("ps5 slim", "PS5 Slim", "PS5 Slim Digital"),
    ("pixel 8", "Google Pixel 8 128GB", "Google Pixel 8a"), ("quest 3", "Meta Quest 3 512GB", "Meta Quest 3S 128GB"),
    ("dji mini 2", "DJI Mini 2 Fly More", "DJI Mini 2 SE"), ("gopro hero 11", "GoPro Hero 11 Black", "GoPro Hero 11 Black Mini"),
    ("galaxy tab s9", "Samsung Galaxy Tab S9 128GB", "Samsung Galaxy Tab S9 FE")])
def test_exact_query_keeps_the_version(query, good, bad):
    assert compare.relevant(good, query, [])
    assert not compare.relevant(bad, query, [])
    assert compare.relevant(bad, bad, [])


def test_plain_console_shows_versions_but_prices_its_own():
    titles = ["Nintendo Switch"] * 3 + ["Nintendo Switch OLED"] * 5
    assert compare.relevant(titles[-1], "nintendo switch", [])
    assert editions.priced(titles, "nintendo switch") == [True] * 3 + [False] * 5
    assert all(editions.priced(titles[2:], "nintendo switch"))  # своих мало: лучше цена по всем


# 125, 123, 124, 61
@pytest.mark.parametrize(("text", "kind"), [
    ("ишламайди", "broken"), ("экрани синган", "broken"), ("Face ID ишламайди", "broken"), ("ремонт бўлган", "repaired"), ("yoqilmaydi", "broken"),
    ("zaryad olmaydi", "broken"), ("face id yoq", "broken"), ("akkumulyator 75%", "battery"), ("remont bo'lgan", "repaired"), ("Kopiya", "fake"),
    ("original emas", "fake"), ("icloud bor", "locked"), ("qulflangan", "locked"), ("қулфланган", "locked"), ("не робит", "broken"), ("не пашет", "broken"),
    ("залит водой", "broken"), ("был в воде", "broken"), ("выгорание экрана", "broken"), ("динамик хрипит", "broken"), ("сим-карты не видит", "broken"),
    ("перегревается", "broken"), ("тачскрин глючит", "broken"), ("отходит шлейф", "broken"), ("кнопка западает", "broken"), ("после ДТП", "broken"),
    ("битая", "broken"), ("перекрашен капот", "repaired"), ("двигатель стучит", "broken"), ("коробка пинается", "broken"), ("мотор надо делать", "broken"),
    ("под восстановление", "broken"), ("Акб 79", "battery"), ("Две штуки, цена за одну", "several"), ("Продаю 2 айфона", "several"),
    ("Камера не фокусируется", "broken"), ("экран выгорел", "broken"), ("есть битые пиксели", "broken"), ("на айклауде", "locked"),
    ("требует замены аккумулятора", "broken")])
def test_flags_are_noticed(text, kind):
    assert [k for k, _ in flags.find(f"iPhone 13\n{text}")] == [kind]


@pytest.mark.parametrize("text", ["После воды не был", "Состояние идеал, на запчасти не продаю", "не битая", "не бит, не крашен", "не перегревается", "без ДТП",
                                  "двигатель не стучит", "Не включался, в плёнке", "iCloud чистый", "singan joyi yo'q", "ремонт бўлмаган",
                                  "icloud bor emas", "Акб 5000", "битых пикселей нет"])
def test_flags_are_not_invented(text):
    assert flags.find(f"iPhone 13\n{text}") == ()


# 117
def test_open_network_keeps_the_settings_closed(web):
    app, _ = web
    api = server.NetworkGuard(TestClient(server.create_app(str(app.cfg_path))).app)
    near, own = TestClient(api, base_url="http://192.168.1.5:8765", client=("192.168.1.9", 1)), TestClient(api, base_url="http://192.168.1.5:8765", client=("127.0.0.1", 1))
    assert near.get("/api/sources").status_code == 200
    for path in ("/api/settings", "/api/bot/connect", "/api/autostart"):
        assert near.get(path).status_code == 403
        assert own.get(path).status_code == 200
    assert near.post("/api/restore", json={}).status_code == near.post("/api/update/install", json={}).status_code == 403
    assert near.get("/api/state").json()["proxies"] == []
    assert TestClient(api, base_url="http://evil.example").get("/api/sources").status_code == 403
