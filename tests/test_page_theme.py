"""Страница тёмная целиком: и свои цвета, и списки, галочки, полосы прокрутки браузера."""
from fastapi.testclient import TestClient

from lotvizor import server

from .test_server import yaml_cfg


def test_native_controls_are_dark(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    client = TestClient(api)
    page = client.get("/").text
    assert '<meta name="color-scheme" content="dark">' in page
    assert "color-scheme: dark" in client.get("/static/style.css").text
    api.lotvizor.db.close()
