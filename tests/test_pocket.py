"""Слежение на телефоне: обход без бота, карточки превращаются в уведомления."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from lohvizor import bot as bot_mod
from lohvizor import pocket, server, shops
from lohvizor.db import Db

from .test_bot import lot
from .test_server import yaml_cfg
from .test_smoke import StubFx, make_cfg


@pytest.fixture
def phone(tmp_path, monkeypatch):
    monkeypatch.setattr(pocket, "on", lambda: True)
    api = server.create_app(str(yaml_cfg(tmp_path)))
    yield TestClient(api), api.lohvizor
    api.lohvizor.db.close()


def follow(client):
    r = client.post("/api/watch", json={"query": "iphone 13", "sources": ["olx"]})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_page_follows_without_telegram(phone):
    client, app = phone
    assert client.get("/api/state").json()["bot"] == {"ready": True, "running": True}
    assert not pocket.wanted(app.db)
    sub = follow(client)
    assert [w["id"] for w in client.get("/api/watch").json()] == [sub] and pocket.wanted(app.db)
    assert client.delete(f"/api/watch/{sub}").json()["ok"] and not pocket.wanted(app.db)


def test_new_listing_becomes_a_note_once(phone, monkeypatch, tmp_path):
    client, app = phone
    follow(client)
    shown = [lot(1)]
    monkeypatch.setattr(bot_mod, "fetch_source", lambda *a, **k: list(shown))
    monkeypatch.setattr(shops, "tick", lambda *a, **k: None)
    look = lambda: pocket.look(make_cfg(tmp_path), app.db, None, StubFx())  # noqa: E731
    assert look() == []  # первый обход только запоминает, что уже есть
    shown.insert(0, lot(2, title="iPhone 13 128GB <синий>", price=2_500_000))
    (note,) = look()
    assert "2 500 000" in note["title"].replace("\xa0", " ") and "iPhone 13 128GB <синий>" in note["title"]
    assert note["url"] == "https://olx.uz/2" and "Ташкент" in note["text"] and "<b>" not in note["text"]
    assert look() == []


def test_shop_news_and_broken_shop(tmp_path, monkeypatch):
    db = Db(tmp_path / "x.db")
    monkeypatch.setattr(shops, "tick", lambda db, fetcher, say: say("Подешевело: Чайник & Ко\nбыло 100, стало 80\nhttps://shop.example/1"))
    (note,) = pocket.look(make_cfg(tmp_path), db, None, StubFx())
    assert note == {"title": "Подешевело: Чайник & Ко", "text": "было 100, стало 80", "url": "https://shop.example/1"}

    def broken(*a):
        raise RuntimeError("нет сети")
    monkeypatch.setattr(shops, "tick", broken)
    assert pocket.look(make_cfg(tmp_path), db, None, StubFx()) == []
    db.close()


def test_computer_is_as_before(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    client = TestClient(api)
    assert client.get("/api/watch").json() == [] and client.get("/api/state").json()["bot"]["ready"] is False
    assert client.post("/api/watch", json={"query": "iphone 13", "sources": ["olx"]}).status_code == 409
    api.lohvizor.db.close()
