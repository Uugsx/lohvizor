"""«/new iphone 13 б/у»: состояние из запроса становится фильтром, а не словом поиска."""
import pytest

from lotvizor.bot import split_condition

from .test_bot import say


@pytest.mark.parametrize(("text", "result"), [
    ("iphone 13 б/у", ("iphone 13", "used")),
    ("iphone 13 бу", ("iphone 13", "used")),
    ("iphone 13 новый", ("iphone 13", "new")),
    ("iphone 13 yangi 128", ("iphone 13 128", "new")),
    ("iphone 13 used", ("iphone 13", "used")),
    ("iphone 13", ("iphone 13", "")),
    ("б/у", ("б/у", "")),                       # кроме состояния искать нечего
    ("new balance 574", ("new balance 574", "")),
    ("iphone 13 новый и б/у", ("iphone 13 новый и б/у", "")),
    ("iphone 13 бумажник", ("iphone 13 бумажник", "")),
])
def test_split_condition(text, result):
    assert split_condition(text) == result


def test_new_sets_condition(bot):
    say(bot, "/new iphone 13 б/у до 5 млн сум")
    sub = bot.db.conn.execute("SELECT * FROM subs ORDER BY id DESC").fetchone()
    assert sub["query"] == "iphone 13"
    assert sub["condition"] == "used"
    assert sub["price_max"] == 5_000_000
