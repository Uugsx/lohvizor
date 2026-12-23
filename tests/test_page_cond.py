"""«iphone 13 б/у» в поиске на странице ищет «iphone 13», а состояние отдаёт странице фильтром."""
from fastapi.testclient import TestClient

from lotvizor import server, sources

from .test_page_price_query import run
from .test_platforms import lots
from .test_server import yaml_cfg
from .test_smoke import StubFx


def test_condition_in_page_search(tmp_path, monkeypatch):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lotvizor.fx = StubFx()
    asked = []

    def fetch(key, fetcher, search, **kw):
        asked.append(search.query)
        return iter(lots(key, [3_000_000, 3_500_000, 4_000_000]))

    monkeypatch.setattr(sources, "fetch", fetch)
    client = TestClient(api)
    job = run(client, "iphone 13 б/у до 5 млн сум")
    assert job["state"] == "done", job["error"]
    assert asked == ["iphone 13"]
    assert job["result"]["condition"] == "used"
    assert job["result"]["price"]["max"] == 5e6
    assert "condition" not in run(client, "iphone 13 128")["result"]
    api.lotvizor.db.close()
