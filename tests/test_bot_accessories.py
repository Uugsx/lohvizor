"""Слежение за товаром не присылает чехлы и стёкла к нему, а слежение за чехлом присылает."""
from .test_bot import lot, running


def test_watch_skips_cases_for_the_item(bot):
    running(bot, "iphone 13")
    bot.feed = [lot(1, title="Чехол для iPhone 13"), lot(2, title="Защитное стекло iPhone 13"),
                lot(3, title="iPhone 13 128GB")]
    assert bot.tick("olx") == 1


def test_watch_for_a_case_gets_cases(bot):
    running(bot, "чехол iphone 13")
    bot.feed = [lot(1, title="Чехол для iPhone 13")]
    assert bot.tick("olx") == 1
