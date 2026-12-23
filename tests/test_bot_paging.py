"""Остановка на знакомых объявлениях не должна прятать снижения цен и новое."""
from lohvizor import bot as bot_mod
from lohvizor.sources import olx

from .test_bot import lot, running, say


def wire(bot, monkeypatch, feed):
    """Настоящий обход OLX поверх подставной ленты."""
    class Net:
        def get_json(self, url, params=None, headers=None):
            part = feed[params["offset"]:params["offset"] + params["limit"]]
            return {"data": part, "metadata": {"total_elements": len(feed)}}

    del bot.fetch  # заготовка подменяет обход целиком, а проверяем как раз его
    monkeypatch.setattr(olx, "parse_offer", lambda offer, key: offer)
    monkeypatch.setattr(bot_mod, "fetch_source", lambda source, fetcher, search, relay, channel: olx.fetch(Net(), search))


def test_price_drop_below_known_is_sent(bot, monkeypatch):
    feed = [lot(n, age=n * 60, raw={"user_id": n}) for n in range(1, 31)]
    wire(bot, monkeypatch, feed)
    running(bot)
    feed[20] = lot(21, price=2_000_000, age=21 * 60, raw={"user_id": 21})
    assert bot.tick("olx") == 1


def test_new_found_by_page_search_still_comes(bot, monkeypatch):
    feed = [lot(n, age=n * 60 + 9999, raw={"user_id": n}) for n in range(1, 5)]
    wire(bot, monkeypatch, feed)
    running(bot)
    fresh = [lot(100 + n, price=3_000_000 + n, raw={"user_id": 100 + n}) for n in range(10)]
    for item in fresh:
        bot.db.upsert_listing(item.to_row(), item.title.lower(), 1.0)
    feed[:0] = fresh
    assert sum(bot.tick("olx") for _ in range(3)) == 10


def test_known_means_seen_by_every_twin(bot):
    """Две подписки делят один запрос: знакомое первой ещё не знакомо второй."""
    first = running(bot)
    bot.mark(first, lot(1), False)
    row = bot.db.conn.execute("SELECT * FROM subs WHERE id=?", (first,)).fetchone()
    assert bot._known(lot(1), [row])
    say(bot, "/new iphone 13")
    bot.db.execute("UPDATE subs SET active=1")
    twins = bot.twins(row, "olx")
    assert len(twins) == 2 and not bot._known(lot(1), twins)


def test_avito_is_not_hurried(bot):
    assert bot.hot_gap("avito") >= 60
    assert bot.hot_gap("olx") == bot_mod.FRESH_GAP
