"""Слежение за «iphone 13» не присылает iPhone 13 Pro Max и mini, как и сравнение цен."""
import pytest

from .test_bot import lot, running


@pytest.mark.parametrize(("title", "sent"), [
    ("iPhone 13 128GB", 1),
    ("iPhone 13 Pro Max 256GB", 0),
    ("iPhone 13 mini", 0),
])
def test_bot_respects_model_line(bot, title, sent):
    running(bot, "iphone 13")
    bot.feed = []
    bot.tick("olx")
    bot.tg.calls.clear()
    bot.feed = [lot(1, title=title)]
    bot.tick("olx")
    assert len(bot.tg.cards()) == sent


def test_pro_watch_gets_pro(bot):
    running(bot, "iphone 13 pro")
    bot.feed = []
    bot.tick("olx")
    bot.tg.calls.clear()
    bot.feed = [lot(1, title="iPhone 13 Pro 256GB"), lot(2, title="iPhone 13 Pro Max")]
    bot.tick("olx")
    assert len(bot.tg.cards()) == 1
