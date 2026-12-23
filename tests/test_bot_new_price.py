"""Цена прямо в запросе: «/new iphone 13 до 5 млн сум» становится фильтром, а не словами поиска."""
import pytest

from lohvizor.bot import split_price

from .test_bot import CHAT, say


@pytest.mark.parametrize(("text", "query", "price"), [
    ("iphone 13 до 5 млн сум", "iphone 13", (None, 5e6, "UZS")),
    ("iphone 13 от 3 до 5 млн", "iphone 13", (3e6, 5e6, "UZS")),
    ("macbook air under 800 usd", "macbook air", (None, 800, "USD")),
    ("iphone 13 до 500$", "iphone 13", (None, 500, "USD")),
    ("ps5 от 4 млн", "ps5", (4e6, None, "UZS")),
    ("iphone 15 pro max до 1.5 млн", "iphone 15 pro max", (None, 1.5e6, "UZS")),
])
def test_price_is_split_off(text, query, price):
    assert split_price(text, "UZS") == (query, price)


@pytest.mark.parametrize("text", [
    "iphone 13 128",             # число без «до/от»: модель или память
    "запчасти от 2010 camry",    # после числа снова слова
    "пульт от телевизора",
    "iphone 13 до 2025 года",
    "до 5 млн",                  # без слов для поиска нечего искать
])
def test_other_numbers_stay_in_query(text):
    assert split_price(text, "UZS") == (text, None)


def test_new_with_price_sets_filter(bot):
    bot.cfg.sources = ["olx"]
    say(bot, "/new iphone 13 до 5 млн сум")
    sub = bot.db.conn.execute("SELECT * FROM subs ORDER BY id DESC").fetchone()
    assert (sub["query"], sub["price_min"], sub["price_max"], sub["price_cur"]) == ("iphone 13", None, 5e6, "UZS")
    assert sub["chat_id"] == CHAT


def test_price_without_currency_uses_home_country(bot):
    """Несколько площадок, валюта не названа: берём валюту страны пользователя, а не рубли."""
    from .test_bot import press

    bot.cfg.home, bot.cfg.sources = "UZ", ["olx", "avito"]
    say(bot, "/new iphone 13 до 5 млн")
    sub = bot.db.conn.execute("SELECT * FROM subs ORDER BY id DESC").fetchone()
    assert (sub["price_max"], sub["price_cur"]) == (5e6, "UZS")
    press(bot, f"s:{sub['id']}:price")
    say(bot, "от 3 млн")
    sub = bot.db.conn.execute("SELECT * FROM subs WHERE id=?", (sub["id"],)).fetchone()
    assert (sub["price_min"], sub["price_cur"]) == (3e6, "UZS")


@pytest.mark.parametrize("text", [
    "iphone 13 pro max 256",               # «max» тут модель, а не «не дороже»
    "xiaomi redmi note 12 pro from 2023",  # год
    "iphone до 5",                         # 5 сумов не цена
    "iphone 13 от 1 до 2",
])
def test_model_words_and_small_numbers_stay(text):
    assert split_price(text, "UZS") == (text, None)


def test_price_follows_chosen_currency(bot):
    """На странице выбрано «Цены в рублях»: бот пишет и понимает суммы в них же, хотя страна Узбекистан."""
    bot.cfg.home, bot.cfg.sources = "UZ", ["olx"]
    assert bot.home_cur() == "UZS"
    bot.cfg.cur = "RUB"
    assert bot.home_cur() == bot.default_cur(["olx"]) == "RUB"
    assert "₽" in bot.cash(5000)
