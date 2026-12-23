from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from lohvizor import relay as relay_mod
from lohvizor import server
from lohvizor.models import Listing
from lohvizor.normalize import norm_text

from .test_server import yaml_cfg
from .test_smoke import StubFx


def test_relay_does_not_sleep_after_last_try(monkeypatch):
    naps = []
    monkeypatch.setattr(relay_mod.time, "sleep", naps.append)
    r = relay_mod.Relay(SimpleNamespace(avito={"relay_pause": 0}))
    r._local.session = SimpleNamespace(get=lambda *a, **k: SimpleNamespace(status_code=503, text=""))
    with pytest.raises(relay_mod.RelayError, match="503"):
        r.get_json({}, retries=3)
    assert naps == [2.0, 4.0]  # между попытками ждём, после последней нет


def test_city_hints_without_case_duplicates(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    db = api.lohvizor.db
    for i, city in enumerate(("ташкент", "Самарканд", "самарканд", "САМАРКАНД")):
        item = Listing(source="olx", ext_id=str(i), title="x", url="u", price=1, currency="UZS", city=city)
        db.upsert_listing(item.to_row(), norm_text(item.title), 1)
    hints = TestClient(api).get("/api/cities?sources=olx").json()
    low = [h.casefold() for h in hints]
    assert len(low) == len(set(low))
    assert "Ташкент" in hints  # своё написание из справочника важнее того, что пришло с площадки
    assert low.count("самарканд") == 1
    db.close()


def test_connect_returns_link_even_if_chat_answers_at_once(tmp_path, monkeypatch):
    """Ответ на «Подключить» всегда со ссылкой, даже если поток успел закончить раньше ответа."""
    import threading as th

    from fastapi.testclient import TestClient

    from lohvizor import server as srv

    from .test_server import yaml_cfg
    from .test_smoke import StubFx

    api = srv.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    monkeypatch.setenv("TG_TOKEN", "")
    monkeypatch.setenv("TG_CHAT", "")

    class Tg:
        def __init__(self, token):
            pass

        def call(self, method, payload=None, timeout=20):
            return {"ok": True, "result": {"username": "my_bot"}}

    class Now(th.Thread):  # поток отрабатывает целиком ещё до ответа страницы
        def start(self):
            self.run()

    monkeypatch.setattr(srv, "Telegram", Tg)
    monkeypatch.setattr(srv.setup_mod, "wait_chat", lambda tg, code: "42")
    monkeypatch.setattr(srv, "run_bot", lambda *a: None)
    monkeypatch.setattr(srv.threading, "Thread", Now)
    res = TestClient(api).post("/api/bot/connect", json={"token": "123456:" + "a" * 30}).json()
    assert res["url"].startswith("https://t.me/my_bot?start=")
    api.lohvizor.db.close()
