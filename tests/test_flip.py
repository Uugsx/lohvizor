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
    # фильтр по цене сужает рынок: оценка остаётся, но помечена как прикидка
    assert bot.Bot.flip_text(Fake(), {**sub, "price_max": 90}, lot(1), 70, items).startswith("≈ 💰")
    assert bot.Bot.flip_text(Fake(), sub, lot(1), 99, items) == ""


def test_same_item_has_one_sell_price():
    """Две карточки одной модели на одном рынке не должны советовать разные цены продажи."""
    items = [(lot(n), p) for n, p in ((1, 300), (2, 900), (3, 60_000), (4, 62_000), (5, 64_000), (6, 66_000), (7, 68_000))]
    pool = flip.sound(items)
    sells = flip.sell_map(items, pool)
    deal = flip.estimate(items[0][0], 300, pool, {}, sell=sells[flip.item_key(items[0][0])])
    other = flip.estimate(items[2][0], 60_000, pool, {}, sell=sells[flip.item_key(items[2][0])])
    assert deal["sell_rub"] == other["sell_rub"] == 64_000


def test_shipping_is_subtracted_only_when_counted():
    """Доставка — такой же расход, как размещение: без галочки не вычитается."""
    econ = {"shipping_rub": 1800, "fees_pct": 0.05, "reserve_pct": 0.06}
    clean = flip.estimate(lot(1), 80, market(100), econ)
    paid = flip.estimate(lot(1), 80, market(100), {**econ, "count": ["shipping"]})
    assert clean["shipping_rub"] == 0 and paid["shipping_rub"] == 1800
    assert paid["profit_rub"] == clean["profit_rub"] - 1800
    assert paid["margin"] < clean["margin"]


def test_country_sale_subtracts_the_usual_delivery():
    """Своей цифры нет, а покупатель в другом городе: вычитаю среднюю посылку по стране площадки."""
    assert flip.estimate(lot(1, city="Нукус"), 80, market(100), {"count": ["shipping"]})["shipping_rub"] == 350


def test_city_sale_has_no_delivery():
    """Считается по своему городу: отправлять некуда."""
    assert flip.estimate(lot(1), 80, market(100), {"count": ["shipping"]})["shipping_rub"] == 0


def test_cheap_listings_do_not_lower_the_sell_price():
    """Своя же дешёвая находка не тянет цену продажи вниз: считаем по середине рынка."""
    items = [(lot(n), p) for n, p in ((1, 300), (2, 320), (3, 60_000), (4, 62_000), (5, 64_000), (6, 66_000))]
    assert flip.sell_map(items, flip.sound(items))[flip.item_key(items[0][0])] == 63_000


def test_accessory_of_exact_model_is_still_cut():
    """«Геймпад PlayStation 5» той же модели, что и приставка, но в её рынок не входит."""
    from lotvizor import compare
    consoles = [(lot(n), 40_000 + n) for n in range(8)]
    games = [(lot(100 + n), 2_500 + n) for n in range(12)]
    bargain = (lot(200), 15_000)
    kept = compare.drop_outliers([*consoles, *games, bargain], lambda t: True)
    assert len(kept) == 9 and bargain in kept


def test_card_and_list_agree_on_price():
    """Причина на карточке считает ту же цену, что и подборка."""
    items = [(lot(n), p) for n, p in ((1, 80), (2, 100), (3, 101), (4, 102), (5, 103), (6, 104))]
    pool = flip.sound(items)
    deals = {x.uid: d["sell_rub"] for x, d in flip.find(items, {}, items)}
    assert deals and all(flip.verdict(x, p, pool)["sell_rub"] == deals[x.uid] for x, p in items if x.uid in deals)


def test_city_is_named_only_when_price_is_from_it():
    items = [(lot(n), 100 + n) for n in range(6)] + [(lot(50 + n, city="Нукус"), 200 + n) for n in range(6)]
    deals = [d for _, d in flip.find([(lot(1), 50)], {}, items)]
    assert deals and deals[0]["scope"] == "country" and deals[0]["like"] == 11


def test_shop_has_no_resale(tmp_path, monkeypatch):
    from lotvizor import compare, sources
    from lotvizor.db import Db
    from lotvizor.models import Listing

    from .test_smoke import StubFx, make_cfg
    cfg = make_cfg(tmp_path)

    def feed(key, *a, **k):
        cur = sources.REGISTRY[key].currency
        return iter([Listing(source=key, ext_id=str(n), title="iPhone 13 128GB", url=f"https://x/{n}", currency=cur,
                             price=(3_000_000 if key == "olx" else 20_000) * (0.6 if n == 0 else 1 + n / 100)) for n in range(8)])
    monkeypatch.setattr(sources, "fetch", feed)
    res = compare.run(cfg, Db(cfg.db), StubFx(), None, None, "iphone 13", ["olx", "ozon"], deep=True)
    rows = {m["source"]: m for m in res["markets"]}
    assert rows["ozon"]["count"] and not rows["ozon"]["flips"] and rows["olx"]["flips"]
    assert all(x["sell"] != "ozon" for x in res["links"])
