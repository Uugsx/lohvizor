"""Телефон: сервер внутри приложения отвечает только своему окну."""
from __future__ import annotations

import http.client
import socket
import threading
import time

import pytest

from lohvizor import server


@pytest.fixture
def phone(tmp_path, monkeypatch):
    monkeypatch.setattr("lohvizor.fx.Fx.rates", lambda self, force=False: {"uzs_per_usd": 12000.0, "uzs_per_rub": 150.0, "uzs_per_eur": 13000.0})
    config = tmp_path / "config.yaml"
    config.write_text("searches: []\n", encoding="utf-8")
    made = []
    real = server.create_app

    def keep(*args, **kw):
        made.append(real(*args, **kw))
        return made[-1]
    monkeypatch.setattr(server, "create_app", keep)
    sock = socket.create_server(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    thread = threading.Thread(target=server.serve, daemon=True, kwargs={
        "cfg_path": str(config), "port": port, "open_browser": False, "key": "tajna", "sock": sock})
    thread.start()
    yield port
    for _ in range(100):
        if made and made[0].lohvizor.stop:
            break
        time.sleep(0.05)
    made[0].lohvizor.stop()
    thread.join(10)
    assert not thread.is_alive()


def ask(port: int, path: str, cookie: str | None) -> int:
    link = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    link.request("GET", path, headers={"Cookie": cookie} if cookie is not None else {})
    status = link.getresponse().status
    link.close()
    return status


def test_only_own_window(phone):
    for path in ("/", "/api/settings", "/static/app.js", "/api/export.csv", "/docs"):
        for cookie in (None, "", "lohvizor-key=", "lohvizor-key=chuzhoj", "other=tajna", "lohvizor-key=\xff"):
            assert ask(phone, path, cookie) == 403, (path, cookie)
    assert ask(phone, "/", "lohvizor-key=tajna") == 200
    assert ask(phone, "/api/settings", "a=b; lohvizor-key=tajna") == 200
