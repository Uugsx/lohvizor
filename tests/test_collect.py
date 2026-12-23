"""«Сбор объявлений»: пользователь сам выбирает пару площадок, а не только OLX.uz и Avito."""
import time

import pytest
from fastapi.testclient import TestClient

from lohvizor import server
from lohvizor.models import Listing

from .test_server import yaml_cfg
from .test_smoke import StubFx


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "Fx", lambda *a, **k: StubFx())
    api = server.create_app(str(yaml_cfg(tmp_path)))
    yield api.lohvizor, TestClient(api)
    api.lohvizor.db.close()


def _wait(client, payload):
    jid = client.post("/api/scan", json=payload).json()["job"]
    for _ in range(100):
        job = client.get(f"/api/job/{jid}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("сбор не закончился")


def _fake(asked, broken=()):
    def fetch(key, fetcher, search, **kw):
        asked.append((key, search.query, search.olx.city_id))
        if key in broken:
            raise RuntimeError("403")
        for n in range(3):
            yield Listing(source=key, ext_id=str(n), title=f"iPhone 13 {n}", url=f"https://{key}.example/{n}",
                          price=1000 + n, currency="RUB")
    return fetch


def test_any_two_sites(web, monkeypatch):
    app, client = web
    asked = []
    monkeypatch.setattr(server.sources, "fetch", _fake(asked))
    job = _wait(client, {"query": "iphone 13", "sources": ["kleinanzeigen", "olx_pl"], "city_id": 4})
    assert job["state"] == "done"
    assert asked == [("kleinanzeigen", "iphone 13", None), ("olx_pl", "iphone 13", None)]
    rows = app.db.conn.execute("SELECT source, COUNT(*) FROM listings GROUP BY source ORDER BY source").fetchall()
    assert [tuple(r) for r in rows] == [("kleinanzeigen", 3), ("olx_pl", 3)]


def test_city_is_kept_for_olx_uz(web, monkeypatch):
    asked = []
    monkeypatch.setattr(server.sources, "fetch", _fake(asked))
    _wait(web[1], {"query": "iphone 13", "sources": ["olx", "avito"], "city_id": 161})
    assert asked[0] == ("olx", "iphone 13", 161)


def test_one_silent_site_does_not_stop_the_other(web, monkeypatch):
    monkeypatch.setattr(server.sources, "fetch", _fake([], broken=("avito",)))
    app, client = web
    job = _wait(client, {"query": "iphone 13", "sources": ["avito", "kleinanzeigen"]})
    assert job["state"] == "done"
    assert app.avito_ok is False
    assert any("не ответила" in line for line in job["log"])


def test_all_silent_is_an_error(web, monkeypatch):
    monkeypatch.setattr(server.sources, "fetch", _fake([], broken=("avito", "olx")))
    assert _wait(web[1], {"query": "iphone 13", "sources": ["avito", "olx"]})["state"] == "error"


@pytest.mark.parametrize("payload", [{"query": " ", "sources": ["olx"]}, {"query": "iphone", "sources": ["nope"]},
                                     {"query": "iphone", "sources": []}])
def test_bad_input(web, payload):
    assert web[1].post("/api/scan", json=payload).status_code == 422
