"""Сообщение о новой версии: один вопрос в сутки, одно сообщение на версию, чужим ссылкам не верим."""
import re
import sys
from types import SimpleNamespace

import pytest
import requests
from fastapi.testclient import TestClient

from lohvizor import server, updates, window
from lohvizor.db import Db

from .test_server import yaml_cfg

REAL = updates.latest
NEW = {"version": "99.0.1", "file": updates.PAGE + "/download/v99.0.1/x.dmg", "page": updates.PAGE + "/tag/v99.0.1"}


@pytest.fixture
def db(tmp_path):
    base = Db(tmp_path / "x.db")
    yield base
    base.close()


def test_versions_compare_as_numbers():
    assert updates.number("v1.10.0") > updates.number("1.9.9")
    assert updates.number("nightly") == ()


def test_file_for_each_system():
    assert updates.file_name("win32") == "Lohvizor-Setup.exe"
    assert updates.file_name("darwin", "arm64") == "Lohvizor-Apple-Silicon.dmg"
    assert updates.file_name("darwin", "x86_64") == "Lohvizor-Intel.dmg"
    assert updates.file_name("linux") == "Lohvizor-x86_64.AppImage"
    assert updates.file_name("android") == "Lohvizor-Android.apk"


def answer(monkeypatch, link):
    class Reply:
        def raise_for_status(self): ...

        def json(self):
            return {"tag_name": "v99.0.1", "assets": [{"name": updates.file_name(), "browser_download_url": link}]}
    monkeypatch.setattr(requests, "get", lambda *a, **k: Reply())


def test_foreign_link_is_replaced_with_release_page(monkeypatch):
    answer(monkeypatch, NEW["file"])
    assert REAL() == NEW
    answer(monkeypatch, "https://evil.example/x.dmg")
    assert REAL()["file"] == NEW["page"]


def test_asks_once_a_day_and_survives_no_network(db, monkeypatch):
    asked = []
    monkeypatch.setattr(updates, "latest", lambda: asked.append(1) or NEW)
    assert updates.state(db)["version"] == updates.state(db)["version"] == "99.0.1"
    assert len(asked) == 1

    def down():
        asked.append(1)
        raise requests.ConnectionError
    monkeypatch.setattr(updates, "latest", down)
    monkeypatch.setattr(updates.time, "time", lambda: 4e9)
    assert updates.state(db)["version"] == "99.0.1"  # известное не теряем
    updates.state(db)
    assert len(asked) == 2


def test_same_version_is_not_news(db):
    assert updates.state(db)["version"] == ""


def test_bot_tells_once(db, monkeypatch):
    monkeypatch.setattr(updates, "latest", lambda: NEW)
    said = []
    assert updates.tick(db, said.append) and not updates.tick(db, said.append)
    assert len(said) == 1 and NEW["file"] in said[0]


def test_off_and_skip(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(updates, "latest", lambda: asked.append(1) or NEW)
    api = server.create_app(str(yaml_cfg(tmp_path)))
    client = TestClient(api)
    assert client.post("/api/update", json={"on": False}).json()["on"] is False
    assert client.get("/api/update").json()["version"] == "" and not asked
    assert client.post("/api/update", json={"on": True}).json()["version"] == "99.0.1"
    assert client.post("/api/update", json={"skip": "99.0.1"}).json()["hidden"] is True
    said = []
    assert not updates.tick(api.lohvizor.db, said.append)
    api.lohvizor.db.close()


def test_check_by_hand(tmp_path, monkeypatch):
    asked = []
    clock = [4e9]
    monkeypatch.setattr(updates.time, "time", lambda: clock[0])
    api = server.create_app(str(yaml_cfg(tmp_path)))
    client = TestClient(api)
    client.get("/api/update")
    monkeypatch.setattr(updates, "latest", lambda: asked.append(1) or NEW)
    clock[0] += 60
    assert client.get("/api/update").json()["version"] == ""  # сутки не прошли
    client.post("/api/update", json={"skip": "99.0.1"})
    now = client.post("/api/update", json={"check": True}).json()
    assert now["version"] == "99.0.1" and not now["hidden"] and not now["failed"]
    client.post("/api/update", json={"check": True})
    assert len(asked) == 1  # подряд GitHub не дёргаем

    def down():
        raise requests.ConnectionError
    monkeypatch.setattr(updates, "latest", down)
    clock[0] += 60
    assert client.post("/api/update", json={"check": True}).json()["failed"]
    monkeypatch.setattr(updates, "latest", lambda: NEW)
    assert not client.post("/api/update", json={"check": True}).json()["failed"]  # после отказа можно сразу
    api.lohvizor.db.close()


def test_phone_waits_for_its_file(db, monkeypatch):
    monkeypatch.setattr(updates, "file_name", lambda: "Lohvizor-Android.apk")

    class Reply:
        def raise_for_status(self): ...

        def json(self):
            return {"tag_name": "v99.0.1", "assets": [{"name": "Lohvizor-Setup.exe", "browser_download_url": NEW["file"]}]}
    monkeypatch.setattr(requests, "get", lambda *a, **k: Reply())
    monkeypatch.setattr(updates, "latest", REAL)
    now = updates.state(db, by_hand=True)
    assert now["version"] == "" and not now["failed"] and not now["can"]


def test_browser_does_not_keep_old_page(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    client = TestClient(api)
    page = client.get("/")
    links = re.findall(r'"(/static/[^"]+\.(?:js|css)[^"]*)"', page.text)
    assert links and all(x.endswith("?v=" + updates.__version__) for x in links)
    for path in ("/", *links):
        got = client.get(path)
        assert got.status_code == 200 and got.headers["cache-control"] == "no-cache"
    script = next(x for x in links if ".js" in x)
    assert client.get(script, headers={"If-None-Match": client.get(script).headers["etag"]}).status_code == 304
    api.lohvizor.db.close()


def test_window_opens_page_of_its_version(tmp_path, monkeypatch):
    opened = []

    def create_window(title, url, **kw):
        opened.append(url)
        raise RuntimeError("окно в тесте не нужно")
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(settings={}, create_window=create_window))
    monkeypatch.setattr(window, "possible", lambda: True)
    monkeypatch.setattr(window, "raise_open", lambda: False)
    assert window.show("http://127.0.0.1:8765", tmp_path) is False
    assert opened == [f"http://127.0.0.1:8765/?v={updates.__version__}"]
