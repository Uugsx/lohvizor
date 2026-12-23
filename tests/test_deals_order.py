"""Во вкладке «Сделки» живые пары идут раньше демо-цен, а не наоборот."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from lohvizor import server

from .test_regressions import put
from .test_server import yaml_cfg
from .test_smoke import StubFx


@pytest.fixture
def web(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    yield api.lohvizor, TestClient(api)
    api.lohvizor.db.close()


def test_live_pairs_come_first(web):
    app, client = web
    put(app.db, "olx", "1", "iPhone 13 128GB", 20000.0)  # есть пара на Avito
    put(app.db, "avito", "2", "iPhone 13 128GB", 60000.0)
    for i in range(3, 8):  # пары нет: цена продажи будет демо
        put(app.db, "olx", str(i), f"Dyson Airwrap {i}", 10000.0)
    items = client.get("/api/analysis?min_margin=-9&min_profit=-999999").json()["items"]
    flags = [i["synthetic"] for i in items]
    assert flags[0] is False
    assert flags == sorted(flags)  # сначала все живые, потом демо
