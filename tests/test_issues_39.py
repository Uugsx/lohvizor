"""Неточности 39-57 (третий заход: бот, CLI и API). Пункты про страницу проверяет tests/ui/smoke.mjs, функция issues()."""
from __future__ import annotations

import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from lohvizor import analysis, backup, cities, cli, engine, flags, server
from lohvizor.bot import MAX_TEMPLATE, parse_price, sub_text, whole_words
from lohvizor.config import ConfigError, load
from lohvizor.i18n import english, tr

from .test_bot import CHAT, say
from .test_regressions import put
from .test_server import yaml_cfg
from .test_smoke import StubFx


@pytest.fixture
def web(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    yield api.lohvizor, TestClient(api)
    api.lohvizor.db.close()


def only_sub(b) -> sqlite3.Row:
    return b.db.conn.execute("SELECT * FROM subs ORDER BY id DESC").fetchone()


def answer(b, field: str, text: str) -> sqlite3.Row:
    b.ask(CHAT, field, str(only_sub(b)["id"]), "?")
    say(b, text)
    return only_sub(b)


def said(b) -> str:
    return "\n".join(str(p.get("text")) for m, p in b.tg.calls if m == "sendMessage")


# 43
def test_price_button_keeps_the_currency(bot):
    say(bot, "/new iphone 13 до 5 млн сум")
    row = answer(bot, "price", "от 10 до 5 млн")
    assert (row["price_min"], row["price_max"], row["price_cur"]) == (10, 5e6, "UZS")
    assert answer(bot, "price", "до 100$")["price_cur"] == "USD"  # названная валюта важнее
    assert answer(bot, "query", "iphone 14 до 200")["price_cur"] == "USD"


@pytest.mark.parametrize(("text", "want"), [("от 10 до 5 млн", (10, 5e6)), ("5-12 млн", (5e6, 12e6)), ("от 3 до 5 млн", (3e6, 5e6)),
                                        ("5 млн - 12", (5e6, 12e6)), ("500 000 - 1 млн", (5e5, 1e6))])
def test_multiplier_is_shared_only_when_it_fits(text, want):
    assert parse_price(text)[:2] == want


# 44
@pytest.mark.parametrize(("title", "about"), [("iPhone 13 icloud", ""), ("iPhone 13 128GB", "Заблокирован, icloud"), ("iPhone 13 разбит экран", "")])
def test_locked_and_broken_are_not_deals(web, title, about):
    app, _ = web
    put(app.db, "olx", "bad", title, 13000.0, description=about)
    put(app.db, "olx", "good", "iPhone 13 128GB", 20000.0)
    put(app.db, "avito", "locked", "iPhone 13 128GB icloud lock", 45000.0)
    put(app.db, "avito", "ok", "iPhone 13 128GB", 40000.0)
    items = analysis.build_analysis(app.cfg, app.db, app.fx, "olx2avito", None, "iphone 13", 0, 0)["items"]
    assert [i["buy"]["uid"] for i in items] == ["olx:good"]
    assert {i["sell"]["uid"] for i in items} == {"avito:ok"}
    assert "olx:bad" not in {i["buy"]["uid"] for i in analysis.cheap_local(app.db, app.fx, None, "iphone 13")["items"]}
    sell = engine.best_deal(app.cfg, app.db, app.fx, "iPhone 13 128GB", 20000.0, "RUB", "olx")
    assert sell and sell[1]["uid"] == "avito:ok"


def test_icloud_in_the_title():
    assert flags.bad("iPhone 13 icloud", "") and flags.bad("Айфон 12 айклауд", "")
    assert not any(flags.bad(t, "") for t in ("iPhone 13 icloud чистый", "iPhone 13 128GB iCloud свободен", "Подписка iCloud 50 ГБ", "iPhone 13"))


# 46
def test_similarity_is_not_a_percent(web):
    _, client = web
    for bad in (5, 0):
        got = client.post("/api/settings", json={"match": {"min_score": bad}})
        assert got.status_code == 422 and "порог схожести" in got.json()["detail"] and "процент" not in got.json()["detail"]
    assert client.post("/api/settings", json={"match": {"min_score": 0.6, "price_window": [0, 3]}}).status_code == 200
    assert client.get("/api/settings").json()["match"]["price_window"] == [0, 3]


# 48
def test_broken_config_is_explained(tmp_path, capsys):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("db: a.sqlite3\nsources: [olx, avito\nhome: UZ\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="строке 2"):
        load(cfg)
    assert cli.main([str(cfg), "init"]) == 1
    out = capsys.readouterr()
    assert "Traceback" not in out.out + out.err
    cfg.write_text("просто текст", encoding="utf-8")
    with pytest.raises(ConfigError):
        load(cfg)


@pytest.mark.parametrize("port", ["99999", "0", "-1", "abc"])
def test_wrong_port_is_explained(tmp_path, capsys, port):
    with pytest.raises(SystemExit):
        cli.main([str(yaml_cfg(tmp_path)), "ui", f"--port={port}"])
    assert tr("порт это число от 1 до 65535") in capsys.readouterr().err


# 49
@pytest.mark.parametrize(("path", "body", "want"), [
    ("/api/stock", {"name": "a", "buy_rub": 5}, "Название: нужно хотя бы знаков: 2"),
    ("/api/stock", {"name": "Лампа", "buy_rub": 0}, "Цена покупки: число должно быть больше 0"),
    ("/api/stock", {"name": "Лампа"}, "Цена покупки: нужно заполнить"),
    ("/api/stock", {"name": "Лампа", "buy_rub": "x"}, "Цена покупки: нужно число"),
    ("/api/settings", {"routes": [{"name": "Карго", "from": "UZ", "to": "RU", "fixed": -1}]}, "За посылку: число не должно быть меньше 0"),
    ("/api/settings", {"routes": [{"name": "Карго", "from": "UZ", "to": "RU", "percent": 9}]}, "% от цены: число не должно быть больше 500"),
    ("/api/shops", {"url": "ab"}, "Ссылка: нужно хотя бы знаков: 8"),
    ("/api/bot/connect", {"token": "abc"}, "Это не похоже на токен. Нужен вид 123456:ABC…"),
])
def test_errors_are_in_russian(web, path, body, want):
    got = web[1].post(path, json=body)
    assert got.status_code == 422 and [e["msg"] for e in got.json()["detail"]] == [want]
    assert not re.search("[а-яё]", english(want), re.I)


# 50
def test_stop_words_without_blanks(bot):
    say(bot, "/new iphone 13")
    assert answer(bot, "stop", "pro, , max,")["stop"] == "pro, max"


def test_district_and_unknown_city(bot):
    say(bot, "/new iphone 13")
    row = answer(bot, "city", "Юнусабад")
    assert row["city"] == "ташкент" and "это район" in said(bot)
    assert "город не фильтруется" in sub_text(row) and "Avito" in sub_text(row)
    assert answer(bot, "city", "Ташкентт")["city"] == "Ташкентт" and "не знаком" in said(bot)
    bot.tg.calls.clear()
    assert answer(bot, "city", "Москва, Йошкар-Ола, Київ")["city"] and "не знаком" not in said(bot)
    assert not cities.known("Ташкентт") and cities.known("г. Казань") and not cities.district("Казань")


def test_long_template_is_not_cut_silently(bot):
    say(bot, "/text")
    say(bot, "а" * (MAX_TEMPLATE + 20))
    assert not bot.db.get_meta(f"bot_text:{CHAT}") and "200" in said(bot)
    say(bot, "Ещё продаёшь {title}?")
    assert bot.db.get_meta(f"bot_text:{CHAT}") == "Ещё продаёшь {title}?"


def test_long_query_keeps_whole_words(bot):
    long = "iphone " + "аккумулятор " * 12
    say(bot, "/new " + long)
    query = only_sub(bot)["query"]
    assert len(query) <= 100 and set(query.split()) == {"iphone", "аккумулятор"} and "только начало" in said(bot)
    assert whole_words("iphone 13") == "iphone 13"


# 51
@pytest.mark.parametrize(("routes", "want"), [
    ([{"name": "Карго", "from": "UZ", "to": "UZ"}], "совпадают"),
    ([{"name": "Карго", "from": "UZ", "to": "RU"}, {"name": "карго ", "from": "RU", "to": "UZ"}], "уже есть"),
    ([{"name": "Карго", "from": "UZ", "to": "RU", "percent": 1.5}], "больше 100"),
])
def test_wrong_routes_are_not_saved(web, routes, want):
    app, client = web
    got = client.post("/api/settings", json={"routes": routes})
    assert got.status_code == 422 and want in got.json()["detail"] and not app.cfg.routes
    assert client.post("/api/settings", json={"routes": [{"name": "Любой", "from": "*", "to": "*"}]}).status_code == 200


# 52
@pytest.mark.parametrize("pages", [-1, 0, 1000])
def test_scan_pages_are_limited(web, pages):
    app, client = web
    got = client.post("/api/scan", json={"query": "iphone", "sources": ["olx"], "pages": pages})
    assert got.status_code == 422 and "Страниц" in got.json()["detail"][0]["msg"] and not app.jobs


# 55
def test_watch_interval_is_a_minute(tmp_path, monkeypatch, capsys):
    waits = []

    def sleep(sec):
        waits.append(sec)
        raise KeyboardInterrupt
    monkeypatch.setattr(cli.time, "sleep", sleep)
    monkeypatch.setattr(cli, "run_search", lambda *a: {"fetched": 0, "pairs": 0, "notified": 0, "errors": []})
    monkeypatch.setattr(cli.Notifier, "poll_callbacks", lambda self: None)
    cli.main([str(yaml_cfg(tmp_path)), "watch", "--interval", "10"])
    assert waits == [60]


def test_help_has_no_english_leftovers(monkeypatch):
    monkeypatch.setattr(cli, "tr", lambda text: text)
    text = cli.build_parser().format_help()
    assert "показать эту справку" in text and "show this help" not in text and "show program" not in text and "positional" not in text


# 57
def test_backup_is_checked_before_asking(web, tmp_path):
    app, client = web
    put(app.db, "olx", "1", "iPhone 13", 100.0)
    head = {"Content-Type": "application/zip", "X-Lohvizor": "1"}
    assert client.post("/api/restore?check=1", content=b"not a zip", headers=head).status_code == 422
    copy = backup.save(app.db, app.cfg, tmp_path).read_bytes()
    put(app.db, "olx", "2", "iPhone 14", 100.0)
    assert client.post("/api/restore?check=1", content=copy, headers=head).json() == {"ok": True}
    assert app.db.counts()["listings"] == 2 and not app.db.path.with_name("before-restore.sqlite3").exists()
    assert client.post("/api/restore", content=copy, headers=head).json() == {"count": 1}
