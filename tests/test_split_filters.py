"""Цена, состояние и город в конце запроса: порядок слов не важен."""
from __future__ import annotations

import sys
from itertools import permutations

import pytest

from lohvizor import compare, server
from lohvizor.bot import split_filters

from .test_bot import CHAT
from .test_server import yaml_cfg

PRICE = (None, 5e6, "UZS")


@pytest.mark.parametrize("words", list(permutations(["до 5 млн сум", "ташкент", "б/у"])))
def test_any_order(words):
    assert split_filters("iphone 13 " + " ".join(words)) == ("iphone 13", PRICE, "used", "ташкент")


@pytest.mark.parametrize(("text", "result"), [
    ("iphone 13", ("iphone 13", None, "", "")),
    ("iphone 13 до 5 млн сум б/у", ("iphone 13", PRICE, "used", "")),
    ("iphone 13 б/у 5 mln gacha", ("iphone 13", PRICE, "used", "")),
    ("camry от 2010", ("camry от 2010", None, "", "")),
    ("new balance 574", ("new balance 574", None, "", "")),
])
def test_other_queries(text, result):
    assert split_filters(text, "UZS") == result


def test_filled_city_field_wins():
    assert split_filters("iphone 13 ташкент", city=False) == ("iphone 13 ташкент", None, "", "")


def test_new_keeps_price_before_condition(bot):
    bot.handle({"message": {"text": "/new iphone 13 до 5 млн сум ташкент б/у", "chat": {"id": int(CHAT)}}})
    sub = bot.db.conn.execute("SELECT * FROM subs ORDER BY id DESC").fetchone()
    assert (sub["query"], sub["price_max"], sub["price_cur"]) == ("iphone 13", 5e6, "UZS")
    assert (sub["condition"], sub["city"]) == ("used", "ташкент")


def test_compare_command_drops_filters_from_name(bot, monkeypatch):
    asked = []

    def run(*args, city="", **kw):
        asked.append((args[5], city))
        return {"query": args[5], "markets": [], "links": []}
    monkeypatch.setattr(compare, "run", run)
    bot.compare(CHAT, "iphone 13 до 5 млн сум ташкент б/у")
    assert asked == [("iphone 13", "ташкент")]


@pytest.mark.skipif(sys.platform == "win32", reason="на Windows права устроены иначе")
@pytest.mark.parametrize("mode", [0o600, 0o644])
def test_save_keeps_file_mode(tmp_path, mode):
    path = yaml_cfg(tmp_path)
    path.chmod(mode)
    app = server.create_app(str(path)).lohvizor
    app.save_yaml({"lang": "ru"})
    assert path.stat().st_mode & 0o777 == mode
    app.db.close()
