from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from lotvizor import server
from lotvizor.models import Listing
from lotvizor.normalize import norm_text

from .test_server import yaml_cfg
from .test_smoke import StubFx


@pytest.fixture
def web(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lotvizor.fx = StubFx()
    yield api.lotvizor, TestClient(api)
    api.lotvizor.db.close()


def test_listings_search_ignores_cyrillic_case(web):
    """«айфон» находит «Айфон 13»: LIKE в SQLite сам по себе различает регистр кириллицы."""
    app, client = web
    for i, title in enumerate(("Айфон 13 128 ГБ", "Samsung S23", "IPHONE 14")):
        item = Listing(source="olx", ext_id=str(i), title=title, url=f"https://olx/{i}", price=1000, currency="RUB")
        app.db.upsert_listing(item.to_row(), norm_text(item.title), 1000)

    def titles(q):
        return [r["title"] for r in client.get("/api/listings", params={"q": q}).json()]
    assert sorted(titles("айфон")) == ["IPHONE 14", "Айфон 13 128 ГБ"]  # «айфон» и «iphone» одно и то же
    assert titles("АЙФОН 13") == ["Айфон 13 128 ГБ"]
    assert titles("iphone 14") == ["IPHONE 14"]
    assert titles("128gb") == ["Айфон 13 128 ГБ"]  # «128 ГБ» и «128gb» одно и то же
