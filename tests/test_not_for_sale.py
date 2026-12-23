"""«Куплю», «ищу», муляжи и подделки не попадают ни в сравнение цен, ни в слежение."""
import pytest

from lohvizor.compare import for_sale, relevant

from .test_bot import lot, running


@pytest.mark.parametrize("title", [
    "Куплю iPhone 13", "Скупка iPhone 13 дорого", "Ищу iPhone 13", "Suche iPhone 13", "Szukam iPhone 13",
    "Compro iPhone 13", "iPhone 13 sotib olaman", "iPhone 13 муляж", "iPhone 13 реплика", "iPhone 13 Fake",
])
def test_not_for_sale(title):
    assert not for_sale(title)
    assert not relevant(title, "iphone 13", [])


@pytest.mark.parametrize("title", ["iPhone 13 128 отличный", "Besuche mich iPhone 13", "iPhone 13 пищу"])
def test_ordinary_listing_stays(title):
    assert for_sale(title)


def test_bot_skips_wanted_ads(bot):
    running(bot)
    bot.feed = [lot(1, title="Куплю iPhone 13 дорого"), lot(2, title="iPhone 13 128GB")]
    assert bot.tick("olx") == 1
