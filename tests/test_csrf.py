from __future__ import annotations

from fastapi.testclient import TestClient

from lotvizor import server

from .test_server import yaml_cfg
from .test_smoke import StubFx


def test_foreign_site_cannot_press_buttons(tmp_path, monkeypatch):
    """Форма или простой fetch с чужого сайта (text/plain, form) получают 403, страница программы проходит."""
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lotvizor.fx = StubFx()
    client = TestClient(api)
    hits = []
    monkeypatch.setattr(api.lotvizor, "run_async", lambda kind, fn: hits.append(kind) or "j")
    for kind in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x"):
        r = client.post("/api/categories/refresh", content=b"x", headers={"Content-Type": kind})
        assert r.status_code == 403, kind
    assert client.post("/api/categories/refresh").status_code == 403  # без тела и заголовков
    assert hits == []
    assert client.post("/api/categories/refresh", json={}).status_code == 200
    assert client.post("/api/categories/refresh", headers={"X-Lotvizor": "1"}).status_code == 200
    assert client.get("/api/state").status_code == 200  # чтение не трогаем
    api.lotvizor.db.close()
