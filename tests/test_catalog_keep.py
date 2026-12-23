"""Обновление разделов OLX не стирает прежний список, если OLX отдал пустой или урезанный."""
import time

import pytest
from fastapi.testclient import TestClient

from lohvizor import server

from .test_server import yaml_cfg
from .test_smoke import StubFx

FULL = [{"id": i, "name": f"Раздел {i}", "slug": f"r{i}", "parent": None} for i in range(1, 11)]


@pytest.fixture
def web(tmp_path, monkeypatch):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    got = {"rows": FULL}
    monkeypatch.setattr(server.catalog, "crawl", lambda *a, **k: list(got["rows"]))
    yield api.lohvizor, TestClient(api), got
    api.lohvizor.db.close()


def refresh(client):
    jid = client.post("/api/categories/refresh", headers={"X-Lohvizor": "1"}).json()["job"]
    for _ in range(100):
        j = client.get(f"/api/job/{jid}").json()
        if j["state"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("задание не закончилось")


def count(app):
    return app.db.conn.execute("SELECT COUNT(*) c FROM categories").fetchone()["c"]


def test_refresh_keeps_old_list_when_olx_gives_little(web):
    app, client, got = web
    assert refresh(client)["state"] == "done"
    assert count(app) == 10
    for rows in ([], FULL[:3]):  # блок или ответ с половины страниц
        got["rows"] = rows
        j = refresh(client)
        assert j["state"] == "error"
        assert "прежний" in j["error"]
        assert count(app) == 10
    got["rows"] = FULL[:8]  # разделов чуть меньше: это уже не сбой
    assert refresh(client)["state"] == "done"
    assert count(app) == 8


def test_first_load_without_olx_does_not_break_scan(web):
    app, _, got = web
    got["rows"] = []
    assert app.ensure_categories() == 0
    got["rows"] = FULL
    assert app.ensure_categories() == 10
