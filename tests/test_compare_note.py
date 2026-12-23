"""Бот не перечисляет полсотни площадок, когда начинает сравнение."""
from lotvizor import sources
from lotvizor.i18n import english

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
