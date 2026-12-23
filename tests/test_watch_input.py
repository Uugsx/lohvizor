"""Цены слежения со страницы: перепутанные границы и незнакомая валюта."""
import pytest
from fastapi.testclient import TestClient

from lohvizor import server

from .test_server import yaml_cfg
from .test_smoke import StubFx


@pytest.fixture
def web(tmp_path, monkeypatch):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    monkeypatch.setattr(type(api.lohvizor.cfg), "tg", lambda self: ("t", "42"))
    yield TestClient(api)
    api.lohvizor.db.close()


def test_reversed_limits_are_swapped(web):
    body = {"query": "iphone 13", "sources": ["olx"], "price_min": 9_000_000, "price_max": 4_000_000, "price_cur": "UZS"}
    assert web.post("/api/watch", json=body).status_code == 200
    w = web.get("/api/watch").json()[0]
    assert (w["price_min"], w["price_max"]) == (4_000_000, 9_000_000)


def test_zero_means_no_limit(web):
    body = {"query": "iphone 13", "sources": ["olx"], "price_min": 0, "price_max": 0, "price_cur": "UZS"}
    assert web.post("/api/watch", json=body).status_code == 200
    w = web.get("/api/watch").json()[0]
    assert (w["price_min"], w["price_max"]) == (None, None)


def test_unknown_currency_is_refused(web):
    body = {"query": "iphone 13", "sources": ["olx"], "price_max": 100, "price_cur": "XYZ"}
    r = web.post("/api/watch", json=body)
    assert r.status_code == 422
    assert "XYZ" in r.json()["detail"]
    assert web.get("/api/watch").json() == []
    # без цены валюта не важна
    assert web.post("/api/watch", json={**body, "price_max": None}).status_code == 200
