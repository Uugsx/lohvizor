"""Бот не перечисляет полсотни площадок, когда начинает сравнение."""
from lohvizor import sources
from lohvizor.i18n import english

from .test_bot import CHAT, say


def test_many_sites_are_counted_not_listed(bot, monkeypatch):
    monkeypatch.setattr(type(bot), "compare", lambda self, chat, query: None)
    bot.cfg.sources = list(sources.REGISTRY)[:12]
    say(bot, "/compare iphone 13")
    text = [p["text"] for m, p in bot.tg.calls if m == "sendMessage" and p["chat_id"] == CHAT][-1]
    assert text == "Сравниваю цены, площадок: 12. Это займёт до минуты…"
    assert english(text) == "Comparing prices on 12 sites. This takes up to a minute…"


def test_few_sites_are_named(bot, monkeypatch):
    monkeypatch.setattr(type(bot), "compare", lambda self, chat, query: None)
    bot.cfg.sources = ["olx", "avito"]
    say(bot, "/compare iphone 13")
    text = [p["text"] for m, p in bot.tg.calls if m == "sendMessage"][-1]
    assert text.startswith("Сравниваю: OLX")


def test_absurd_market_is_dropped():
    from lohvizor import compare

    class X:
        title = "iPhone 17"
    good, bad = [(X(), 107_000.0 + i) for i in range(4)], [(X(), 22e9 + i) for i in range(4)]
    out = compare.align({"ozon": good, "mvideo": bad}, lambda t: True)
    assert out["ozon"] == good and out["mvideo"] == []
