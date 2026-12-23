"""Склад, скорость продажи, торг, ремонт и состояние площадок."""
import time
from types import SimpleNamespace

import pytest

from lohvizor import compare, flip, life, sites, sources, stock
from lohvizor.config import load
from lohvizor.db import Db
from lohvizor.normalize import norm_text
from lohvizor.sources import olx

from . import test_watch_input
from .test_flip import lot, market
from .test_server import yaml_cfg
from .test_smoke import StubFx

DAY = 86400
web = test_watch_input.web  # страница с подключённым ботом


@pytest.fixture
def db(tmp_path):
    d = Db(tmp_path / "x.sqlite3")
    yield d
    d.close()


def put(db, item, price):
    db.upsert_listing({**item.to_row(), "price": price, "currency": "RUB"}, norm_text(item.title), price)


def test_profit_counts_everything_spent(db):
    put(db, lot(1), 100)
    db.set_deal("olx:1", "bought", buy_rub=100)
    db.set_deal("olx:1", "bought", extra_rub=20)
    db.set_deal("own:a", "bought", buy_rub=50, name="Лампа")
    s = stock.summary(stock.rows(db, 14))
    assert (s["count"], s["invested_rub"], s["earned_rub"]) == (2, 170, 0)
    db.set_deal("olx:1", "sold", sell_rub=180)
    s = stock.summary(stock.rows(db, 14))
    assert (s["count"], s["sold"], s["earned_rub"], s["month_rub"]) == (1, 1, 60, 60)
    assert {r["title"] for r in stock.rows(db, 14)} == {"iPhone 13 128", "Лампа"}


def test_stale_and_current_price(db):
    put(db, lot(1), 80)
    for item, rub in market(100):
        put(db, item, rub)
    db.set_deal("olx:1", "bought", buy_rub=80)
    db.execute("UPDATE deals SET bought_at=?", (int(time.time()) - 30 * DAY,))
    row = stock.rows(db, 14)[0]
    assert (row["days"], row["stale"], row["now_rub"]) == (30, True, 100)


def test_offer_leaves_profit():
    assert flip.offer(100, 200) == {"start_rub": 93, "top_rub": 100}  # выгодно и за полную цену
    assert flip.offer(100, 103.5) == {"start_rub": 84, "top_rub": 90}


def test_repairs_only_fixable():
    items = [(lot(1, description="Разбит экран"), 40), (lot(2, description="Разбит экран, заблокирован"), 40),
             (lot(3), 40), (lot(4, description="На запчасти"), 5), (lot(5, description="Не включается"), 90)]
    assert [x.ext_id for x, _ in flip.repairs(items, market(100))] == ["1"]


def seen(age, gone, start=0.0):
    now = int(time.time())
    born = now - 100 * DAY
    return {"born": born, "entry": born + int(start * DAY), "checked": born + int(age * DAY), "gone": born + int(age * DAY) if gone else None}


def test_pace():
    assert life.pace([seen(d, True) for d in (1, 2, 3, 4, 5)])["days"] == 3
    # висящие тоже считаются: половина ещё на месте, срок длиннее
    mixed = [seen(d, True) for d in (1, 2, 3, 4, 5)] + [seen(20, False)] * 6
    assert life.pace(mixed) == {"over": 20, "gone": 5, "seen": 11}
    assert life.pace([seen(1, True)] * 3) is None
    # через месяц объявление снимает сама площадка: это не продажа
    assert life.pace([seen(30, True)] * 12) == {"over": 30, "gone": 0, "seen": 12}


def test_check_marks_gone_and_survives_no_connection(db, monkeypatch):
    for n in (1, 2, 3):
        put(db, lot(n), 100)
    db.execute("UPDATE listings SET first_seen=?", (int(time.time()) - 3 * DAY,))
    monkeypatch.setattr(olx, "alive", lambda f, ext_id, site: None)
    assert life.check(db, None) == 0
    assert db.conn.execute("SELECT COUNT(*) FROM life").fetchone()[0] == 0
    monkeypatch.setattr(olx, "alive", lambda f, ext_id, site: ext_id != "2")
    assert life.check(db, None) == 1
    assert [r["uid"] for r in db.conn.execute("SELECT uid FROM life WHERE gone IS NOT NULL")] == ["olx:2"]
    assert db.get_listing("olx:2")["last_seen"] == 0
    assert life.check(db, None) == 0  # сегодня уже проверяли


def test_silent_site_shows_collected_before(tmp_path, db, monkeypatch):
    for item, rub in market(100):
        put(db, item, rub)

    def fetch(*a, **kw):
        raise RuntimeError("нет связи")
    monkeypatch.setattr(sources, "fetch", fetch)
    row = compare.run(load(yaml_cfg(tmp_path)), db, StubFx(), None, None, "iphone 13", ["olx"])["markets"][0]
    assert (row["error"], row["count"], bool(row["old_at"])) == ("нет связи", 6, True)
    assert db.get_listing("olx:100")["price"] == 100  # сохранённое не затёрлось
    state = {s["source"]: s for s in sites.state(db)}
    assert (state["olx"]["state"], state["avito"]["state"]) == ("bad", "unknown")


def test_refusal_is_not_silence(db):
    sites.note(db, "vinted_uk", 0, "GET https://www.vinted.co.uk/ failed: www.vinted.co.uk blocked 403")
    sites.note(db, "tayara", 0, "Connection reset by peer")
    sites.note(db, "avito", 0, "www.avito.ru blocked 403")
    state = {s["source"]: s["state"] for s in sites.state(db)}
    assert (state["vinted_uk"], state["tayara"], state["avito"]) == ("closed", "bad", "bad")


def test_captcha_page_is_a_refusal():
    page = SimpleNamespace(text="<html><title>ShieldSquare Captcha</title></html>")
    fetcher = SimpleNamespace(get=lambda *a, **k: page)
    with pytest.raises(RuntimeError, match="captcha"):
        list(sources.fetch("njuskalo", fetcher, sources.simple_search("njuskalo", "iphone", 5)))
    assert sites.closed("njuskalo", "Njuškalo: captcha")


def test_stock_and_sites_api(web, monkeypatch):
    uid = web.post("/api/stock", json={"name": "Лампа", "buy_rub": 100}).json()["uid"]
    assert web.post(f"/api/listing/{uid}/status", json={"status": "bought", "extra_rub": 30}).status_code == 200
    assert web.post(f"/api/listing/{uid}/status", json={"status": "sold", "price_rub": 200}).status_code == 200
    d = web.get("/api/stock").json()
    assert (d["summary"]["earned_rub"], d["items"][0]["title"]) == (70, "Лампа")
    assert web.post("/api/stock", json={"name": "Л", "buy_rub": 0}).status_code == 422
    assert web.post("/api/section", json={"source": "avito"}).status_code == 422
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter([lot(1)] if key == "olx" else []))
    db = web.app.lohvizor.db
    for key in ("olx", "avito", "kijiji"):
        put(db, lot(7, source=key), 100)
    assert {r["source"] for r in web.get("/api/listings?source=olx,avito").json()} == {"olx", "avito"}
    rows = {s["source"]: s["state"] for s in sites.check(db, None, None, "relay", ["olx", "avito"], lambda t: None)}
    assert (rows["olx"], rows["avito"]) == ("ok", "empty")
