"""Охота: бот присылает только то, что можно перепродать на той же площадке с заданной прибылью."""
import sqlite3

import pytest

from lohvizor import bot as bot_mod
from lohvizor.db import Db

from . import test_watch_input
from .test_bot import CHAT, lot, press, say

web = test_watch_input.web  # та же страница с подключённым ботом


def seller(n, **kw):
    return lot(n, raw={"user_id": n}, age=99999, **kw)


def market(count=8, price=3_000_000, start=100, **kw):
    return [seller(start + n, price=price, **kw) for n in range(count)]


def hunt(b, query="iphone 13 до 5 млн сум", gain="500 тыс сум"):
    say(b, f"/hunt {query}")
    say(b, gain)
    sid = b.db.conn.execute("SELECT MAX(id) m FROM subs").fetchone()["m"]
    press(b, f"s:{sid}:src.avito")
    press(b, f"s:{sid}:on")
    b.tg.calls.clear()
    return sid


def urls(b):
    return [c["reply_markup"]["inline_keyboard"][0][0]["url"].rsplit("/", 1)[1] for c in b.tg.cards()]


def test_only_profitable_and_at_once(bot):
    bot.feed = [seller(1, price=2_300_000), seller(2, price=2_800_000), seller(3, price=2_200_000, description="Разбит экран"), *market()]
    hunt(bot)
    assert bot.tick("olx") == 1  # уже выложенное тоже приходит, старое слежение его бы пропустило
    card = bot.tg.cards()[0]
    text = card.get("text") or card["caption"]
    assert "🎯 Охота" in text
    assert "💰 перепродать" in text
    assert "оценка надёжная, похожих: 9" in text
    assert bot.tick("olx") == 0


def test_best_first_and_budget(bot):
    bot.feed = [seller(1, price=2_300_000), seller(2, price=2_100_000), seller(3, price=2_200_000), *market(12)]
    hunt(bot, "iphone 13 до 2250 тыс сум")
    bot.tick("olx")
    assert urls(bot) == ["2", "3"]  # первая не влезает в бюджет, но рынок считается по всем


def test_fits_later_when_market_is_known(bot):
    bot.feed = [seller(1, price=2_300_000)]
    hunt(bot)
    assert bot.tick("olx") == 0  # сравнить не с чем
    bot.feed = [seller(1, price=2_300_000), *market()]
    assert bot.tick("olx") == 1
    bot.tg.calls.clear()
    bot.feed = [seller(5, price=2_300_000)]  # рынок помнится по прошлым обходам
    assert bot.tick("olx") == 1


def test_models_are_not_mixed(bot):
    bot.feed = [*market(8, 3_000_000), *market(8, 9_000_000, 200, title="iPhone 16 128GB")]
    hunt(bot, "iphone")
    assert bot.tick("olx") == 0


def test_unknown_model_and_bait_are_skipped(bot):
    bot.feed = [*market(8, 6_000_000), seller(1, title="iPhone XR 128GB", price=1_500_000), seller(2, price=600_000),
                seller(3, title="Dacha, iPhone 13, hammam", price=4_000_000)]
    hunt(bot, "iphone")
    assert bot.tick("olx") == 0


def test_turn_on_and_off_by_button(bot):
    say(bot, "/new iphone 13 до 5 млн сум")
    sid = bot.db.conn.execute("SELECT MAX(id) m FROM subs").fetchone()["m"]
    press(bot, f"s:{sid}:gain")
    say(bot, "ерунда")
    assert "Не понял сумму" in bot.tg.calls[-1][1]["text"]
    say(bot, "300 тыс сум")
    assert bot.sub(CHAT, str(sid))["gain"] == pytest.approx(300_000)
    assert "🎯 охота: прибыль от" in bot_mod.sub_text(bot.sub(CHAT, str(sid)))
    press(bot, f"s:{sid}:gain")
    say(bot, "0")
    assert bot.sub(CHAT, str(sid))["gain"] is None
    assert bot.sub(CHAT, str(sid))["price_max"] == 5_000_000


def test_page_keeps_hunt_next_to_watch(web):
    body = {"query": "iphone 13", "sources": ["olx"], "price_max": 5_000_000, "price_cur": "UZS"}
    web.post("/api/watch", json=body)
    assert not web.post("/api/watch", json={**body, "gain": 500_000}).json()["existed"]
    assert web.post("/api/watch", json={**body, "gain": 700_000}).json()["existed"]
    assert [w["gain"] for w in web.get("/api/watch").json()] == [700_000, None]


def test_old_base_gets_the_column(tmp_path):
    path = tmp_path / "old.sqlite3"
    Db(path).close()
    with sqlite3.connect(path) as conn:
        conn.execute("ALTER TABLE subs DROP COLUMN gain")
        conn.execute("INSERT INTO subs (chat_id, query) VALUES ('1', 'iphone')")
    for _ in range(2):
        db = Db(path)
        assert db.conn.execute("SELECT query, gain FROM subs").fetchone()["gain"] is None
        db.close()


def test_portal_is_not_judged_as_a_console(bot):
    """«playstation 5»: Portal — планшет, а не консоль, его цена рынок консолей не сбивает."""
    bot.feed = [
        lot(1, title="PlayStation 5 Slim 1TB, как новый", price=2_300_000, raw={"user_id": 1}, age=99999),
        lot(2, title="PlayStation 5 PS5 Portal Remote Player", price=900_000, raw={"user_id": 2}, age=99999),
        *(lot(100 + n, title=f"PlayStation 5 Slim {n}", price=3_000_000 + n * 5_000, raw={"user_id": 9}, age=99999)
          for n in range(8)),
    ]
    hunt(bot, query="playstation 5", gain="500 тыс сум")
    bot.tick("olx")
    got = urls(bot)
    assert "1" in got  # консоль дешевле рынка — находка
    assert "2" not in got  # Portal дешёвый всегда, но это другой товар


def test_portal_does_not_lower_the_console_sell_price(tmp_path):
    """Две консоли и Portal: без отделения портала медиана падает вдвое и находка «богатеет»."""
    from lohvizor.hunt import fitting

    from .test_smoke import StubFx, make_cfg

    cfg = make_cfg(tmp_path)
    db = Db(cfg.db)
    lots = [lot(1, title="PlayStation 5 Slim", price=6_500_000, raw={"user_id": 1}, age=99999),
            *(lot(10 + n, title=f"PlayStation 5 Slim {n}", price=9_000_000 + n * 100_000,
                  raw={"user_id": 9}, age=99999) for n in range(6)),
            lot(4, title="PlayStation 5 PS5 Portal Remote Player", price=3_000_000, raw={"user_id": 4}, age=99999)]
    out = fitting(cfg, db, StubFx(), "olx", list(lots), "playstation 5", [], 0.0, lambda x: True)
    assert 55_000 < out["olx:1"]["sell_rub"] < 62_000  # портал цену консоли не тянет: 9 000 000 сум
    assert "olx:4" not in out  # портал стоит ровно столько же, сколько его собственный рынок
    db.close()
