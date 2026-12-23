"""Страница узнаёт, что за запросом уже следят: для этого список слежений отдаёт стоп-слова."""
from fastapi.testclient import TestClient

from lohvizor import server

from .test_server import yaml_cfg
from .test_smoke import StubFx


def test_watch_list_has_stop_words(tmp_path, monkeypatch):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    monkeypatch.setattr(type(api.lohvizor.cfg), "tg", lambda self: ("t", "42"))
    client = TestClient(api)
    client.post("/api/watch", json={"query": "iphone 13", "sources": ["olx", "avito"], "stop": "копия, ремонт"})
    w = client.get("/api/watch").json()[0]
    assert (w["query"], w["sources"], w["city"], w["stop"]) == ("iphone 13", ["olx", "avito"], "", "копия, ремонт")
    api.lohvizor.db.close()
