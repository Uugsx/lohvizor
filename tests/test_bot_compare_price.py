"""«/compare iphone 13 до 5 млн сум»: цена отрезается от запроса, иначе площадки не находят ничего."""
from lohvizor import sources

from .test_bot import CHAT
from .test_platforms import lots


def test_compare_ignores_price_in_query(bot, monkeypatch):
    bot.cfg.sources = ["olx", "avito"]
    asked = []

    def fetch(key, fetcher, search, *a, **k):
        asked.append(search.query)
        return iter(lots(key, [10000, 11000, 12000] if key == "olx" else [30000, 31000, 32000]))

    monkeypatch.setattr(sources, "fetch", fetch)
    bot.compare(CHAT, "iphone 13 до 5 млн сум")
    assert set(asked) == {"iphone 13"}
    text = bot.tg.calls[-1][1]["text"]
    assert "OLX.uz: 11 000 ₽" in text
    assert "Цену из запроса не учитывал" in text
