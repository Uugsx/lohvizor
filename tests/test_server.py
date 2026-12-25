from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from lohvizor import server
from lohvizor.models import Listing

from .test_smoke import StubFx


def yaml_cfg(tmp: Path) -> Path:
    path = tmp / "config.yaml"
    path.write_text(
        "db: db.sqlite3\n"
        "http:\n  rate: {olx.uz: 0.0, avito.ru: 0.0}\n"
        "econ:\n  shipping_rub: 1800\n  fees_pct: 0.05\n  reserve_pct: 0.06\n"
        "  duty:\n    rf: {free_limit_eur: 200, rate: 0.15}\n"
        "    uz: {free_limit_usd: 1000, rate: 0.30}\n"
        "match:\n  min_score: 0.55\n  price_window: [0.45, 3.2]\n"
        "searches: []\n", encoding="utf-8")
    return path


OLX_ITEMS = [
    Listing(source="olx", ext_id="1", title="iPhone 13 128GB", url="https://olx.uz/1",
            price=3000000, currency="UZS", city="Ташкент", condition="used",
            images=["https://img/1.jpg"]),
    Listing(source="olx", ext_id="2", title="iPhone 13 Pro 256GB", url="https://olx.uz/2",
            price=5400000, currency="UZS", city="Ташкент", condition="used"),
]


class ServerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        api = server.create_app(str(yaml_cfg(self.tmp)))
        self.app = api.lohvizor
        self.app.fx = StubFx()
        self.client = TestClient(api)

    def tearDown(self) -> None:
        self.app.db.conn.close()

    def _scan(self, **kw) -> dict:
        body = {"query": "iphone 13", "pages": 1, "city_id": 4}
        body.update(kw)
        jid = self.client.post("/api/scan", json=body).json()["job"]
        for _ in range(60):
            data = self.client.get(f"/api/job/{jid}").json()
            if data["state"] != "running":
                return data
            time.sleep(0.05)
        raise AssertionError("job не завершился")

    def test_index_and_state(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Lot(h)vizor", page.text)
        st = self.client.get("/api/state").json()
        self.assertIn("fx", st)
        self.assertEqual(st["counts"]["olx"], 0)

    def test_scan_stores_listings(self):
        server.olx.fetch = lambda fetcher, search, **kw: iter(OLX_ITEMS)

        def boom(fetcher, search, **kw):
            raise RuntimeError("429")
        real_avito, real_olx = server.avito.fetch, server.olx.fetch
        server.avito.fetch = boom
        try:
            data = self._scan()
        finally:
            server.avito.fetch, server.olx.fetch = real_avito, real_olx
        self.assertEqual(data["state"], "done")
        self.assertEqual(data["result"]["stored"], 2)
        self.assertFalse(self.app.avito_ok)
        rows = self.client.get("/api/listings?sort=price_asc").json()
        self.assertEqual(len(rows), 2)
        self.assertAlmostEqual(rows[0]["price_rub"], 3000000 / 155.0, places=2)

    def test_analysis_without_pair_has_no_profit(self):
        for it in OLX_ITEMS:
            self.app.db.upsert_listing(it.to_row(), it.title.lower(),
                                       self.app.fx.to_rub(it.price, it.currency))
        res = self.client.get("/api/analysis?min_margin=0&min_profit=0").json()
        self.assertEqual(res["checked"], 2)
        self.assertEqual(res["market"]["count"], 2)
        self.assertEqual(res["items"], [])  # продать не с чем сравнить: цену не выдумываем

    def test_analysis_with_avito_pair(self):
        buy = OLX_ITEMS[0]
        self.app.db.upsert_listing(buy.to_row(), "iphone 13 128gb", self.app.fx.to_rub(buy.price, buy.currency))
        sell = Listing(source="avito", ext_id="9", title="iPhone 13 128Gb", url="https://avito.ru/9",
                       price=55000, currency="RUB", city="Москва")
        self.app.db.upsert_listing(sell.to_row(), "iphone 13 128gb", 55000.0)
        self.app.db.conn.commit()
        res = self.client.get("/api/analysis?min_margin=0&min_profit=0").json()
        item = next(i for i in res["items"] if i["buy"]["uid"] == buy_uid(buy))
        self.assertFalse(item["synthetic"])
        self.assertGreater(item["margin"], 1.0)

    def test_cheap_and_export(self):
        for it in OLX_ITEMS:
            self.app.db.upsert_listing(it.to_row(), it.title.lower(),
                                       self.app.fx.to_rub(it.price, it.currency))
        cheap = self.client.get("/api/cheap?q=iphone").json()
        self.assertTrue(cheap["items"])
        self.assertGreater(cheap["items"][0]["below_local"], 0.2)
        sell = Listing(source="avito", ext_id="9", title="iPhone 13 128Gb", url="https://avito.ru/9", price=55000, currency="RUB")
        self.app.db.upsert_listing(sell.to_row(), "iphone 13 128gb", 55000.0)
        csv = self.client.get("/api/export.csv?min_margin=0&min_profit=0")
        self.assertIn("закупка", csv.text)
        self.assertIn("iPhone 13", csv.text)

    def test_seller_facts_count_copies_and_cities(self):
        """Перекупщика видно по десяткам городов и по тем же фото в других объявлениях."""
        for i in range(6):
            self.app.db.upsert_listing(Listing(source="olx", ext_id=f"9{i}", title="iPhone 13 128", url=f"https://olx.ua/{i}",
                                               price=1000.0, currency="UAH", city=f"city{i}", seller="Вася",
                                               images=[f"https://cdn.olx.ua/photos/phone_{i}.jpg"]).to_row(), "iphone 13 128", 2400.0)
        detail = self.client.get("/api/listing/olx:90").json()
        facts = detail["seller_facts"]
        self.assertEqual((facts["count"], facts["towns"], facts["dealer"]), (5, 5, True))
        self.assertFalse(facts["business"])
        copy = Listing(source="olx", ext_id="99", title="iPhone 13 128", url="https://olx.ua/99", price=1100.0,
                       currency="UAH", city="city0", seller="Вася", images=["https://cdn.olx.ua/photos/phone_0.jpg"])
        self.app.db.upsert_listing(copy.to_row(), "iphone 13 128", 2600.0)
        self.assertEqual(self.client.get("/api/listing/olx:90").json()["seller_facts"]["same_photo"], 1)

    def test_listing_detail_and_settings(self):
        for it in OLX_ITEMS:
            self.app.db.upsert_listing(it.to_row(), it.title.lower(),
                                       self.app.fx.to_rub(it.price, it.currency))
        uid = buy_uid(OLX_ITEMS[0])
        detail = self.client.get(f"/api/listing/{uid}").json()
        self.assertEqual(detail["source"], "olx")
        self.assertEqual(self.client.get("/api/listing/nope").status_code, 404)

        ok = self.client.post("/api/settings", json={"proxies": ["http://127.0.0.1:1"],
                                                     "econ": {"shipping_rub": 900}}).json()
        self.assertTrue(ok["ok"])
        self.assertEqual(self.app.cfg.econ["shipping_rub"], 900)
        self.assertEqual(self.app.cfg.proxies, ["http://127.0.0.1:1"])

    def test_unknown_job(self):
        self.assertEqual(self.client.get("/api/job/zzz").status_code, 404)


def buy_uid(item: Listing) -> str:
    return f"{item.source}:{item.ext_id}"


if __name__ == "__main__":
    unittest.main()
