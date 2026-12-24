"""«Остановить»: начатое дочитывается, следующих запросов к площадкам нет."""
from __future__ import annotations

import threading
import time

import pytest
from fastapi.testclient import TestClient

from lohvizor import server, sources

from .test_server import yaml_cfg
from .test_smoke import StubFx


@pytest.fixture
def web(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    yield api.lohvizor, TestClient(api)
    api.lohvizor.db.close()


def finish(client, jid):
    for _ in range(100):
        state = client.get(f"/api/job/{jid}").json()["state"]
        if state != "running":
            return state
        time.sleep(0.05)
    return "running"


def test_search_can_be_stopped(web, monkeypatch):
    app, client = web
    started, go = threading.Event(), threading.Event()

    def fetch(*a, **k):
        started.set()
        go.wait(5)
        return iter([])
    monkeypatch.setattr(sources, "fetch", fetch)
    jid = client.post("/api/compare", json={"query": "iphone 13", "sources": ["olx"]}).json()["job"]
    assert started.wait(5)
    assert client.post(f"/api/job/{jid}/stop", json={}).json() == {"ok": True}
    go.set()
    assert finish(client, jid) == "stopped"
    assert client.post(f"/api/job/{jid}/stop", json={}).status_code == 200  # второй раз не ошибка
    assert client.post("/api/job/nope/stop", json={}).status_code == 404


def test_other_jobs_are_not_interrupted(web):
    app, client = web
    jid = app.run_async("update", lambda job: {})
    assert client.post(f"/api/job/{jid}/stop", json={}).status_code == 409
