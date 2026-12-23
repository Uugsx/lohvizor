"""«iphone 13 до 5 млн сум» в поиске на странице ищет «iphone 13», а цену отдаёт отдельно."""
import time

from fastapi.testclient import TestClient

from lotvizor import server, sources

from .test_platforms import lots
from .test_server import yaml_cfg
from .test_smoke import StubFx


def run(client, query):
    jid = client.post("/api/compare", json={"query": query, "sources": ["olx"]}).json()["job"]
    for _ in range(100):
        job = client.get(f"/api/job/{jid}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.03)
    raise AssertionError("сравнение не закончилось")


def test_price_in_page_search(tmp_path, monkeypatch):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lotvizor.fx = StubFx()
    asked = []

    def fetch(key, fetcher, search, **kw):
        asked.append(search.query)
        return iter(lots(key, [3_000_000, 3_500_000, 4_000_000]))

    monkeypatch.setattr(sources, "fetch", fetch)
    client = TestClient(api)
    job = run(client, "iphone 13 до 5 млн сум")
    assert job["state"] == "done", job["error"]
    assert asked == ["iphone 13"]
    assert job["result"]["query"] == "iphone 13"
    assert job["result"]["markets"][0]["count"] == 3
    assert job["result"]["price"] == {"min": None, "max": 5e6, "cur": "UZS"}
    assert "price" not in run(client, "iphone 13 128")["result"]
    api.lotvizor.db.close()
