"""Разделы любого OLX и перепродажа внутри одной площадки."""
import json
import time

import pytest
from fastapi.testclient import TestClient

from lohvizor import catalog, sections, server
from lohvizor.models import Listing

from .test_server import yaml_cfg
from .test_smoke import StubFx


def _cat(cid, name, path, level, parent):
    return {"id": cid, "name": name, "path": path, "level": level, "parentId": parent, "displayOrder": cid}


LIST = [_cat(2, "Telefony", "e/telefony", 2, 1), _cat(1, "Elektronika", "e", 1, 0), _cat(3, "iPhone", "e/telefony/iphone", 3, 2)]


def _html(cats):
    return "<script>window.__PRERENDERED_STATE__= " + json.dumps(json.dumps({"categories": {"list": cats}})) + ";</script>"


def test_two_levels_from_page_state():
    for cats in (LIST, {str(c["id"]): c for c in LIST}):
        assert catalog.parse_state(_html(cats)) == [
            {"id": 1, "name": "Elektronika", "slug": "e", "parent": None},
            {"id": 2, "name": "Telefony", "slug": "e/telefony", "parent": "e"}]


@pytest.mark.parametrize("html", ["", "<html>", '__PRERENDERED_STATE__= "{}"', '__PRERENDERED_STATE__= "[1"'])
def test_changed_page_gives_empty_list(html):
    assert catalog.parse_state(html) == []


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "Fx", lambda *a, **k: StubFx())
    api = server.create_app(str(yaml_cfg(tmp_path)))
    yield api.lohvizor, TestClient(api)
    api.lohvizor.db.close()


def _job(client, reply):
    for _ in range(100):
        j = client.get(f"/api/job/{reply.json()['job']}").json()
        if j["state"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("задание не закончилось")


def _lots(key, city="Warszawa"):
    prices = {"a": 70, "k": 60, **{f"b{n}": 100 for n in range(6)}}
    titles = {"k": "Kupię, куплю iPhone 13 128"}
    return [Listing(source=key, ext_id=i, title=titles.get(i, "iPhone 13 128"), url=f"https://x/{i}", price=p, currency="RUB",
                    city=city, seller=i) for i, p in prices.items()]


def test_section_of_other_olx(web, monkeypatch):
    app, client = web
    asked = {}

    def fetch(key, fetcher, search, **kw):
        asked.update(key=key, category=search.sources[key].category_id, limit=search.limit)
        return iter(_lots(key))
    monkeypatch.setattr(server.sections.sources, "fetch", fetch)
    monkeypatch.setattr(server.catalog, "read", lambda f, site: catalog.parse_state(_html(LIST)))
    assert client.get("/api/sections?source=olx_pl").json()["tree"] == []
    assert _job(client, client.post("/api/sections/refresh?source=olx_pl", json={}))["state"] == "done"
    tree = client.get("/api/sections?source=olx_pl").json()["tree"]
    assert [c["name"] for c in tree[0]["children"]] == ["Telefony"]
    j = _job(client, client.post("/api/section", json={"source": "olx_pl", "category_id": 2, "pages": 2}))
    assert asked == {"key": "olx_pl", "category": 2, "limit": 80}
    found = j["result"]["flips"]
    assert [(x["lot"]["ext_id"], x["deal"]["profit_rub"]) for x in found] == [("a", 30)]
    assert j["result"]["count"] == 7  # «куплю» не считается


def test_short_answer_keeps_old_sections(web):
    conn = web[0].db.conn
    rows = [{"id": n, "name": str(n), "slug": str(n), "parent": None} for n in range(10)]
    sections.store(conn, "olx_kz", rows)
    with pytest.raises(ValueError, match="прежний"):
        sections.store(conn, "olx_kz", rows[:3])
    assert len(sections.load(conn, "olx_kz")["rows"]) == 10


def test_resale_inside_one_site(web):
    app, client = web
    for lot in _lots("avito", "Москва"):
        app.db.upsert_listing(lot.to_row(), lot.title.lower(), lot.price)
    d = client.get("/api/flips?source=avito").json()
    assert [x["lot"]["ext_id"] for x in d["flips"]] == ["a"]
    assert client.get("/api/flips?source=avito&q=playstation").json()["count"] == 0
    assert client.get("/api/flips?source=nope").status_code == 422


def test_fresh_listings_are_really_fresh():
    now, day = 1_800_000_000.0, 86400

    def lot(name, days):
        when = "" if days is None else str(int((now - days * day) * 1000))
        return Listing(source="olx", ext_id=name, title=name, url="u", published_at=when), 1.0
    ids = lambda items: [x.ext_id for x, _ in items]  # noqa: E731
    got, fresh = sections.newest([lot("поднятое", 115), lot("вчера", 1), lot("без даты", None), lot("сейчас", 0)], now)
    assert ids(got) == ["сейчас", "вчера", "без даты"] and fresh
    got, fresh = sections.newest([lot("старое", 115), lot("новее", 14)], now)
    assert ids(got) == ["новее", "старое"] and not fresh


def test_collected_resale_keeps_to_the_city(web):
    app, client = web
    for lot in _lots("olx", "Ташкент"):
        if lot.ext_id == "a":  # дёшево, но в другом городе
            lot.city = "Самарканд"
        app.db.upsert_listing(lot.to_row(), lot.title.lower(), lot.price)

    def found(**params):
        return [x["lot"]["ext_id"] for x in client.get("/api/flips", params={"source": "olx", **params}).json()["flips"]]
    for q in ({}, {"q": "iphone 13"}):
        assert found(**q) == ["a"]
        assert found(city="Ташкент", **q) == []
        assert found(city="Самарканд", **q) == ["a"]  # цену взяли по всей стране, в городе он один


def test_resale_of_item_without_model_number(web):
    app, client = web
    for lot in _lots("avito", "Москва"):
        lot.title = lot.title.replace("iPhone 13 128", "Фен Dyson Supersonic")
        app.db.upsert_listing(lot.to_row(), lot.title.lower(), lot.price)
    # модель без номера распознаётся по марке и серии, с запросом и без него
    assert [x["lot"]["ext_id"] for x in client.get("/api/flips?source=avito").json()["flips"]] == ["a"]
    d = client.get("/api/flips?source=avito&q=dyson supersonic").json()
    assert [x["lot"]["ext_id"] for x in d["flips"]] == ["a"]


def test_sites_without_sections(web):
    assert web[1].get("/api/sections?source=avito").status_code == 422
    assert web[1].post("/api/section", json={"source": "avito", "category_id": 1}).status_code == 422
