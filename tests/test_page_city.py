"""«iphone 13 самарканд» на странице: город из запроса становится фильтром, если поле города пустое."""
from fastapi.testclient import TestClient

from lotvizor import server, sources

from .test_page_price_query import run
from .test_platforms import lots
from .test_server import yaml_cfg
from .test_smoke import StubFx


def test_city_in_page_search(tmp_path, monkeypatch):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lotvizor.fx = StubFx()
    asked = []

    def fetch(key, fetcher, search, **kw):
        asked.append((search.query, search.olx.city_id))
        return iter(lots(key, [3_000_000, 3_500_000, 4_000_000]))

    monkeypatch.setattr(sources, "fetch", fetch)
    client = TestClient(api)
    job = run(client, "iphone 13 самарканд")
    assert job["state"] == "done", job["error"]
    assert asked == [("iphone 13", 161)]
    assert job["result"]["city"] == "самарканд"
    api.lotvizor.db.close()


def test_city_after_price_in_page_search(tmp_path, monkeypatch):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lotvizor.fx = StubFx()
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(lots(key, [3_000_000, 3_500_000, 4_000_000])))
    job = run(TestClient(api), "iphone 13 до 5 млн сум самарканд")
    assert job["result"]["query"] == "iphone 13"
    assert job["result"]["city"] == "самарканд"
    assert job["result"]["price"]["max"] == 5e6
    api.lotvizor.db.close()
