"""«Не показывать»: объявление или продавец целиком."""
import pytest
from fastapi.testclient import TestClient

from lohvizor import compare, hidden, sections, server, sources
from lohvizor.config import load
from lohvizor.db import Db
from lohvizor.models import Listing
from lohvizor.sources import avito

from .test_server import yaml_cfg
from .test_smoke import StubFx


def lot(n, price=700, who=""):
    return Listing(source="avito", ext_id=str(n), title="Наушники samsung akg", url=f"https://a/{n}", price=price, currency="RUB",
                   seller="Иван", raw={"user_id": who})


@pytest.fixture
def db(tmp_path):
    d = Db(tmp_path / "x.sqlite3")
    yield d
    d.close()


def search(tmp_path, db, monkeypatch, items):
    monkeypatch.setattr(sources, "fetch", lambda *a, **k: iter(items))
    monkeypatch.setattr(sections, "_asked", {})
    row = compare.run(load(yaml_cfg(tmp_path)), db, StubFx(), None, None, "наушники akg", ["avito"], deep=True)["markets"][0]
    return {x["ext_id"] for x in row["items"]}, [x["lot"]["ext_id"] for x in row["flips"]]


def test_hidden_is_gone_from_the_next_search(tmp_path, db, monkeypatch):
    items = [lot(1, 300, "a"), lot(2, 320, "b"), lot(3, 330, "b"), *(lot(10 + n, 700 + n, f"s{n}") for n in range(8))]
    shown, finds = search(tmp_path, db, monkeypatch, items)
    assert {"1", "2", "3"} <= shown
    assert set(finds) == {"1", "2", "3"}
    assert hidden.add(db, "avito:1", False) == "uid:avito:1"
    seller = hidden.add(db, "avito:2", True)
    assert seller == "seller:avito:b"
    shown, finds = search(tmp_path, db, monkeypatch, items)
    assert not {"1", "2", "3"} & shown
    assert finds == []
    assert not {"1", "2", "3"} & {x.ext_id for x, _ in sections.known(db, "avito", 0)}  # и в расчёт цены не идёт
    hidden.restore(db, seller)
    assert set(search(tmp_path, db, monkeypatch, items)[1]) == {"2", "3"}


def test_seller_survives_reply_without_him(db):
    db.upsert_listing(lot(1, who="a").to_row(), "x", 700)
    db.upsert_listing(lot(1).to_row(), "x", 700)
    assert hidden.add(db, "avito:1", True) == "seller:avito:a"
    assert hidden.clean(db, [lot(1), lot(2)]) == [lot(2)]  # в этот раз площадка продавца не назвала


def test_unknown_seller_cannot_be_hidden(db):
    db.upsert_listing(lot(1).to_row(), "x", 700)
    assert hidden.add(db, "avito:1", True) == ""
    assert hidden.add(db, "avito:404", False) == ""


@pytest.mark.parametrize(("link", "who"), [
    ("/brands/i124407374?src=1&page=x", "i124407374"), ("/user/9163a848/profile?id=5", "9163a848"), ("/moskva/telefony", ""), (None, "")])
def test_avito_seller(link, who):
    step = {"componentData": {"component": "seller-info"}, "payload": {"profile": {"link": link, "title": "Иван"}}}
    item = avito._item_from_api({"id": 1, "title": "x", "iva": {"UserInfoStep": [{"payload": None}, {"payload": {"value": "1"}}, step]}})
    assert (item.raw["user_id"], item.seller) == (who, "Иван" if who else "")


def test_page_hides_and_restores(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    web, base = TestClient(api), api.lohvizor
    d = Db(base.cfg.db)
    d.upsert_listing(lot(1, who="a").to_row(), "наушники", 700)
    d.upsert_listing(lot(2, who="a").to_row(), "наушники", 700)
    d.close()
    assert len(web.get("/api/listings").json()) == 2
    key = web.post("/api/hidden", json={"uid": "avito:1", "whole_seller": True}).json()["key"]
    assert web.get("/api/listings").json() == []
    assert [(x["kind"], x["name"]) for x in web.get("/api/hidden").json()] == [("seller", "Иван")]
    assert web.post("/api/hidden/restore", json={"key": key}).json() == {"ok": True}
    assert len(web.get("/api/listings").json()) == 2
    assert web.post("/api/hidden", json={"uid": "avito:9"}).status_code == 404
