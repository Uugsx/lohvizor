from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from lotvizor import match
from lotvizor.config import Config, Search, SourceQuery
from lotvizor.db import Db
from lotvizor.econ import evaluate, passes
from lotvizor.engine import pair_direction
from lotvizor.fx import Fx
from lotvizor.normalize import keyword_ok, norm_text, similarity, specs
from lotvizor.relay import Relay, RelayError
from lotvizor.sources import avito, olx

FIX = Path(__file__).parent / "fixtures"


class StubFx:
    def rates(self):
        return {"uzs_per_usd": 12000.0, "uzs_per_rub": 155.0, "uzs_per_eur": 12600.0}

    def to_rub(self, price, currency):
        if not price:
            return None
        cur = (currency or "").upper()
        if cur in ("UZS", "UYE"):
            return price / self.rates()["uzs_per_rub"]
        if cur == "RUB":
            return price
        return None


class StubNotifier:
    chat_id = "1"

    def __init__(self):
        self.sent = []

    def send_pair(self, pair, buy, sell, deal, name):
        self.sent.append((pair["id"], deal.profit_rub))
        return True

    def console(self, text):
        pass


def make_cfg(tmp: Path) -> Config:
    econ = {"shipping_rub": 1800, "fees_pct": 0.05, "reserve_pct": 0.06,
            "min_margin_pct": 0.30, "min_profit_rub": 4000,
            "duty": {"rf": {"free_limit_eur": 200, "rate": 0.15},
                     "uz": {"free_limit_usd": 1000, "rate": 0.30}}}
    return Config(
        path=tmp / "c.yaml", db=tmp / "db.sqlite3",
        http={"rate": {"olx.uz": 0.0, "avito.ru": 0.0}},
        avito={"channel": "auto", "relay_pause": 0.0}, notify={},
        fx={}, econ=econ,
        match={"min_score": 0.55, "price_window": [0.45, 3.2], "max_pairs_per_listing": 3},
        searches=[],
    )


class TestOlxParsing(unittest.TestCase):
    def test_offers(self):
        payload = json.loads((FIX / "olx_offers.json").read_text(encoding="utf-8"))
        items = [olx.parse_offer(o) for o in payload["data"]]
        first = items[0]
        self.assertEqual(first.source, "olx")
        self.assertEqual(first.ext_id, "900001")
        self.assertEqual(first.price, 4612000.0)
        self.assertEqual(first.currency, "UZS")
        self.assertEqual(first.city, "Ташкент")
        self.assertEqual(first.condition, "used")
        self.assertFalse(first.is_business)
        self.assertEqual(first.images, ["https://img.olx.uz/1.jpg"])
        self.assertTrue(items[1].is_business)
        self.assertEqual(items[1].images, [])

    def test_native_uzs_price(self):
        offer = {"id": 1, "url": "u", "title": "iPhone 13",
                 "params": [{"key": "price", "value": {"value": 3200000, "currency": "UZS",
                                                       "converted_value": None}}]}
        item = olx.parse_offer(offer)
        self.assertEqual(item.price, 3200000.0)
        self.assertEqual(item.currency, "UZS")

    def test_uye_without_conversion(self):
        offer = {"id": 2, "url": "u", "title": "iPhone 13",
                 "params": [{"key": "price", "value": {"value": 120, "currency": "UYE"}}]}
        item = olx.parse_offer(offer)
        self.assertEqual((item.price, item.currency), (120.0, "UYE"))

    def test_no_price(self):
        self.assertIsNone(olx.parse_offer({"id": 3, "url": "u", "title": "x", "params": []}))


class TestAvitoParsing(unittest.TestCase):
    def test_api(self):
        payload = json.loads((FIX / "avito_api.json").read_text(encoding="utf-8"))
        items = avito.parse_api(payload)
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0].ext_id, "200001")
        self.assertEqual(items[0].price, 55000.0)
        self.assertEqual(items[0].currency, "RUB")
        self.assertTrue(items[0].url.startswith("https://www.avito.ru/"))
        self.assertEqual(items[0].city, "Москва")
        self.assertEqual(items[0].images[0], "https://img.avito.st/1.jpg")
        self.assertFalse(items[0].is_business)

    def test_html(self):
        items = avito.parse_html((FIX / "avito_page.html").read_text(encoding="utf-8"))
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].ext_id, "300001")
        self.assertEqual(items[0].price, 43000.0)
        self.assertEqual(items[0].city, "Москва, м. Тверская")

    def test_catalog_json(self):
        payload = json.loads((FIX / "avito_catalog.json").read_text(encoding="utf-8"))
        items = avito.parse_api(payload)
        self.assertEqual([i.ext_id for i in items], ["8286654467", "8640815831"])
        self.assertEqual(items[0].price, 119990.0)
        self.assertEqual(items[0].published_at, "1766400000000")
        self.assertEqual(items[0].city, "Москва")
        self.assertTrue(items[0].url.startswith("https://www.avito.ru/sankt") is False)
        self.assertTrue(items[1].url.startswith("https://www.avito.ru/sankt"))


class StubRelay:
    def __init__(self, payload=None, error=None):
        self.payload, self.error, self.calls = payload, error, 0
        self.stats = {"ok": 0, "fail": 0}

    def available(self):
        return True

    def get_json(self, params, retries=2):
        self.calls += 1
        if self.error:
            raise RelayError(self.error)
        return self.payload


class TestAvitoChannels(unittest.TestCase):
    def setUp(self):
        self.search = Search(name="t", query="iphone", direction="both", limit=10)

    def test_relay_params_default_russia(self):
        params = avito._relay_params(self.search)
        self.assertEqual(params["locationId"], avito.RUSSIA_ID)
        self.assertNotIn("categoryId", params)

    def test_relay_params_from_source_query(self):
        self.search.avito = SourceQuery(location_id=637640, category_id=84, price_max=90000)
        params = avito._relay_params(self.search)
        self.assertEqual(params["locationId"], 637640)
        self.assertEqual(params["categoryId"], 84)
        self.assertEqual(params["priceMax"], 90000)

    def test_auto_prefers_relay(self):
        payload = json.loads((FIX / "avito_catalog.json").read_text(encoding="utf-8"))
        relay = StubRelay(payload=payload)
        items = list(avito.fetch(None, self.search, relay=relay, channel="auto"))
        self.assertEqual(len(items), 2)
        self.assertEqual(relay.calls, 1)

    def test_falls_back_to_direct(self):
        relay = StubRelay(error="HTTP 429")
        seen = []

        def fake_direct(fetcher, search):
            seen.append(search.query)
            yield olx_item_placeholder()

        original = avito.fetch_direct
        avito.fetch_direct = fake_direct
        try:
            items = list(avito.fetch(None, self.search, relay=relay, channel="auto"))
        finally:
            avito.fetch_direct = original
        self.assertEqual(len(items), 1)
        self.assertEqual(seen, ["iphone"])

    def test_channel_relay_only_raises(self):
        relay = StubRelay(error="HTTP 400")
        with self.assertRaises(RuntimeError):
            list(avito.fetch(None, self.search, relay=relay, channel="relay"))

    def test_channel_direct_skips_relay(self):
        relay = StubRelay(error="нет")

        def fake_direct(fetcher, search):
            yield olx_item_placeholder()

        original = avito.fetch_direct
        avito.fetch_direct = fake_direct
        try:
            items = list(avito.fetch(None, self.search, relay=relay, channel="direct"))
        finally:
            avito.fetch_direct = original
        self.assertEqual(len(items), 1)
        self.assertEqual(relay.calls, 0)


class TestRelayCooldown(unittest.TestCase):
    def _relay(self):
        cfg = type("C", (), {"avito": {"relay": True, "relay_pause": 0.0}})
        return Relay(cfg)

    def test_cooldown_after_fails(self):
        r = self._relay()
        for _ in range(3):
            r.note_fail()
        self.assertFalse(r.available())
        self.assertEqual(r.stats["fail"], 3)
        r.note_ok()
        self.assertTrue(r.available())
        self.assertEqual(r.stats["ok"], 1)

    def test_disabled(self):
        r = Relay(type("C", (), {"avito": {"relay": False}}))
        self.assertFalse(r.enabled)
        with self.assertRaises(RelayError):
            r.get_json({})


def olx_item_placeholder():
    from lotvizor.models import Listing
    return Listing(source="avito", ext_id="1", title="x", url="https://www.avito.ru/1",
                   price=1000.0, currency="RUB")


class TestMatchAndFilters(unittest.TestCase):
    def test_similarity(self):
        a = "iPhone 13 128Gb б/у"
        self.assertGreater(similarity(a, "iPhone 13 128Gb"), 0.6)
        self.assertLess(similarity(a, "Dyson Airwrap стайлер"), 0.4)
        self.assertGreater(match.score("iPhone 13 128Gb", "iphone 13 128gb"), 0.9)
        self.assertGreater(match.score("iPhone 13 128Gb", "iphone 13 128 gb"), 0.65)
        self.assertLess(match.score("iPhone 13 128Gb", "iPhone 13 256Gb"), 0.8)
        # линейка модели: Pro и не-Pro — разные лоты
        self.assertLess(match.score("iPhone 13 Pro 128Gb", "iPhone 13 128Gb"),
                        match.score("iPhone 13 128Gb", "iPhone 13 128Gb"))
        self.assertLess(match.score("iPhone 13 Pro 128Gb", "iPhone 13 128Gb"), 0.8)
        self.assertEqual(match.variant("iPhone 13 Pro Max 256Gb"), {"pro", "max"})
        self.assertEqual(match.variant("Dyson Airwrap"), {"airwrap"})

    def test_specs(self):
        self.assertEqual(specs("iPhone 13 128Gb"), {"mem:128g"})
        self.assertEqual(norm_text("Айфон 13 Б/У"), "iphone 13 б у")

    def test_keywords(self):
        self.assertTrue(keyword_ok("iPhone 13 128Gb", ["iphone", "13"], ["копия"]))
        self.assertFalse(keyword_ok("iPhone 13 копия", ["iphone", "13"], ["копия"]))
        self.assertFalse(keyword_ok("Samsung S23", ["iphone"], []))

    def test_pick_skips_other_variant(self):
        cands = [{"title": "iPhone 13 128Gb"}, {"title": "iPhone 13 Pro 128Gb"}]
        got = match.pick("iPhone 13 128Gb", cands, 0.55, 3)
        self.assertEqual([c["title"] for c, _ in got], ["iPhone 13 128Gb"])
        got = match.pick("iPhone 13 Pro 128Gb", cands, 0.55, 3)
        self.assertEqual([c["title"] for c, _ in got], ["iPhone 13 Pro 128Gb"])


class TestEcon(unittest.TestCase):
    def setUp(self):
        self.cfg = make_cfg(Path(tempfile.mkdtemp()))

    def test_profit(self):
        # 5 000 000 UZS ≈ 32 258 ₽ → продажа 55 000 ₽, пошлина считается по превышению лимита
        deal = evaluate(5000000, "UZS", 55000, "RUB", "olx2avito", StubFx(), self.cfg.econ)
        self.assertIsNotNone(deal)
        self.assertGreater(deal.duty_rub, 0)
        expected = 55000 - 32258.06 - deal.duty_rub - 1800 - 55000 * 0.11
        self.assertAlmostEqual(deal.profit_rub, expected, delta=5)
        self.assertTrue(passes(deal, self.cfg.econ))

    def test_no_duty_below_limit(self):
        deal = evaluate(1000000, "UZS", 20000, "RUB", "olx2avito", StubFx(), self.cfg.econ)
        self.assertEqual(deal.duty_rub, 0.0)
        self.assertGreater(deal.profit_rub, 0)

    def test_duty_above_limit(self):
        deal = evaluate(200000000, "UZS", 350000, "RUB", "olx2avito", StubFx(), self.cfg.econ)
        self.assertGreater(deal.duty_rub, 0)

    def test_negative_deal(self):
        deal = evaluate(9000000, "UZS", 45000, "RUB", "olx2avito", StubFx(), self.cfg.econ)
        self.assertFalse(passes(deal, self.cfg.econ))

    def test_no_price(self):
        self.assertIsNone(evaluate(None, "UZS", 1000, "RUB", "olx2avito", StubFx(), self.cfg.econ))


class TestPipeline(unittest.TestCase):
    def test_pairs_and_dedupe(self):
        tmp = Path(tempfile.mkdtemp())
        cfg = make_cfg(tmp)
        db = Db(cfg.db)
        fx = StubFx()
        for offer in json.loads((FIX / "olx_offers.json").read_text(encoding="utf-8"))["data"]:
            lst = olx.parse_offer(offer)
            db.upsert_listing(lst.to_row(), norm_text(lst.title), fx.to_rub(lst.price, lst.currency))
        for lst in avito.parse_api(json.loads((FIX / "avito_api.json").read_text(encoding="utf-8"))):
            db.upsert_listing(lst.to_row(), norm_text(lst.title), fx.to_rub(lst.price, lst.currency))

        from lotvizor.config import Search
        search = Search(name="t", query="iphone",
                        must_keywords=["iphone"], exclude_keywords=["копия"])
        notifier = StubNotifier()
        stats = {"notified": 0}
        pair_direction(cfg, db, fx, notifier, search, "olx2avito", "olx", "avito", stats)
        rows = db.fresh_pairs(10)
        self.assertTrue(rows)
        self.assertEqual(rows[0]["buy_uid"], "olx:900001")
        self.assertEqual(rows[0]["sell_uid"], "avito:200001")
        self.assertGreater(rows[0]["margin"], 0.3)
        self.assertTrue(notifier.sent)

        pair_direction(cfg, db, fx, notifier, search, "olx2avito", "olx", "avito", stats)
        self.assertEqual(len(db.fresh_pairs(10)), len(rows))  # UNIQUE без дублей
        db.set_pair_status(rows[0]["id"], "taken")
        self.assertEqual(len(db.fresh_pairs(10)), len(rows) - 1)


class NoNet:
    def get_json(self, *a, **k):
        return [{"Ccy": "USD", "Nominal": "1", "Rate": "12000"},
                {"Ccy": "RUB", "Nominal": "1", "Rate": "145"},
                {"Ccy": "EUR", "Nominal": "1", "Rate": "13000"}]


class TestFx(unittest.TestCase):
    def test_cross_rates(self):
        db = Db(Path(tempfile.mkdtemp()) / "db.sqlite3")
        fx = Fx(db, NoNet(), {"cache_ttl": 3600, "fallback_rub_uzs": 150.0})
        self.assertAlmostEqual(fx.to_rub(155.0, "RUB"), 155.0)
        self.assertAlmostEqual(fx.to_rub(15500, "UZS"), 106.9, places=1)
        self.assertIsNone(fx.to_rub(1, "GBP"))
        self.assertAlmostEqual(fx.to_rub(45000, "RUB") / fx.to_rub(5826000, "UZS"), 1.12, delta=0.01)

    def test_cache_survives_network_loss(self):
        db = Db(Path(tempfile.mkdtemp()) / "db.sqlite3")
        fx = Fx(db, NoNet(), {"cache_ttl": 3600, "fallback_rub_uzs": 150.0})
        fx.rates()  # прогрели кэш
        dead = Fx(db, NeverNet(), {"cache_ttl": 3600, "fallback_rub_uzs": 150.0})
        self.assertAlmostEqual(dead.to_rub(15500, "UZS"), 106.9, places=1)


class NeverNet:
    def get_json(self, *a, **k):
        raise RuntimeError("no net")


if __name__ == "__main__":
    unittest.main()
