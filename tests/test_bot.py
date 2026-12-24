from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from lohvizor import bot as bot_mod
from lohvizor import engine, server
from lohvizor.bot import Bot, matches, parse_price, phones, published_ts
from lohvizor.config import Search
from lohvizor.db import Db, fresh_since
from lohvizor.models import Listing
from lohvizor.normalize import title_has
from lohvizor.sources import avito, olx

from .test_server import yaml_cfg
from .test_smoke import StubFx, StubNotifier, make_cfg

CHAT = "42"


class FakeTg:
    def __init__(self):
        self.calls = []
        self.fail = None

    def call(self, method, payload=None, timeout=20):
        self.calls.append((method, payload or {}))
        if self.fail and method.startswith("send"):
            return self.fail
        return {"ok": True, "result": {}}

    def cards(self):
        out = [p for m, p in self.calls if m in ("sendMessage", "sendPhoto")
               and any("url" in b for row in (p.get("reply_markup") or {}).get("inline_keyboard", [])
                       for b in row)]
        self.calls.clear()
        return out


def lot(ext_id, title="iPhone 13 128GB", price=3_000_000, age=0, **kw):
    kw.setdefault("raw", {"user_id": 7})
    return Listing(source="olx", ext_id=str(ext_id), title=title, url=f"https://olx.uz/{ext_id}?x=1",
                   price=price, currency="UZS", city="Ташкент",
                   published_at=str((time.time() - age) * 1000), **kw)


def say(b, text, chat=CHAT):
    b.handle({"update_id": 1, "message": {"text": text, "chat": {"id": int(chat)}}})


def press(b, data, chat=CHAT):
    b.handle({"update_id": 1, "callback_query": {"id": "q", "data": data, "message": {
        "message_id": 5, "chat": {"id": int(chat)}}}})


def running(b, query="iphone 13"):
    say(b, f"/new {query}")
    sid = b.db.conn.execute("SELECT MAX(id) m FROM subs").fetchone()["m"]
    press(b, f"s:{sid}:src.avito")  # остаётся olx
    press(b, f"s:{sid}:on")
    b.tick("olx")
    b.tg.calls.clear()
    return sid


@pytest.mark.parametrize(("text", "want"), [
    ("5000-12000", (5000, 12000, "RUB")),
    ("5-12 млн сум", (5e6, 12e6, "UZS")),
    ("500 тыс - 1,5 млн сум", (5e5, 1.5e6, "UZS")),
    ("до 12.000", (None, 12000, "RUB")),
    ("от 5 000 руб", (5000, None, "RUB")),
    ("0", (None, None, "RUB")),
])
def test_parse_price(text, want):
    assert parse_price(text) == want


def test_text_helpers():
    assert phones("звони +998 90 123-45-67 или 8 (912) 345-67-89, id 123456789012") \
        == ["+998901234567", "+79123456789"]
    assert title_has("Айфон 13 Pro 128 гб", "iphone 13 128")
    assert not title_has("iPhone 14 130", "iphone 13")
    assert published_ts("1766400000000") == 1766400000
    assert published_ts("2026-12-22T00:00:00+05:00") == published_ts("2026-12-21T19:00:00+00:00")
    assert published_ts("вчера") is None
    assert " ".join(bot_mod.plain("a<br />b &amp; c").split()) == "a b & c"


def test_first_pass_silent_then_only_new(bot):
    bot.feed = [lot(1)]
    running(bot)
    bot.feed = [lot(2), lot(1), lot(3, age=9999), lot(4, title="Samsung S21")]
    assert bot.tick("olx") == 1
    card = bot.tg.cards()[0]
    assert "iPhone 13" in card["text"]
    assert card["reply_markup"]["inline_keyboard"][0][0]["url"] == "https://olx.uz/2"
    assert bot.tick("olx") == 0


def test_price_drop(bot):
    bot.feed = [lot(1)]
    running(bot)
    bot.feed = [lot(1, price=2_950_000)]
    assert bot.tick("olx") == 0
    bot.feed = [lot(1, price=2_800_000)]  # накопилось больше 3% от исходной
    assert bot.tick("olx") == 1
    assert "снижена" in bot.tg.cards()[0]["text"]
    assert bot.tick("olx") == 0


def test_same_listing_sent_once_per_chat(bot):
    running(bot)
    running(bot, "iphone")
    bot.feed = [lot(1)]
    assert bot.tick("olx") == 1


def test_network_failure_retries_but_bad_request_does_not(bot):
    running(bot)
    bot.feed = [lot(1)]
    bot.tg.fail = {"ok": False, "error_code": 0}
    assert bot.tick("olx") == 0
    bot.tg.fail = {"ok": False, "error_code": 400}
    assert bot.tick("olx") == 1
    assert bot.tick("olx") == 0


def test_burst_is_split(bot):
    running(bot)
    bot.feed = [lot(i) for i in range(15)]
    assert [bot.tick("olx") for _ in range(3)] == [10, 5, 0]


def test_photo_falls_back_to_text(bot):
    running(bot)
    bot.feed = [lot(1, images=["https://img/1"])]
    call = bot.tg.call
    bot.tg.call = lambda m, p=None, t=20: (call(m, p), {"ok": m != "sendPhoto"})[1]
    assert bot.tick("olx") == 1
    assert [m for m, _ in bot.tg.calls] == ["sendPhoto", "sendMessage"]


def test_hide_seller(bot):
    running(bot)
    bot.feed = [lot(1)]
    bot.tick("olx")
    press(bot, "hs:olx:1")
    bot.feed = [lot(2), lot(3, raw={"user_id": 8})]
    assert bot.tick("olx") == 1


def test_hidden_on_page_is_not_sent(bot):
    running(bot)
    bot.db.execute("INSERT INTO hidden (chat_id, key) VALUES ('', 'uid:olx:1')")
    bot.feed = [lot(1), lot(2, raw={"user_id": 8})]
    assert bot.tick("olx") == 1


def test_html_in_title_is_escaped(bot):
    running(bot)
    bot.feed = [lot(1, title="iPhone 13 <b>& co")]
    bot.tick("olx")
    assert "&lt;b&gt;&amp; co" in bot.tg.cards()[0]["text"]


def test_filters_dialog(bot):
    say(bot, "/new iphone 13")
    press(bot, "s:1:price")
    say(bot, "до 25000")
    press(bot, "s:1:stop")
    say(bot, "копия, pro")
    press(bot, "s:1:city")
    say(bot, "Ташкент, Москва")
    press(bot, "s:1:private")
    press(bot, "s:1:condition")
    sub = bot.sub(CHAT, "1")
    fx = StubFx()
    assert (sub["price_max"], sub["condition"], sub["private_only"]) == (25000, "new", 1)
    assert matches(sub, lot(1, condition="new"), fx)
    assert not matches(sub, lot(1, condition="used"), fx)
    assert not matches(sub, lot(1, condition="Б/у"), fx)  # площадки пишут состояние по-своему
    assert not matches(sub, lot(1, title="iPhone 13 б/у"), fx)
    assert not matches(sub, lot(1, is_business=True), fx)
    assert not matches(sub, lot(1, title="iPhone 13 Pro"), fx)
    assert not matches(sub, lot(1, price=9_000_000), fx)
    assert bot_mod.city_id(sub["city"], "olx") == 4
    assert bot_mod.city_id(sub["city"], "avito") == 637640


def test_strangers_have_no_access(bot):
    say(bot, "/new iphone", chat="99")
    assert not bot.tg.calls
    say(bot, "/start", chat="99")
    assert "99" in bot.tg.calls[0][1]["text"]
    running(bot)
    press(bot, "s:1:del", chat="99")
    assert bot.sub(CHAT, "1")


def test_deal_flow(bot):
    running(bot)
    bot.feed = [lot(1)]
    bot.tick("olx")
    press(bot, "work:olx:1")
    press(bot, "buy:olx:1")
    say(bot, "20000")
    press(bot, "sell:olx:1")
    say(bot, "31500")
    row = bot.db.deals()[0]
    assert (row["status"], row["buy_rub"], row["sell_rub"]) == ("sold", 20000, 31500)
    bot.tg.calls.clear()
    say(bot, "/deals")
    assert "+11 500 ₽" in bot.tg.calls[0][1]["text"]


def test_avito_request_sorted_by_date(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    b = Bot(cfg, Db(cfg.db), None, StubFx(), FakeTg(), {CHAT})
    say(b, "/new iphone 13")
    seen = {}

    def fetch(fetcher, search, relay=None, channel=""):
        seen.update(avito._relay_params(search), channel=channel)
        return iter([Listing(source="avito", ext_id="1", title="x", url="u", raw={"reserved": True})])
    monkeypatch.setattr(avito, "fetch", fetch)
    assert b.fetch(b.sub(CHAT, "1"), "avito") == []
    assert (seen["s"], seen["channel"]) == (104, "relay")


def test_stale_and_gone_listings_are_not_paired(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    db = Db(cfg.db)
    buy = lot(1)
    db.upsert_listing(buy.to_row(), "iphone 13 128g", 19000.0)
    sell = Listing(source="avito", ext_id="2", title=buy.title, url="u", price=55000, currency="RUB")
    db.upsert_listing(sell.to_row(), "iphone 13 128g", 55000.0)
    search = Search(name="t", query="iphone")

    def pairs(gone=None):
        return engine.pair_direction(cfg, db, StubFx(), StubNotifier(), search, "olx2avito",
                                     "olx", "avito", {"notified": 0}, gone)
    db.execute("UPDATE listings SET last_seen=? WHERE uid='olx:1'", (fresh_since(15),))
    assert pairs() == 0
    db.execute("UPDATE listings SET last_seen=? WHERE uid='olx:1'", (int(time.time()) - 7200,))
    monkeypatch.setattr(olx, "is_gone", lambda f, i, site: True)
    assert pairs(engine.gone_checker(db, None)) == 0
    assert db.get_listing("olx:1")["last_seen"] == 0
    db.upsert_listing(buy.to_row(), "iphone 13 128g", 19000.0)
    assert pairs(engine.gone_checker(db, None)) == 1


def test_web_status(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    app, client = api.lohvizor, TestClient(api)
    app.fx = StubFx()
    app.db.upsert_listing(lot(1).to_row(), "iphone 13 128g", 19000.0)
    pair = Listing(source="avito", ext_id="9", title="iPhone 13 128GB", url="https://avito.ru/9", price=55000, currency="RUB")
    app.db.upsert_listing(pair.to_row(), "iphone 13 128g", 55000.0)
    url = "/api/listing/olx%3A1/status"
    assert client.post(url, json={"status": "work"}).status_code == 200
    assert client.post(url, json={"status": "zzz"}).status_code == 422
    items = client.get("/api/analysis?min_margin=-9&min_profit=-999999").json()["items"]
    assert items[0]["buy"]["status"] == "work"
    assert client.get("/api/deals").json()[0]["uid"] == "olx:1"
    app.db.close()


def test_english_bot_has_no_russian_left(bot):
    """Проходим все экраны: в английском режиме кириллицы быть не должно."""
    import json
    import re

    from lohvizor import bot as module
    bot.cfg.lang, bot.cfg.home = "en", "US"
    running(bot)
    bot.feed = [lot(1)]
    bot.tick("olx")
    bot.show_commands()
    for text in ("/start", "/new", "/new iphone 13", "/list", "/deals", "/status", "/text", "/compare", "/hunt", "/hunt iphone 13", "чепуха", "500 usd", "/new !!!", "/compare !!!"):
        bot.handle({"message": {"chat": {"id": CHAT}, "text": text}})
    sub = bot.db.conn.execute("SELECT * FROM subs ORDER BY id DESC").fetchone()
    notes = [bot.on_button(CHAT, 1, f"s:{sub['id']}:{x}") for x in
             ("query", "price", "city", "stop", "source", "cc.US", "src.kijiji", "gain", "condition", "condition", "private", "on", "off", "show", "del", "show")]
    data = {"query": "iphone", "markets": [
        {"title": "Kijiji", "count": 5, "median_rub": 100, "min_rub": 50, "error": ""},
        {"title": "FINN", "count": 0, "error": ""}, {"title": "DBA", "count": 0, "error": "x"}],
        "links": [{"buy": "kijiji", "sell": "finn", "doubtful": True, "deal": {"profit_rub": 10, "route": "", "margin": 2}}]}
    bot.say(CHAT, module.compare_text(data, bot.cash))
    bot.call("answerCallbackQuery", {"text": "\n".join(n for n in notes if n)})
    sent = json.dumps(bot.tg.calls, ensure_ascii=False)
    left = sorted(set(re.findall(r'[^"\\]*[а-яА-Я][^"\\]*', sent)))
    assert not left, left



def test_slow_source_does_not_block_others(bot, monkeypatch):
    """Медленная площадка обходится в своём потоке, остальные не ждут её."""
    import threading
    running(bot)
    sid = bot.db.conn.execute("SELECT MAX(id) m FROM subs").fetchone()["m"]
    bot.db.execute("UPDATE subs SET source='olx,avito' WHERE id=?", (sid,))
    gate, done, slow = threading.Event(), threading.Event(), threading.Event()
    visited = []

    def tick(source):
        visited.append(source)
        if source == "avito":
            slow.set()
            gate.wait(10)  # Avito «висит», пока не отпустим
        else:
            done.set()
        return 0
    monkeypatch.setattr(bot, "tick", tick)
    stop = threading.Event()
    th = threading.Thread(target=bot.scan_loop, args=(stop,), daemon=True)
    th.start()
    assert slow.wait(10), "Avito так и не начали обходить"
    assert done.wait(10), "OLX ждал, пока закончится Avito"
    assert not gate.is_set()  # OLX закончил, пока Avito ещё висел
    gate.set()
    stop.set()
    th.join(10)
    assert set(visited) == {"olx", "avito"}  # площадки без подписок не обходятся


def test_failed_query_not_refetched_in_same_tick(bot):
    running(bot)
    running(bot)  # вторая подписка с тем же запросом
    calls = []

    def fetch(sub, source):
        calls.append(sub["id"])
        raise RuntimeError("timeout")
    bot.fetch = fetch
    assert bot.tick("olx") == 0
    assert len(calls) == 1
    assert "timeout" in bot.last_error["olx"]


def test_cards_to_one_chat_are_paced(bot, monkeypatch):
    """Параллельные обходы не шлют в один чат чаще раза в секунду."""
    naps = []
    monkeypatch.setattr(bot_mod.time, "sleep", naps.append)
    bot.send_gap = 1.0
    for _ in range(3):
        bot.pace(CHAT)
    bot.pace("other")
    assert len(naps) == 2  # первая карточка сразу, две следующие ждут, другой чат не ждёт
    assert naps[1] > naps[0] > 0.9
