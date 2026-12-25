"""Неточности 58-143: бот, сервер, командная строка, площадки, приёмник сообщений."""
from __future__ import annotations

import errno
import json
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from feedback_server import receiver

from lohvizor import (
    advert,
    analysis,
    backup,
    cli,
    compare,
    config,
    demand,
    flip,
    fx,
    http_client,
    hunt,
    life,
    report,
    server,
    shops,
    stock,
    upgrade,
)
from lohvizor import bot as bot_mod
from lohvizor.db import MAX_AGE, Db, fresh_since
from lohvizor.i18n import english
from lohvizor.models import Listing
from lohvizor.sources import avito, common, mvideo, olx, wildberries

from .test_bot import CHAT, lot, say
from .test_issues_58 import lot as thing
from .test_server import yaml_cfg
from .test_smoke import StubFx, make_cfg


def subs(b) -> list:
    return b.db.conn.execute("SELECT * FROM subs ORDER BY id").fetchall()


def texts(b) -> list[str]:
    return [p.get("text", "") for m, p in b.tg.calls if m == "sendMessage"]


# 77, 83, 80, 78
def test_bot_keeps_one_watch_for_the_same_words(bot):
    for text in ("/new iphone 13", "/new IPHONE 13", "/new\niphone 13"):
        say(bot, text)
    assert len(subs(bot)) == 1
    say(bot, "/new iphone 13 -чехол")
    assert [s["stop"] for s in subs(bot)] == ["", "чехол"]


def test_hunt_takes_the_gain_from_the_command(bot):
    say(bot, "/hunt iphone 13 прибыль 500 тыс")
    sub = subs(bot)[0]
    assert (sub["query"], sub["price_max"], bool(sub["gain"])) == ("iphone 13", None, True)


# 84
def test_compare_needs_two_letters(bot):
    say(bot, "/compare i")
    assert "Нужны слова" in texts(bot)[-1]


# 99
def test_new_currency_is_not_a_discount(bot):
    say(bot, "/new iphone 13")
    sub = subs(bot)[0]
    bot.process(sub, "olx", [lot(1, price=3_000_000)])
    sub = subs(bot)[0]
    bot.fx.to_rub = lambda v, c: v * {"UZS": 0.01, "USD": 100.0, "RUB": 1.0}[c]
    dollars = Listing(**{**lot(1).__dict__, "price": bot.fx.to_rub(3_000_000, "UZS") / bot.fx.to_rub(1, "USD"), "currency": "USD"})
    bot.tg.calls.clear()
    assert bot.process(sub, "olx", [dollars]) == 0
    assert bot.process(sub, "olx", [lot(1, price=2_800_000)]) == 1  # вернул сумы и правда снизил


# 101
def test_digest_waits_for_the_connection(bot, monkeypatch):
    done = []
    monkeypatch.setattr(bot_mod.digest, "due", lambda *a, **k: True)
    monkeypatch.setattr(bot_mod.digest, "build", lambda *a, **k: "сводка")
    monkeypatch.setattr(bot_mod.digest, "done", lambda *a, **k: done.append(1))
    bot.tg.fail = {"ok": False}
    assert not bot.digest_tick() and not done
    bot.tg.fail = None
    assert bot.digest_tick() and done


# 102
def test_deals_say_there_are_more(bot, monkeypatch):
    row = {"title": "iPhone", "uid": "olx:1", "status": next(iter(bot_mod.DEAL_NAMES)), "profit_rub": None}
    monkeypatch.setattr(stock, "rows", lambda *a: [dict.fromkeys(("buy_rub", "price_rub", "sell_rub", "now_rub", "extra_rub", "sold_rub", "url", "source", "price", "currency", "city")) | row] * 17)
    say(bot, "/deals")
    assert any("Показал 15 из 17" in t for t in texts(bot))


# 118
def test_long_list_is_paced(bot, monkeypatch):
    paced = []
    monkeypatch.setattr(bot, "pace", lambda chat: paced.append(chat))
    for n in range(bot_mod.LIST_AT_ONCE + 1):
        say(bot, f"/new iphone 1{n}")
    bot.tg.calls.clear()
    say(bot, "/list")
    until = time.monotonic() + 5
    while len(texts(bot)) <= bot_mod.LIST_AT_ONCE and time.monotonic() < until:
        time.sleep(0.01)
    assert len(texts(bot)) == bot_mod.LIST_AT_ONCE + 1 == len(paced)


# 132
def test_seller_text_fills_every_field(bot):
    bot.db.set_meta(f"bot_text:{CHAT}", "Привет, {title} за {price}, {city}?")
    assert bot.seller_text(CHAT, "iPhone 13", "olx", "4 000 сум", "5 000 сум", "Ташкент") == "Привет, iPhone 13 за 5 000 сум, Ташкент? Отдадите за 4 000 сум?"


# 136
def test_command_for_another_bot_is_ignored(bot):
    bot.me = "lohvizor_bot"
    say(bot, "/new@SomeOtherBot iphone 13")
    assert not subs(bot) and not texts(bot)
    say(bot, "/new@Lohvizor_Bot iphone 13")
    assert len(subs(bot)) == 1


# 134
def test_price_stub_is_not_a_deal(tmp_path):
    db = Db(tmp_path / "a.sqlite3")
    market = [thing("iPhone 13 128GB", str(n), 40000.0) for n in range(8)]
    baits = [thing("iPhone 13 128GB", f"b{n}", p) for n, p in enumerate((1.0, 100.0, 11111.0))]
    pool = [(x, x.price) for x in [*market, *baits]]
    assert flip.find(pool, {}) == []
    cfg = SimpleNamespace(match={}, econ={})
    assert hunt.fitting(cfg, db, StubFx(), "olx", [*market, *baits], "iphone 13", [], 1.0, lambda item: True) == {}
    db.close()


# 60, 63, 71, 119, 62
def test_receiver_accepts_test_builds():
    for version in ("1.7.0rc1", "1.6.6.dev3", "1.6.6"):
        body = {"text": "Окно пустое", "version": version, "system": "", "lang": "ru"}
        assert receiver.parse(json.dumps(body).encode())[0]["version"] == version
    assert report.plain_version("1.7.0rc1") == "1.7.0" and report.plain_version("?") == "0.0"


def test_report_error_keeps_dates_and_hides_logins():
    text = report.clean_error("2026-12-24 10:15 socks5://ivan:secret@1.2.3.4:1080 +998 90 123 45 67", [])
    assert "2026-12-24" in text and "ivan" not in text and "secret" not in text and "123 45" not in text


def test_blank_report_is_stopped_before_sending(web, monkeypatch):
    app, client = web
    for text in ("     ", "   x", "\u200b\u200b\u200b\u200b"):
        got = client.post("/api/report/preview", json={"text": text})
        assert got.status_code == 422 and "что случилось" in got.json()["detail"][0]["msg"]
    monkeypatch.setattr(report, "RECEIVER", "https://x")
    monkeypatch.setattr(report.requests, "post", lambda *a, **k: SimpleNamespace(status_code=400))
    assert report.send(report.build("x", "", "", [], "ru", app.db.path, False), "")["why"] == "bad"


# 70
def test_second_form_keeps_the_first_draft(web, monkeypatch):
    _, client = web
    first, *_ = [client.post("/api/report/preview", json={"text": f"Проблема {n}"}).json()["draft"] for n in range(server.DRAFTS)]
    monkeypatch.setattr(report, "send", lambda body, shot: {"ok": True, "id": "1", "text": body["text"]})
    assert client.post("/api/report/send", json={"draft": first}).json()["text"] == "Проблема 0"


# 106
def test_feedback_setup_survives_a_break(monkeypatch):
    pytest.importorskip("grp")  # приёмник ставят только на Linux
    from feedback_server import setup as feedback_setup
    news = iter([OSError("нет связи"), [{"update_id": 1, "message": {"text": "чужое", "chat": {"id": 1}}}]])
    calls = []

    def ask(token, method, **kw):
        calls.append(method)
        got = next(news, urllib.error.HTTPError("", 401, "", None, None))  # type: ignore[arg-type]
        if isinstance(got, Exception):
            raise got
        return got
    monkeypatch.setattr(feedback_setup, "ask", ask)
    monkeypatch.setattr(feedback_setup, "PAUSE", 0)
    with pytest.raises(urllib.error.HTTPError):  # сбой пережит, а отказ по ключу нет
        feedback_setup.find_chat("t")
    assert calls.count("getUpdates") == 3


# 67, 92
def test_cheap_price_with_bonus():
    assert mvideo._price("+40 799 ₽") == 799 and mvideo._price("+649 12 990 ₽") == 12990 and mvideo._price("40 799 ₽") == 40799


def test_one_broken_listing_does_not_drop_the_page():
    good = {"id": 5, "url": "https://olx.uz/5", "title": "iPhone 13", "params": [{"key": "price", "value": {"value": 5, "currency": "UZS", "converted_value": None}}]}
    for broken in ({"photos": [None]}, {"params": [None, *good["params"]]}, {"location": None, "user": "x", "category": 7}, {"photos": 5}):
        assert olx.parse_offer({**good, **broken}).title == "iPhone 13"
    assert olx.parse_offer(None) is None and olx.parse_offer({**good, "params": None}) is None
    car = {**good, "params": [*good["params"], {"key": "motor_year", "value": {"key": "2020", "label": "2020"}}]}
    assert olx.parse_offer(car).raw["year"] == "2020"
    data = {"products": [None, {"id": 1, "name": "x", "sizes": [None]}, {"id": 2, "name": "Чайник", "sizes": [{"price": {"product": 100000}}], "totalQuantity": 1}]}
    assert "Чайник" in [x.title.split()[-1] for x in wildberries.parse(data)]


# 107
def test_avito_fallback_keeps_city_and_price():
    item = thing("iPhone 13", "1", 50000.0, "avito", city="Казань")
    moscow = next(n for name, n in avito.CITIES.items() if name == "москва")
    assert not avito._asked(item, {"location_id": moscow}) and avito._asked(item, {"location_id": avito.RUSSIA_ID})
    assert not avito._asked(item, {"price_max": 40000}) and avito._asked(item, {"price_max": 60000})


# 114
def test_berlin_clock():
    assert common.central_europe(datetime(2026, 7, 1, tzinfo=UTC)) == 2 and common.central_europe(datetime(2026, 12, 25, tzinfo=UTC)) == 1


# 100, 74, 75
@pytest.mark.parametrize(("text", "value"), [("12.990 ₽", 12990), ("$1,099", 1099), ("1.299,00", 1299), ("1,299.00", 1299), ("12 990,50", 12990.5), ("12.99", 12.99), (0.5, 0.5)])
def test_shop_price_text(text, value):
    assert shops._number(text) == value


def test_shop_words_take_the_price_out(tmp_path):
    db = Db(tmp_path / "a.sqlite3")
    one = shops.add_words(db, "iphone 13 до 50 тыс", None)
    assert shops.add_words(db, "IPHONE 13", 40000) == one
    assert [(r["words"], r["max_rub"]) for r in db.conn.execute("SELECT * FROM shop_words")] == [("iphone 13", 40000)]
    db.close()


def test_page_watch_ignores_letter_case(web, monkeypatch):
    app, client = web
    monkeypatch.setenv("TG_TOKEN", "1:x")
    monkeypatch.setenv("TG_CHAT", "5")
    ids = [client.post("/api/watch", json={"query": q, "sources": ["olx"]}).json() for q in ("iphone 13", "IPHONE 13")]
    assert ids[0]["id"] == ids[1]["id"] and ids[1]["existed"]


# 81
@pytest.mark.parametrize(("path", "body"), [
    ("/api/compare", '{"query":"iphone 13","sources":["olx"],"weight":NaN}'), ("/api/compare", '{"query":"iphone 13","sources":["olx"],"budget_rub":Infinity}'),
    ("/api/watch", '{"query":"iphone 13","sources":["olx"],"price_max":1e400}')])
def test_not_a_number_is_a_plain_refusal(web, path, body):
    assert web[1].post(path, content=body, headers={"Content-Type": "application/json"}).status_code == 422


# 76, 80, 87
def test_compare_reads_city_minus_and_currency(web, monkeypatch):
    app, client = web
    asked = []
    monkeypatch.setattr(server.compare, "run", lambda *a: asked.append((a[5], a[7], a[11])) or {})

    def ask(query, **kw):
        job = client.post("/api/compare", json={"query": query, "sources": ["olx"], **kw}).json()["job"]
        while (got := client.get(f"/api/job/{job}").json())["state"] == "running":
            time.sleep(0.01)
        return got["result"]
    ask("iphone 13 ташкент", city="Самарканд")
    ask("iphone 13 -чехол", stop=["копия"])
    assert asked == [("iphone 13", [], "Самарканд"), ("iphone 13", ["копия", "чехол"], "")]
    app.cfg.cur = "JPY"
    monkeypatch.setattr(app.fx, "to_rub", lambda v, c: None if c == "JPY" else v)
    assert ask("iphone 13 до 50 тыс")["price"]["cur"] == "RUB"
    assert ask("iphone 13 до 5000 йен").get("price_unknown", "JPY") == "JPY"


# 88, 90
def test_collected_listings_understand_the_price(web):
    app, client = web
    for n, price in enumerate((30000.0, 60000.0)):
        app.db.upsert_listing(thing("iPhone 13", str(n), price).to_row(), "iphone 13", price)
    got = client.get("/api/listings", params={"q": "iphone 13 до 50 тыс руб"}).json()
    assert [r["price_rub"] for r in got] == [30000] and len(client.get("/api/listings?q=iphone 13").json()) == 2


def test_cheap_compares_each_model_with_its_own_price(tmp_path):
    db = Db(tmp_path / "a.sqlite3")
    rows = [("iPhone 13 128GB", 50000)] * 5 + [("iPhone 13 128GB", 30000)] + [("Диск FIFA 24 PS5", 1800)]
    for n, (title, price) in enumerate(rows):
        db.upsert_listing(thing(title, str(n), price).to_row(), title.lower(), float(price))
    assert [i["buy"]["title"] for i in analysis.cheap_local(db, StubFx(), None, None)["items"]] == ["iPhone 13 128GB"]
    db.close()


# 135, 110
def test_settings_have_limits(web):
    _, client = web
    assert client.post("/api/settings", json={"match": {"max_age_days": 10**15}}).status_code == 422
    assert client.post("/api/settings", json={"econ": {"chudo": 1}}).status_code == 422
    assert client.post("/api/settings", json={"match": {"max_age_days": MAX_AGE}, "econ": {"shipping_rub": 5}}).status_code == 200
    assert fresh_since(10**15) >= 1


def test_full_disk_is_explained(web, monkeypatch):
    app, client = web

    def full(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(server.shutil, "copymode", full)
    got = client.post("/api/settings", json={"econ": {"shipping_rub": 5}})
    assert got.status_code == 507 and "место" in got.json()["detail"]
    assert not list(app.cfg_path.parent.glob("*.tmp"))
    assert "место" in server.plain_error(sqlite3.OperationalError("database or disk is full"))


# 143
def test_section_and_demand_can_be_stopped(web, monkeypatch):
    app, client = web
    go = threading.Event()

    def items(key, *a, **k):
        for n in range(1000):
            go.wait(5)
            yield thing("iPhone 13", str(n))
            time.sleep(0.002)
    monkeypatch.setattr(server.sections.sources, "fetch", items)
    for path, body in (("/api/section", {"source": "olx", "q": "iphone 13"}), ("/api/demand", {"source": "olx"})):
        go.clear()
        job = client.post(path, json=body).json()["job"]
        assert client.post(f"/api/job/{job}/stop", json={}).json() == {"ok": True}
        go.set()
        until = time.monotonic() + 10
        while (state := client.get(f"/api/job/{job}").json()["state"]) == "running" and time.monotonic() < until:
            time.sleep(0.01)
        assert state == "stopped"
    assert not demand._busy


def test_demand_is_busy_only_for_the_same_site(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    db = Db(cfg.db)
    monkeypatch.setattr(demand, "_busy", {"olx"})
    monkeypatch.setattr(demand.sources, "fetch", lambda *a, **k: iter(()))
    with pytest.raises(ValueError, match="уже собираю"):
        demand.gather(cfg, db, StubFx(), None, "olx")
    assert demand.gather(cfg, db, StubFx(), None, "avito")["asked"] > 1
    db.close()


# 94
def test_upgrade_leaves_a_running_program_alone(tmp_path):
    app, new = tmp_path / "app", tmp_path / "new"
    app.write_text("старая", encoding="utf-8")
    new.write_text("новая", encoding="utf-8")
    if sys.platform != "win32":
        script = upgrade.LINUX.replace("-lt 120", "-lt 0")  # две минуты в тесте не ждём
        with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"]) as busy:
            code = subprocess.run(["/bin/sh", "-c", script, "x", str(app), str(new), str(tmp_path / "old"), str(busy.pid)], timeout=20).returncode
            busy.kill()
        assert code == 1 and app.read_text(encoding="utf-8") == "старая" and not new.exists()
    assert "exit 1" in upgrade.WINDOWS


def test_upgrade_without_size_counts_megabytes(tmp_path, monkeypatch):
    class Reply:
        status_code = 200
        headers: dict[str, str] = {}
        __enter__, __exit__ = (lambda self: self), (lambda self, *a: None)
        raise_for_status = lambda self: None  # noqa: E731
        iter_content = lambda self, n: iter([b"x" * 6_000_000] * 2)  # noqa: E731
    monkeypatch.setattr(upgrade.requests, "get", lambda *a, **k: Reply())
    said: list[str] = []
    with pytest.raises(upgrade.UpgradeError):
        upgrade.download("https://x/a.dmg", "00", tmp_path, said.append)
    assert said == ["Качаю: 6 МБ", "Качаю: 12 МБ"] and "МБ" not in english(said[0])


# 98
def test_second_restore_keeps_the_first_base(tmp_path):
    db = Db(tmp_path / "a.sqlite3")
    db.set_meta("who", "исходная")
    data = backup.save(db, make_cfg(tmp_path)).read_bytes()
    for who in ("исходная", "вторая"):
        db.set_meta("who", who)
        backup.restore(db, data)
    db.close()
    kept = {sqlite3.connect(p).execute("SELECT value FROM meta WHERE key='who'").fetchone()[0] for p in tmp_path.glob("before-restore*.sqlite3")}
    assert kept == {"исходная", "вторая"}


# 104
def test_fallback_rates_come_from_settings(tmp_path):
    db = Db(tmp_path / "a.sqlite3")
    rates = fx.Fx(db, None, {"fallback_usd_uzs": 13000, "fallback_eur_uzs": 15000})
    rates._live = lambda: None
    assert (rates.rates()["uzs_per_usd"], rates.rates()["uzs_per_eur"]) == (13000, 15000)
    db.close()


# 120
@pytest.mark.parametrize(("title", "want"), [
    ("iPhone 13 128GB 100% АКБ", "iPhone 13 128GB 100% АКБ"), ("Диван 2×1.5 м", "Диван 2×1.5 м"), ("Обмен не интересует, iPhone 12", "iPhone 12"),
    ("ТОРГ УМЕСТЕН Nexia", "Nexia"), ("Новая коляска Cybex", "Новая коляска Cybex"), ("Монитор 13″ №5", "Монитор 13″ №5")])
def test_advert_title_keeps_the_meaning(title, want):
    assert advert.title(title) == want


# 95
def test_second_copy_finds_the_first(tmp_path, monkeypatch, capsys):
    path = yaml_cfg(tmp_path)
    own = config.load(path).db
    db = Db(own)
    db.set_meta("page_url", "http://127.0.0.1:9999")
    db.close()
    monkeypatch.setattr(cli, "running_state", lambda url: {"avito": 1, "db": str(own)} if url.endswith(":9999") else {})
    monkeypatch.setattr(server, "serve", lambda *a, **k: pytest.fail("вторая копия запустилась"))
    assert cli.main([str(path), "ui", "--no-browser", "--port", "8799"]) == 0
    assert "уже работает: http://127.0.0.1:9999" in capsys.readouterr().out


def test_busy_port_is_named(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "running_state", lambda url: {})
    monkeypatch.setattr(cli, "port_taken", lambda host, port: True)
    assert cli.main([str(yaml_cfg(tmp_path)), "ui", "--no-browser"]) == 1
    assert "занят другой программой" in capsys.readouterr().out


# 96, 131, 97
def test_init_creates_settings(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fx.Fx, "_live", lambda self: None)
    path = tmp_path / "new" / "config.yaml"
    assert cli.main([str(path), "init"]) == 0 and path.exists()


def test_commands_answer(tmp_path, monkeypatch, capsys):
    path = str(yaml_cfg(tmp_path))
    monkeypatch.setattr(cli, "running_state", lambda url: {})
    assert cli.main([path, "stop"]) == 0 and "не запущен" in capsys.readouterr().out
    assert cli.main([path, "once", "--search", "опечатка"]) == 2 and "Нет такого поиска: опечатка" in capsys.readouterr().out


def test_console_is_english_for_english_people(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("lohvizor.i18n.system_lang", lambda: "en")
    monkeypatch.setattr(fx.Fx, "_live", lambda self: None)
    path = str(yaml_cfg(tmp_path))
    for argv in (["init"], ["fx"], ["report"], ["stop", "--port", "1"], ["once", "--search", "x"]):
        cli.main([path, *argv])
    out = capsys.readouterr().out
    assert out and not [line for line in out.splitlines() if any("а" <= c <= "я" for c in line.lower())]
    for line in ("бот не настроен, работает только веб-радар. Настроить: lohvizor setup", "веб-радар: http://x · остановить: Ctrl+C или закрой окно",
                 "watch: 2 поиск(ов), интервал 300s, Ctrl+C остановит", "Порт 8765 занят другой программой. Укажи другой, например: --port 8766"):
        assert not any("а" <= c <= "я" for c in english(line).lower()), line


# 109, 116
@pytest.mark.parametrize("extra", ["searches: iphone", "searches: [{name: a, limit: много}]", "econ: 5", "match: {max_age_days: неделя}", "bot: {olx_interval: часто}"])
def test_wrong_types_in_settings_are_explained(tmp_path, extra, capsys):
    path = tmp_path / "config.yaml"
    path.write_text(f"db: a.sqlite3\n{extra}\n", encoding="utf-8")
    assert cli.main([str(path), "fx"]) == 1
    assert "В настройках" in capsys.readouterr().out


def test_read_only_folder_is_explained(tmp_path, monkeypatch, capsys):
    def closed(*a, **k):
        raise sqlite3.OperationalError("unable to open database file")
    monkeypatch.setattr(cli, "Db", closed)
    assert cli.main([str(yaml_cfg(tmp_path)), "fx"]) == 1
    assert "Не могу записать" in capsys.readouterr().out


# 111
def test_docs_name_every_address():
    from .conftest import ROOT
    text = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    for path in ("GET /api/flips", "GET /api/sections", "POST /api/sections/refresh", "POST /api/job/{id}/stop"):
        assert path in text


# 113, 93: границы, которые тесты раньше не замечали
def test_edges_are_pinned(bot):
    say(bot, "/new iphone 13")
    bot.process(subs(bot)[0], "olx", [lot(1, price=1_000_000)])
    sub = subs(bot)[0]
    assert bot.process(sub, "olx", [lot(1, price=1_000_000 * bot_mod.DROP + 1)]) == 0
    assert bot.process(sub, "olx", [lot(1, price=1_000_000 * bot_mod.DROP)]) == 1  # ровно 3% это уже снижение
    market = [(thing("iPhone 13", str(n), 100.0), 100.0) for n in range(5)]
    assert flip.market_sell(market) == 100 and flip.market_sell(market[:4]) is None
    assert compare.quartile([1, 2, 3, 4, 5, 6, 7, 8, 9]) == 3
    late, night = (time.mktime((2026, 12, 25, hour, 30, 0, 0, 0, -1)) for hour in (21, 22))
    bot_mod.digest.turn(bot.db, True)
    assert bot_mod.digest.due(bot.db, late) and not bot_mod.digest.due(bot.db, night)
    assert bot_mod.digest.DROP == 0.97
    assert http_client.retry_after(SimpleNamespace(headers={"Retry-After": "300"})) == 30
    assert [len(p) <= 4096 for p in bot_mod.split_text("строка\n" * 2000)] == [True] * len(bot_mod.split_text("строка\n" * 2000))
    gone = [{"born": 0, "entry": 0, "gone": (n + 1) * life.DAY, "checked": 0} for n in range(12)]
    assert life.MIN_RISK == 3 and life.pace(gone)["days"] == 6


def test_busy_image_is_tried_again(tmp_path, monkeypatch):
    answers = iter([False, True])
    monkeypatch.setattr(upgrade, "ATTACH_PAUSE", 0)
    monkeypatch.setattr(upgrade, "_ok", lambda *a: next(answers, False))
    assert upgrade._attach(tmp_path / "a.dmg", str(tmp_path)) and not upgrade._attach(tmp_path / "a.dmg", str(tmp_path))
