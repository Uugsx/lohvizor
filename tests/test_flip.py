"""Перепродажа у себя: выручка по похожим, расходы вычитаются, только если пользователь их включил."""
import pytest

from lotvizor import bot, compare, econ, flip, server, sources
from lotvizor.models import Listing

from .test_smoke import StubFx


def lot(n, title="iPhone 13 128", city="Ташкент", **kw):
    return Listing(source=kw.pop("source", "olx"), ext_id=str(n), title=title, url=f"https://olx.uz/{n}", city=city,
                   price=100, currency="RUB", seller=kw.pop("seller", f"s{n}"), **kw)


def market(price, count=6, start=100, **kw):
    return [(lot(start + n, **kw), price) for n in range(count)]


def test_clean_difference_by_default():
    deal = flip.estimate(lot(1), 80, market(100), {"fees_pct": 0.05, "reserve_pct": 0.06})
    assert (deal["sell_rub"], deal["profit_rub"], deal["fees_rub"], deal["reserve_rub"]) == (100, 20, 0, 0)


def test_only_chosen_costs_are_subtracted():
    deal = flip.estimate(lot(1), 80, market(100), {"fees_pct": 0.05, "reserve_pct": 0.06, "count": ["reserve"]})
    assert (deal["fees_rub"], deal["reserve_rub"], deal["profit_rub"]) == (0, 6, 14)


def test_same_memory_city_and_condition():
    others = market(200, start=200, title="iPhone 13 256GB") + market(150, start=300, city="Самарканд")
    others += market(300, start=400, title="Новый iPhone 13 128") + market(100)
    deal = flip.estimate(lot(1), 80, others, {})
    assert (deal["sell_rub"], deal["scope"], deal["city"], deal["exact"]) == (100, "city", "Ташкент", True)


def test_country_when_city_is_small():
    deal = flip.estimate(lot(1, city="Нукус"), 80, market(100), {})
    assert (deal["scope"], deal["city"]) == ("country", "")


def test_too_few_or_own_listings_give_nothing():
    assert flip.estimate(lot(1), 80, market(100, 4), {}) is None
    assert flip.estimate(lot(1, seller="a"), 80, market(100, 9, seller="a"), {}) is None


def test_find_puts_doubtful_last_and_skips_small_gain():
    items = [(lot(1), 30), (lot(2), 80), (lot(3), 98), *market(100)]
    found = [(x.ext_id, d["doubtful"]) for x, d in flip.find(items, {})]
    assert found == [("2", False), ("1", True)]


@pytest.mark.parametrize(("count", "left"), [(None, 100 - 50 - 10 - 5 - 6), ([], 50), (["shipping"], 40), (["fees", "junk"], 45)])
def test_evaluate_counts_chosen(count, left):
    rules = {"shipping_rub": 10, "fees_pct": 0.05, "reserve_pct": 0.06, **({} if count is None else {"count": count})}
    assert econ.evaluate(50, "RUB", 100, "RUB", "", StubFx(), rules).profit_rub == left


def test_town_for_each_country(tmp_path, monkeypatch):
    from .test_server import yaml_cfg
    monkeypatch.setattr(server, "Fx", lambda *a, **k: StubFx())
    app = server.create_app(str(yaml_cfg(tmp_path))).lotvizor
    asked = {}

    def fetch(key, fetcher, search, **kw):
        asked[key] = search.olx.city_id
        towns = ("Berlin", "Hamburg") if key == "kleinanzeigen" else ("Ташкент",)
        return iter([lot(f"{t}{n}", city=t, source=key) for t in towns for n in range(4)])
    monkeypatch.setattr(sources, "fetch", fetch)
    out = compare.run(app.cfg, app.db, app.fx, None, None, "iphone 13", ["olx", "kleinanzeigen"],
                      towns={"UZ": "Ташкент", "DE": "Berlin"})
    rows = {m["source"]: m for m in out["markets"]}
    assert asked["olx"] == 4
    assert {i["city"] for i in rows["kleinanzeigen"]["items"]} == {"Berlin"}
    assert (rows["olx"]["town"], rows["kleinanzeigen"]["town"]) == ("Ташкент", "Berlin")
    app.db.close()


def test_bot_line():
    class Cfg:
        econ = {}

    class Fake:
        fx, cfg = StubFx(), Cfg()

        def cash(self, rub):
            return f"{rub:.0f} ₽"
    sub = {"query": "iphone 13", "price_min": None, "price_max": None, "stop": ""}
    items = [x for x, _ in market(100)]
    text = bot.Bot.flip_text(Fake(), sub, lot(1), 70, items)
    assert text == "💰 перепродать в городе Ташкент: около 100 ₽, разница 30 ₽ (+43%)"
    assert bot.Bot.flip_text(Fake(), {**sub, "price_max": 90}, lot(1), 70, items) == ""
    assert bot.Bot.flip_text(Fake(), sub, lot(1), 99, items) == ""
