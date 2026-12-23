"""Спрос: что уходит быстро, почём и на чём есть заработок."""
import time

import pytest

from lohvizor import demand, sources
from lohvizor.config import load
from lohvizor.db import Db
from lohvizor.models import Listing

from .test_smoke import StubFx

DAY = 86400
CFG = load("config.example.yaml")


@pytest.fixture
def db(tmp_path):
    base = Db(tmp_path / "x.sqlite3")
    yield base
    base.close()


def lot(n, title="iPhone 13 128GB", price=40000, age=1, source="avito"):
    return Listing(source=source, ext_id=f"{title}{n}", title=title, url=f"https://a.ru/{n}", price=price, currency="RUB", city="Москва",
                   seller=f"s{n}", published_at=str(int((time.time() - age * DAY) * 1000)))


def fill(monkeypatch, lots):
    monkeypatch.setattr(sources, "fetch", lambda *a, **k: iter(lots))


def collect(db, key="avito"):
    return demand.gather(CFG, db, StubFx(), None, key)


def sell(db, title, days, n=8):
    now = int(time.time())
    for i in range(n):
        db.execute("INSERT INTO life (uid, source, title, born, entry, checked, gone) VALUES (?,?,?,?,?,?,?)",
                   (f"avito:gone{title}{i}", "avito", title, now - days * DAY, now - days * DAY, now, now))


def test_fast_model_goes_first_with_its_profit(db, monkeypatch):
    fill(monkeypatch, [lot(n) for n in range(12)] + [lot(99, price=26000)] + [lot(n, "PlayStation 5", 45000) for n in range(12)])
    collect(db)
    sell(db, "iPhone 13 128GB", 3)
    sell(db, "PlayStation 5", 25)
    first, second = demand.board(CFG, db, "avito")["rows"]
    assert (first["name"], first["mood"], first["pace"]["days"], first["sold"]) == ("iPhone 13", "fast", 3, 8)
    assert first["best"]["lot"]["price_rub"] == 26000 and first["best"]["deal"]["profit_rub"] > 0
    assert (second["name"], second["mood"], second["best"]) == ("PlayStation 5", "slow", None)


def test_speed_is_not_invented(db, monkeypatch):
    fill(monkeypatch, [lot(n) for n in range(12)])
    collect(db)
    row = demand.board(CFG, db, "avito")["rows"][0]
    assert row["pace"] is None and row["mood"] == "" and row["sold"] == 0


def test_series_s_and_x_are_apart(db, monkeypatch):
    fill(monkeypatch, [lot(n, "Xbox Series S", 20000) for n in range(6)] + [lot(n, "Xbox Series X", 45000) for n in range(6)])
    monkeypatch.setattr(demand.compare, "relevant", lambda *a: True)
    collect(db)
    assert sorted(r["median_rub"] for r in demand.board(CFG, db, "avito")["rows"]) == [20000, 45000]


def test_closed_site_is_left_alone(db, monkeypatch):
    calls = []

    def closed(*a, **k):
        calls.append(1)
        raise RuntimeError("закрыто")
    monkeypatch.setattr(sources, "fetch", closed)
    with pytest.raises(ValueError, match="не отвечает"):
        collect(db)
    assert len(calls) == demand.FAILS
    fill(monkeypatch, [lot(1)])
    assert collect(db)["got"]  # замок отпущен


def test_daily_collection_is_off_until_asked(db):
    assert not demand.board(CFG, db, "olx")["auto"]
    demand.turn(db, "olx", True)
    assert demand.board(CFG, db, "olx")["auto"] and not demand.board(CFG, db, "avito")["auto"]
    demand.turn(db, "olx", False)
    assert not demand.board(CFG, db, "olx")["auto"]
