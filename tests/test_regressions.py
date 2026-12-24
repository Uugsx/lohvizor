"""Регрессии: прокси, лимиты, Telegram, настройки, курсы, выдача."""
from __future__ import annotations

import json
import threading
from types import SimpleNamespace

import pytest
import yaml
from fastapi.testclient import TestClient

from lohvizor import engine, normalize, server
from lohvizor.config import Search, SourceQuery
from lohvizor.db import Db
from lohvizor.econ import Deal
from lohvizor.fx import Fx
from lohvizor.http_client import Fetcher
from lohvizor.models import Listing
from lohvizor.notifier import Notifier
from lohvizor.sources import avito, olx

from .test_server import yaml_cfg
from .test_smoke import NeverNet, NoNet, StubFx, StubNotifier, make_cfg


def put(db, source, ext_id, title, rub, **kw):
    item = Listing(source=source, ext_id=ext_id, title=title, url=f"https://x/{ext_id}",
                   price=rub, currency="RUB", **kw)
    db.upsert_listing(item.to_row(), title.lower(), rub)


@pytest.fixture
def web(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    yield api.lohvizor, TestClient(api)
    api.lohvizor.db.close()


def test_proxy_reaches_request(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg.http = {"proxies": ["http://127.0.0.1:1"], "rate": {"x.test": 0}}
    seen = {}

    def get(url, **kw):
        seen.update(kw)
        return SimpleNamespace(status_code=200)
    fetcher = Fetcher(cfg)
    fetcher._local.session = SimpleNamespace(get=get)
    fetcher.get("https://x.test/")
    assert seen["proxy"] == "http://127.0.0.1:1"


def test_host_rate_covers_subdomains(tmp_path):
    cfg = make_cfg(tmp_path)
    cfg.http = {"rate": {"olx.uz": 1.0, "m.avito.ru": 3.0, "avito.ru": 2.0}}
    assert [cfg.host_rate(h) for h in ("www.olx.uz", "m.avito.ru", "www.avito.ru", "notolx.uz")] \
        == [1.0, 3.0, 2.0, 1.5]


def test_telegram_fallback_has_chat_id(monkeypatch):
    calls = []
    n = Notifier("t", "42")
    monkeypatch.setattr(n, "_post", lambda method, payload: calls.append((method, payload)) or {"ok": True})
    lot = {"title": "a", "url": "u", "source": "olx", "images": []}
    assert n.send_pair({"id": 1, "score": 0.9}, lot, lot, Deal(1, 2, 0, 0, 0, 0, 1, 1), "s")
    assert calls[0][0] == "sendMessage"
    assert calls[0][1]["chat_id"] == "42"


def test_unknown_callback_is_acknowledged(monkeypatch):
    offsets = []

    def post(method, payload):
        if "offset" in payload:
            offsets.append(payload["offset"])
        elif method == "getUpdates":
            return {"result": [{"update_id": 7, "callback_query": {"id": "1", "data": "junk"}}]}
        return {}
    n = Notifier("t", "42", db=object())
    monkeypatch.setattr(n, "_post", post)
    assert n.poll_callbacks() == 0
    assert offsets == [8]


def test_fx_pauses_after_failure_and_force_keeps_cache(tmp_path):
    db = Db(tmp_path / "db.sqlite3")
    calls = []

    def fail(*a, **k):
        calls.append(1)
        raise RuntimeError("no net")
    fx = Fx(db, SimpleNamespace(get_json=fail), {})
    for _ in range(5):
        fx.to_rub(100, "UZS")
    assert len(calls) == 1

    Fx(db, NoNet(), {}).rates()
    assert Fx(db, NeverNet(), {}).rates(force=True)["uzs_per_rub"] == 145.0


def test_direct_channel_uses_target_query():
    seen = []

    def fail(url, params=None, headers=None):
        seen.append(params["query"])
        raise RuntimeError("403")

    def get(url, params=None, headers=None):
        seen.append(params["q"])
        return SimpleNamespace(text="")
    search = Search(name="t", query="общий", avito=SourceQuery(extra={"query": "iphone 13 128"}))
    list(avito.fetch_direct(SimpleNamespace(get_json=fail, get=get), search))
    assert seen == ["iphone 13 128"] * 3


def test_olx_photo_link_template():
    photo = {"link": "https://cdn/x/image;s={width}x{height}"}
    assert olx.photo_url(photo) == "https://cdn/x/image;s=800x800"


def test_olx_pagination():
    def get_json(url, params, headers):
        off = params["offset"]
        return {"metadata": {"total_elements": 500}, "data": [
            {"id": i, "url": "u", "title": "t",
             "params": [{"key": "price", "value": {"value": 1, "currency": "UZS"}}]}
            for i in range(off, off + params["limit"])]}
    items = list(olx.fetch(SimpleNamespace(get_json=get_json), Search(name="t", query="q", limit=120)))
    assert len({i.ext_id for i in items}) == 120


def test_both_directions_fetch_each_source_once(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    calls = []
    monkeypatch.setattr(olx, "fetch", lambda f, s: calls.append("olx") or iter(()))
    monkeypatch.setattr(avito, "fetch", lambda f, s, **k: calls.append("avito") or iter(()))
    engine.run_search(cfg, Db(cfg.db), None, StubFx(), StubNotifier(), Search(name="t", query="q"))
    assert calls == ["olx", "avito"]


def test_db_threads_do_not_share_transactions(tmp_path):
    db = Db(tmp_path / "db.sqlite3")
    db.conn.execute("INSERT INTO meta VALUES ('k', 'v')")  # без commit
    seen = []
    t = threading.Thread(target=lambda: seen.append(
        db.conn.execute("SELECT COUNT(*) c FROM meta").fetchone()["c"]))
    t.start()
    t.join()
    assert seen == [0]
    db.close()


def test_settings_keep_unlisted_keys(web):
    app, client = web
    app.save_yaml({"econ": {**app.cfg.econ, "min_profit_rub": 4000}})
    client.post("/api/settings", json={"econ": {"shipping_rub": 900, "duty": {"rf": {"rate": 0.2}}}})
    econ = yaml.safe_load(app.cfg_path.read_text(encoding="utf-8"))["econ"]
    assert econ["min_profit_rub"] == 4000
    assert econ["shipping_rub"] == 900
    assert econ["duty"]["rf"] == {"free_limit_eur": 200, "rate": 0.2}


def test_analysis_rejects_other_variant(web):
    app, client = web
    put(app.db, "olx", "1", "iPhone 13 128GB", 20000.0)
    put(app.db, "avito", "2", "iPhone 13 Pro 128GB", 55000.0)
    res = client.get("/api/analysis?min_margin=-9&min_profit=-999999").json()
    assert res["items"] == []  # пары нет: прибыль не выдумываем
    assert (res["live"], res["total_profit"], res["best_margin"]) == (0, 0, 0)


def test_analysis_query_filters_avito_buys(web):
    app, client = web
    put(app.db, "avito", "1", "iPhone 13 128GB", 20000.0)
    put(app.db, "avito", "2", "Dyson Airwrap", 20000.0)
    put(app.db, "olx", "3", "Dyson Airwrap", 30000.0)
    put(app.db, "olx", "4", "iPhone 13 128GB", 30000.0)
    res = client.get("/api/analysis?direction=avito2olx&q=dyson&min_margin=-9&min_profit=-999999").json()
    assert [i["buy"]["uid"] for i in res["items"]] == ["avito:2"]
    assert client.get("/api/analysis?direction=x").status_code == 422


def test_median_uses_whole_market(web):
    app, client = web
    for i in range(1, 502):
        put(app.db, "olx", str(i), "лот", float(i))
    assert client.get("/api/cheap").json()["market"]["median_rub"] == 251


def test_csv_escapes_formula(web):
    app, client = web
    put(app.db, "olx", "1", "=HYPERLINK(1)", 20000.0)
    put(app.db, "avito", "2", "=HYPERLINK(1)", 30000.0)
    text = client.get("/api/export.csv?min_margin=-9&min_profit=-999999").text
    assert "'=HYPERLINK" in text
    assert text.splitlines()[1].endswith(";30000.0 RUB")  # цена продажи, а не слово «живая»


def test_scan_without_avito(web, monkeypatch):
    app, _ = web
    monkeypatch.setattr(olx, "fetch", lambda f, s: iter(()))
    monkeypatch.setattr(app, "pull_avito", lambda *a: pytest.fail("Avito не просили"))
    res = app.scan(None, None, "q", 4, 1, server.Job("scan"), with_avito=False)
    assert json.dumps(res) == '{"stored": 0, "avito": {}}'


@pytest.mark.parametrize(("condition", "title", "kind"), [
    ("new", "", "new"), ("used", "", "used"), ("Б/у", "", "used"), ("used_like_new", "", "used"),
    ("", "iPhone 13 новый, запечатан", "new"), ("", "iPhone 13 как новый", "used"), ("", "не новый айфон", "used"),
    ("", "iPhone 13 б/у", "used"), ("", "iPhone 13 128", ""), ("Gebraucht", "Neu verpackt", "used"),
    ("Новое", "", "new"), ("", "iPhone 13 Новосибирск", ""), ("", "Galaxy S21 после обновления", ""),
    ("", "iPhone 13 renewed", "used"), ("", "Galaxy S21 neuwertig", "used"), ("Wie neu", "", "used"),
    ("", "Like new iPhone 14", "used"), ("", "ПС5 НОВАЯ", "new"), ("", "Камера 中古", "used"),
])
def test_condition_kind(condition, title, kind):
    """Фильтр «новое / б/у» на странице держится на этом разборе."""
    assert normalize.condition_kind(condition, title) == kind


def test_listing_card_has_condition(web):
    app, client = web
    put(app.db, "olx", "7", "PlayStation 5 новая в упаковке", 30000.0)
    assert client.get("/api/listing/olx:7").json()["cond"] == "new"


def test_saved_shows_photo_and_price_drop(web):
    app, client = web
    put(app.db, "olx", "8", "iPhone 13", 50000.0, images=["https://x/8.jpg"])
    put(app.db, "olx", "8", "iPhone 13", 45000.0, images=["https://x/8.jpg"])
    client.post("/api/listing/olx:8/status", json={"status": "work"})
    deal = client.get("/api/deals").json()[0]
    assert deal["images"] == ["https://x/8.jpg"]
    assert (deal["first_price"], deal["price"]) == (50000.0, 45000.0)
