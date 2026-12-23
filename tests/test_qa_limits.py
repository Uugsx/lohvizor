from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lotvizor import analysis, match, server

from .test_server import yaml_cfg
from .test_smoke import StubFx


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setenv("TG_TOKEN", "123:abc")
    monkeypatch.setenv("TG_CHAT", "42")
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lotvizor.fx = StubFx()
    return TestClient(api)


def test_analysis_limit_is_never_negative(monkeypatch) -> None:
    """limit=-1 раньше уходил в items[:limit] и SQL LIMIT: отрицательный срез отрезал хвост списка."""
    seen: dict[str, int] = {}

    def fake_build(cfg, db, fx, direction, category, q, min_margin, min_profit, limit=60):
        seen["limit"] = limit
        return {"direction": direction, "market": {}, "items": []}

    monkeypatch.setattr(analysis, "build_analysis", fake_build)
    api = server.create_app(str(yaml_cfg(Path(tempfile.mkdtemp()))))
    r = TestClient(api).get("/api/analysis?limit=-1")
    assert r.status_code == 200
    assert seen["limit"] >= 1


def test_settings_refuse_broken_numbers(web) -> None:
    """Сбор −10 % или слово вместо числа сохранялись и ломали все расчёты."""
    bad = [{"econ": {"fees_pct": -0.1}}, {"econ": {"fees_pct": "abc"}}, {"econ": {"reserve_pct": 50}}, {"econ": {"duty": 5}},
           {"econ": {"duty": {"rf": {"rate": -1}}}}, {"econ": {"count": "fees"}}, {"match": {"price_window": [3, 1]}},
           {"match": {"price_window": "x"}}, {"match": {"max_age_days": -1}}, {"proxies": ["не прокси"]}]
    for body in bad:
        assert web.post("/api/settings", json=body).status_code == 422, body
    assert web.post("/api/settings", json={"econ": {"fees_pct": 0.05, "shipping_rub": 0, "count": []},
                                           "match": {"price_window": [0.4, 3.5]}}).status_code == 200
    assert web.get("/api/settings").json()["econ"]["fees_pct"] == 0.05


def test_no_hunting_in_retail_shops(web) -> None:
    body = {"query": "iphone 13", "gain": 1000}
    refused = web.post("/api/watch", json={**body, "sources": ["ozon", "wildberries"]})
    assert refused.status_code == 422 and "доску" in refused.json()["detail"]
    assert web.post("/api/watch", json={**body, "sources": ["ozon", "avito"]}).status_code == 200
    assert web.post("/api/watch", json={"query": "iphone 13", "sources": ["ozon"]}).status_code == 200  # слежение за ценой живо


def test_no_hunting_in_retail_shops_by_bot(bot) -> None:
    from .test_bot import say
    bot.cfg.sources = ["ozon"]
    say(bot, "/new iphone 13")
    sub = bot.db.conn.execute("SELECT * FROM subs").fetchone()
    bot.set_gain(sub["chat_id"], sub, "5000")
    assert bot.db.conn.execute("SELECT gain FROM subs").fetchone()["gain"] is None


def test_sell_price_is_the_usual_one() -> None:
    """Названия одинаковы, а первой в базе лежит дорогая: прибыль считалась по ней."""
    pool = [{"title": "iPhone 13 128GB", "price": p} for p in (47_700, 43_500, 41_000)]
    assert [c["price"] for c, _ in match.pick("iPhone 13 128GB", pool, 0.55, 1)] == [43_500]
    other = [{"title": "iPhone 13 128GB", "price": 60_000}, {"title": "iPhone 13 128GB синий чехол коробка", "price": 43_000}]
    assert match.pick("iPhone 13 128GB", other, 0.3, 1)[0][0]["price"] == 60_000  # похожесть важнее цены
    assert match.pick("iPhone 13", [], 0.55, 1) == []
