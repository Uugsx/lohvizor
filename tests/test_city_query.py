"""«/new iphone 13 самарканд»: город в конце запроса становится фильтром города."""
import pytest

from lotvizor.bot import split_city

from .test_bot import say


@pytest.mark.parametrize(("text", "result"), [
    ("iphone 13 самарканд", ("iphone 13", "самарканд")),
    ("iphone 13 Tashkent", ("iphone 13", "Tashkent")),
    ("galaxy s23, бухара", ("galaxy s23", "бухара")),
    ("iphone 13 москва", ("iphone 13", "москва")),
    ("iphone 13 128", ("iphone 13 128", "")),
    ("ташкент", ("ташкент", "")),
])
def test_split_city(text, result):
    assert split_city(text) == result


def test_new_sets_city(bot):
    say(bot, "/new iphone 13 б/у самарканд")
    sub = bot.db.conn.execute("SELECT * FROM subs ORDER BY id DESC").fetchone()
    assert (sub["query"], sub["condition"], sub["city"]) == ("iphone 13", "used", "самарканд")


def test_city_after_price(bot):
    say(bot, "/new iphone 13 до 5 млн сум самарканд")
    sub = bot.db.conn.execute("SELECT * FROM subs ORDER BY id DESC").fetchone()
    assert (sub["query"], sub["price_max"], sub["city"]) == ("iphone 13", 5_000_000, "самарканд")
