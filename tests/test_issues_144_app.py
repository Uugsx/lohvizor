"""Пункты 151-177: поиск обмена, расчёт, страница и бот."""
from __future__ import annotations

import threading
import time
from datetime import UTC, datetime, timedelta

import pytest

from lohvizor import bot as bot_module
from lohvizor import cities, sources, swap
from lohvizor.db import Db

from . import test_bot, test_watch_input
from .test_smoke import StubFx, make_cfg
from .test_swap import MINE, lot, market, search

web = test_watch_input.web


def ids(rows):
    return sorted(r["lot"]["ext_id"] for r in rows)


def ago(days):
    return (datetime.now(UTC) - timedelta(days=days)).isoformat()


def job(web, body):
    jid = web.post("/api/swap", json=body).json()["job"]
    for _ in range(200):
        got = web.get(f"/api/job/{jid}").json()
        if got["state"] != "running":
            return got
        time.sleep(0.03)
    raise AssertionError("обмен не закончился")


def test_151_no_price_is_a_guess(tmp_path, monkeypatch):
    out = search(tmp_path, monkeypatch, [*market(), lot(1, "iPhone 15 128GB синий", None, "", raw={"swap": True}), lot(2, "iPhone 15 128GB белый", 44_000, "Обмен")])
    deals = {r["lot"]["ext_id"]: r["deal"] for r in out["ready"]}
    assert deals["1"]["guess"] and deals["1"]["ask_rub"] == 0 and not deals["2"]["guess"]
    assert not swap.settle(30_000, None, 45_000, "you", 5_000)["guess"]  # сумму продавец назвал сам


def test_153_old_lots_are_left_out(tmp_path, monkeypatch):
    items = [*market(), lot(1, "iPhone 15 128GB синий", 44_000, "Обмен", published_at=ago(109)), lot(2, "iPhone 15 128GB белый", 44_000, "Обмен", published_at=ago(5)), lot(3, "iPhone 15 128GB алый", 44_000, "Обмен")]
    first = search(tmp_path, monkeypatch, items)
    again = search(tmp_path, monkeypatch, [])  # те же, но уже из базы
    for out in (first, again):
        assert ids(out["ready"]) == ["2", "3"] and out["stale"] == 1


def test_154_mark_survives_the_database(tmp_path, monkeypatch):
    items = [*market(), lot(1, "iPhone 15 128GB синий", None, "Отличный", raw={"swap": True})]
    assert ids(search(tmp_path, monkeypatch, items)["ready"]) == ["1"]
    assert ids(search(tmp_path, monkeypatch, [])["ready"]) == ["1"]


def test_157_extra_wishes_are_named(web, monkeypatch):
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(market()))
    done = job(web, {"mine": MINE, "want": "iPhone 15, PS5; Steam Deck, MacBook Air M2", "sources": ["olx"]})
    assert done["result"]["want"] == ["iPhone 15", "PS5", "Steam Deck"] and done["result"]["skipped"] == ["MacBook Air M2"]


@pytest.mark.parametrize("body", [{"mine_rub": 1e30}, {"mine_rub": 0.4}, {"mine": "128"}, {"sources": ["olx", "avito"]}])
def test_159_crooked_input(web, body):
    answer = web.post("/api/swap", json={"mine": MINE, "sources": ["olx"], **body})
    assert answer.status_code == 422 and answer.json()["detail"]


def test_159_recount_limits(web):
    for value in (1e30, 0.4, 0):
        assert web.post("/api/swap/recount", json={"mine_rub": value, "rows": []}).status_code == 422


def test_160_unknown_city(tmp_path, monkeypatch):
    assert not search(tmp_path, monkeypatch, market(), city="Атлантида")["city_known"]
    assert search(tmp_path, monkeypatch, market(), city="Ташкент")["city_known"] and cities.known("Ташкент")


def test_162_bot_card_has_the_math(bot):
    for item in market():
        bot.db.upsert_listing(item.to_row(), item.title.lower(), StubFx().to_rub(item.price, item.currency))
    lines = bot.swap_deal(MINE, lot(1, "iPhone 15 128GB", None, "Обмен", raw={"swap": True}))
    assert lines[0].startswith("📊 обычно стоит около") and lines[1].startswith("⚖️ доплатишь около")
    assert bot.swap_deal(MINE, lot(2, "Диван", None, "Обмен")) == []


def test_165_stop_does_not_wait_for_every_request(tmp_path, monkeypatch):
    cfg, calls, halt = make_cfg(tmp_path), [], threading.Event()

    class Stop(BaseException):
        pass

    def slow(key, *a, **k):
        calls.append(key)
        halt.set()
        time.sleep(0.5)
        return iter(())

    def note(text):
        if halt.is_set():
            raise Stop

    monkeypatch.setattr(sources, "fetch", slow)
    began = time.monotonic()
    with pytest.raises(Stop):
        swap.run(cfg, Db(cfg.db), StubFx(), None, None, MINE, ["iPhone 15", "PS5"], ["olx"], note=note, halted=halt.is_set)
    assert time.monotonic() - began < 1.5
    time.sleep(0.6)
    assert len(calls) == 1  # следующие запросы не ушли


def test_172_those_who_want_other_things_are_apart(tmp_path, monkeypatch):
    items = [*market(), lot(1, "iPhone 15 128GB синий", 44_000, "Обмен на диван"), lot(2, "iPhone 15 128GB белый", 44_000, "Обмен на iPhone 13")]
    out = search(tmp_path, monkeypatch, items)
    assert ids(out["ready"]) == ["2"] and ids(out["other"]) == ["1"]


def test_173_odd_own_price(tmp_path, monkeypatch):
    items = [*market(), lot(1, "iPhone 15 128GB синий", 44_000, "Обмен")]
    huge = search(tmp_path, monkeypatch, items, mine_rub=50_000_000)
    assert huge["mine"]["odd"] and not huge["ready"] and ids(huge["crumbs"])[0] == "1" and {r["group"] for r in huge["crumbs"]} == {"ready", "silent"}
    assert not search(tmp_path, monkeypatch, items, mine_rub=33_000)["mine"]["odd"]


def test_174_letter_in_the_sellers_language():
    assert swap.letter("UZ") == () and "tauschen" in swap.letter("AT")[0] and "zamieni" in swap.letter("PL")[0] and swap.letter("US") == swap.LETTERS["EN"]
    for form in swap.LETTERS.values():
        assert len(form) == 5 and "{mine}" in form[0] and "{theirs}" in form[0] and "{sum}" in form[1] and "{sum}" in form[2]


def test_175_watch_asks_with_every_word(bot, monkeypatch):
    assert swap.watch_texts(f"обмен {MINE}", MINE, "olx") == [f"обмен {MINE}", f"obmen {MINE}"] and swap.watch_texts("iPhone 15", MINE, "olx") == ["iPhone 15"]
    asked = []
    monkeypatch.setattr(bot_module, "fetch_source", lambda key, fetcher, query, *a: asked.append(query.query) or iter([lot(len(asked), "PS5", 1000)]))
    bot.db.execute("INSERT INTO subs (chat_id, query, source, swap, active, started) VALUES (?,?,?,?,1,0)", (test_bot.CHAT, f"обмен {MINE}", "olx", MINE))
    sub = bot.db.conn.execute("SELECT * FROM subs ORDER BY id DESC").fetchone()
    assert len(bot_module.Bot.fetch(bot, sub, "olx")) == 2 and [a.split()[0] for a in asked] == ["обмен", "obmen"]


@pytest.mark.parametrize(("text", "give", "queries", "city"), [
    ("/swap iphone 13 128 на iphone 15", "iphone 13 128", ["iphone 15"], ""), ("/swap iphone 13", "iphone 13", ["обмен iphone 13"], ""),
    ("обмен iPhone 13", "iPhone 13", ["обмен iPhone 13"], ""), ("Меняю iphone 13 на ps5, xbox series x", "iphone 13", ["ps5", "xbox series x"], ""),
    ("/swap iphone 13 на iphone 15 ташкент", "iphone 13", ["iphone 15"], "ташкент"),
])
def test_177_swap_from_the_chat(bot, text, give, queries, city):
    before = bot.db.conn.execute("SELECT COALESCE(MAX(id), 0) m FROM subs").fetchone()["m"]
    bot.handle({"message": {"chat": {"id": test_bot.CHAT}, "text": text}})
    subs = bot.db.conn.execute("SELECT * FROM subs WHERE id>? ORDER BY id", (before,)).fetchall()
    assert [(s["swap"], s["query"], s["city"]) for s in subs] == [(give, q, city) for q in queries]
    shown = bot_module.sub_text(subs[0])
    assert "отдаю" in shown and "хочу" in shown and "любая" not in shown and "продавец" not in shown
    count = len(subs)
    bot.handle({"message": {"chat": {"id": test_bot.CHAT}, "text": text}})
    assert bot.db.conn.execute("SELECT COUNT(*) c FROM subs WHERE id>?", (before,)).fetchone()["c"] == count  # второй раз не заводим


def test_177_help_and_empty(bot):
    assert "/swap" in bot_module.HELP and "swap" in dict(bot_module.COMMANDS)
    before = bot.db.conn.execute("SELECT COUNT(*) c FROM subs").fetchone()["c"]
    for text in ("/swap", "до 5 млн", "/swap 128"):
        bot.handle({"message": {"chat": {"id": test_bot.CHAT}, "text": text}})
    assert bot.db.conn.execute("SELECT COUNT(*) c FROM subs").fetchone()["c"] == before


def test_151_car_is_priced_by_neighbour_years():
    cars = [(lot(n, title, 800_000 + n, raw={"year": year}), 800_000.0 + n) for n, (title, year) in enumerate([("Cobalt 1 позиция", 2020), ("Кобальт 2021 автомат", 0), ("Cobalt sotiladi", 2019), ("Cobalt 2012", 0), ("Cobalt full", 2025)])]
    cars += [(lot(90, "Cobalt 2020 колёса", 5_000), 5_000.0)]
    assert swap.usual(cars, "Chevrolet Cobalt 2020")["count"] == 3 and swap.usual(cars[:2], "Chevrolet Cobalt 2020") is None
