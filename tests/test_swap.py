"""Обмен: что понял из объявления, кому подходит моя вещь, кто сколько доплачивает."""
from __future__ import annotations

import time

import pytest

from lohvizor import barter, bot, sources, swap
from lohvizor.db import Db
from lohvizor.models import Listing
from lohvizor.sources import olx

from . import test_watch_input
from .test_smoke import StubFx, make_cfg

MINE = "iPhone 13 128GB"
web = test_watch_input.web  # та же страница с подключённым ботом


@pytest.mark.parametrize(("title", "text", "wants", "pay"), [
    ("Xiaomi 15", "Обмен только на видеокарту.", "видеокарту", ""),
    ("Samsung S23", "Торг в личке. Обмен с моей доплатой. Доставкой не отправлю.", "", "them"),
    ("PS5 slim", "Есть обмен на Пс4 с вашей доплатой от 55тыс. Другие варианты обмена не рассматриваю", "Пс4", "you"),
    ("iPhone 13 Pro", "Торг, обмен с доплатой в обе стороны, так же и равноценный", "", "both"),
    ("Macbook Air", "Рассмотрю обмен как с моей, так и с вашей доплатой", "", "both"),
    ("iPhone 14 Pro Max", "Интересует исключительно бартер на iPhone 15 Pro", "iPhone 15 Pro", ""),
    ("Redmi Note 11 обмен на iphone 12", "в хорошем состоянии", "iphone 12", ""),
    ("Galaxy S23", "Obmen bor : Samsung S, Samsung Note, IPhone ga", "Samsung S, Samsung Note, IPhone", ""),
    ("Iphone 12 pro", "Obmen 12 pro yoki 13 ga", "12 pro yoki 13 ga", ""),
    ("IPhone 13 pro", "Ozidan kuchli IPhonega obmen bor", "Ozidan kuchli IPhone", ""),
    ("iPhone 18 Pro Max", "Accept schimburi cu iPhone 17 Pro", "iPhone 17 Pro", ""),
    ("iPhone 16", "Есть обмен. Аккумулятор менялся на оригинал", "", ""),
    ("PS5", "Возможен Trade-in на технику Apple", "технику Apple", ""),
    ("Айфон 14", "Меняю на ноутбук, ключ в ключ", "ноутбук, ключ в ключ", "even"),
])
def test_open_to_swap(title, text, wants, pay):
    offer = barter.read(title, text)
    assert (offer.stance, offer.wants, offer.pay) == ("yes", wants, pay)


@pytest.mark.parametrize("text", [
    "Без торга и обмена.", "Обмен не интересует", "Обмена нет", "Торга Нет, обмен тоже не предлагайте", "Обмен Торга Нет", "Торга, обмена и рассрочки нет",
    "OBMEN YOQ!!!", "Obmen yuk", "Obmen: Yo‘q", "Obmen bormi: yoq", "Obmen Kerakmas", "Fara schimburi", "NU doresc schimb.", "Обмен Бартер Не Предлагать",
])
def test_refused(text):
    assert barter.read("iPhone 15", text).stance == "no"


@pytest.mark.parametrize("text", [
    "Ничего не менялось, всё родное", "Меняли экран на оригинал", "14 дней на обмен и возврат", "Обмен данными по Bluetooth",
    "Никаких восстановленных и обменных устройств", "меняю в связи с покупкой нового", "две недели на проверку и обмен",
])
def test_not_about_swap(text):
    assert barter.read("iPhone 15", text).stance == ""


@pytest.mark.parametrize("text", [
    "Trade-in: выкупим ваш старый телефон, рассрочка", "Обменяйте старое устройство на новое", "Обмен старой техники на новую. Работаем ежедневно",
])
def test_shop(text):
    assert barter.read("iPhone 15", text).stance == "shop"


def test_marked_by_site_without_words():
    assert barter.read("iPhone 15", "Отличное состояние", False, True).stance == "yes"
    assert barter.read("iPhone 15", "Без обмена", False, True).stance == "no"


@pytest.mark.parametrize(("text", "mine", "level"), [
    ("Обмен на iPhone 13", MINE, "exact"), ("Обмен на iPhone 13", "iPhone 13 Pro 128GB", "exact"), ("Обмен на iPhone 13 Pro", MINE, "close"),
    ("Обмен на айфон 12 и выше", MINE, "fits"), ("Обмен на айфон 15 и выше", MINE, "other"), ("Обмен на iPhone 14", MINE, "close"),
    ("Обмен только на ваш iphone", MINE, "fits"), ("Обмен только на ваш iphone", "Samsung Galaxy S23", "other"), ("Обмен на телефон", "Samsung Galaxy S23", "fits"),
    ("Обмен на технику Apple", "MacBook Air M1", "fits"), ("Обмен на ноутбук", MINE, "other"), ("Обмен на Rx 580", "Видеокарта RX 580 8GB", "exact"),
    ("Обмен, предлагайте", MINE, "any"), ("Обмен на ваше устройство", MINE, "any"), ("Обмен на Vivo X100", MINE, "close"), ("Без обмена", MINE, ""),
    ("Обмен - факат айфонга", MINE, "fits"), ("Обмен игр пс5", "PlayStation 5", "other"), ("Обмен на диск GTA для PS5", "PlayStation 5", "other"),
])
def test_fit(text, mine, level):
    assert barter.fit(barter.read("Xiaomi 15", text), mine, "Xiaomi 15") == level


def test_bare_number_means_same_family():
    offer = barter.read("iPhone 12 Pro", "Обмен на 13 или 14")
    assert barter.fit(offer, MINE, "iPhone 12 Pro") == "exact"


def test_settle_both_sides():
    pay = swap.settle(30_000, 45_000, 50_000)
    assert (pay["kind"], pay["pay_rub"], pay["gain_rub"]) == ("pay", 15_000, 5_000)
    get = swap.settle(50_000, 30_000, 30_000)
    assert (get["kind"], get["pay_rub"], get["gain_rub"]) == ("get", -20_000, 0)
    even = swap.settle(30_000, 31_000, 33_000)
    assert (even["kind"], even["pay_rub"], even["gain_rub"]) == ("even", 0, 3_000)


def test_settle_named_sum_and_no_surcharge():
    named = swap.settle(20_000, 60_000, 60_000, "you", 55_000)
    assert named["named"] and named["pay_rub"] == 55_000 and named["gain_rub"] == -15_000
    assert swap.settle(30_000, 45_000, 45_000, "even")["pay_rub"] == 0
    assert swap.settle(30_000, 45_000, 45_000, "them", 5_000)["pay_rub"] == -5_000


def test_settle_unknown_and_stub_price():
    assert swap.settle(30_000, None, None)["kind"] == "unknown"
    assert swap.settle(0, 40_000, 40_000)["kind"] == "unknown"
    assert swap.settle(30_000, 1, 40_000)["pay_rub"] == 10_000  # «1 ₽» это не цена


def test_settle_warnings():
    assert swap.settle(30_000, 45_000, 45_000, "them")["clash"]  # сам доплатит, а его вещь дороже: ждёт другое
    assert swap.settle(30_000, 30_000, 60_000)["odd"]
    assert swap.settle(5_000, 60_000, 60_000)["far"]


def test_recount_same_as_first_time():
    first = swap.settle(30_000, 45_000, 50_000, "both")
    row = {"ask_rub": first["ask_rub"], "value_rub": first["value_rub"], "side": "both", "amount_rub": 0}
    assert swap.recount([row], 30_000) == [first]


def offer(price_type="exchange", value=0):
    return {"id": 7, "url": "https://x", "title": "iPhone 15", "description": "x", "params": [{"key": "price", "value": {"type": price_type, "value": value, "currency": "UZS"}}]}


def test_olx_swap_without_price_only_when_asked():
    assert olx.parse_offer(offer()) is None  # обычному поиску нужна цена
    item = olx.parse_offer(offer(), swap=True)
    assert item and item.price is None and item.raw["swap"]
    assert olx.parse_offer(offer("price", 0), swap=True) is None


def lot(n, title, price, text="", key="olx", **kw):
    return Listing(source=key, ext_id=str(n), title=title, url=f"https://x/{n}", price=price, currency="RUB", seller=f"s{n}", condition="used", description=text, **kw)


def market():
    return [lot(100 + n, MINE, 30_000 + n) for n in range(6)] + [lot(200 + n, "iPhone 15 128GB", 45_000 + n) for n in range(6)]


def search(tmp_path, monkeypatch, items, mine=MINE, want=("iPhone 15",), keys=("olx",), **kw):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(items) if key == "olx" else (_ for _ in ()).throw(RuntimeError("закрыто")))
    return swap.run(cfg, Db(cfg.db), StubFx(), None, None, mine, list(want), list(keys), **kw)


def test_run_groups(tmp_path, monkeypatch):
    extra = [lot(1, "iPhone 15 128GB синий", 44_000, "Обмен на iPhone 13"), lot(2, "iPhone 15 128GB красный", 44_000, "Без обмена"),
             lot(3, "iPhone 15 128GB белый", 44_000, "trade-in, рассрочка, выкуп", is_business=True), lot(4, "Чехол iPhone 15", 300, "Обмен"),
             lot(5, "iPhone 15 Pro 128GB", 60_000, "Обмен есть"), lot(6, "iPhone 15 128GB копия", 9_000, "Полная копия, обмен есть")]
    out = search(tmp_path, monkeypatch, market() + extra, keys=("olx", "avito"))
    assert [r["lot"]["ext_id"] for r in out["ready"]] == ["1", "5"]
    assert out["ready"][0]["level"] == "exact" and out["ready"][0]["deal"]["kind"] == "pay" and not out["ready"][1]["same"]
    assert out["refused"] == 1 and [r["lot"]["ext_id"] for r in out["shops"]] == ["3"] and len(out["silent"]) == 6
    assert out["mine"]["rub"] == pytest.approx(30_000, abs=10)
    assert out["sources"][1]["error"]  # одна площадка закрылась, остальное показали


def test_run_without_wish_shows_only_those_who_need_mine(tmp_path, monkeypatch):
    extra = [lot(1, "PlayStation 5", 50_000, "Меняю на айфон"), lot(2, "Steam Deck", 40_000, "Обмен только на видеокарту"),
             lot(3, "iPhone 13 128GB белый", 29_000, "Обмен есть"), lot(4, "MacBook Air M1", 50_000, "Продаю")]
    out = search(tmp_path, monkeypatch, market() + extra, want=())
    assert [r["lot"]["ext_id"] for r in out["ready"]] == ["1"] and out["elsewhere"] == 1 and not out["silent"]


def test_own_price_wins(tmp_path, monkeypatch):
    out = search(tmp_path, monkeypatch, [*market(), lot(1, "iPhone 15 128GB синий", 44_000, "Обмен")], mine_rub=44_000)
    assert out["mine"] == {**out["mine"], "rub": 44_000, "own": True} and out["ready"][0]["deal"]["kind"] == "even"


def test_broken_is_not_valued_as_whole(tmp_path, monkeypatch):
    out = search(tmp_path, monkeypatch, [*market(), lot(1, "iPhone 15 128GB", 15_000, "Экран разбит. Обмен")])
    assert out["ready"][0]["deal"]["value_rub"] == 15_000


def test_parts_and_games_are_not_offers(tmp_path, monkeypatch):
    items = [lot(n, "PlayStation 5", 60_000 + n) for n in range(5)] + [lot(9, "Игра God of War PS4", 2_500, "Обмен"), lot(10, "Насадка для блендера", 500, "Обмен"), lot(11, "Ноутбук Lenovo", 55_000, "Обмен")]
    out = search(tmp_path, monkeypatch, items, mine="PlayStation 5", want=())
    assert [r["lot"]["ext_id"] for r in out["ready"]] == ["11"]


def test_wanted_list():
    assert swap.wanted("iPhone 15, MacBook Air; PS5, Steam Deck") == ["iPhone 15", "MacBook Air", "PS5"]
    assert swap.wanted(" , ") == []


def sub(query, give):
    return {"query": query, "swap": give, "stop": "", "price_min": None, "price_max": None, "price_cur": "RUB", "city": "", "condition": "", "private_only": 0}


def test_watch_for_swaps():
    open_one, closed = lot(1, "iPhone 15 128GB", 44_000, "Обмен на iPhone 13"), lot(2, "iPhone 15 128GB", 44_000, "Продаю")
    assert bot.matches(sub("iPhone 15", MINE), open_one, StubFx()) and not bot.matches(sub("iPhone 15", MINE), closed, StubFx())
    ps = lot(3, "PlayStation 5", 50_000, "Меняю на айфон с вашей доплатой")
    assert bot.matches(sub(f"обмен {MINE}", MINE), ps, StubFx()) and not bot.matches(sub("iPhone 15", MINE), ps, StubFx())
    assert bot.swap_lines(ps) == ["🔁 хочет: айфон", "💵 доплата с тебя"]
    assert not bot.swap_of({"query": "x"})


def test_page_search_and_recount(web, monkeypatch):
    items = [*market(), lot(1, "iPhone 15 128GB синий", 44_000, "Обмен на iPhone 13")]
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(items))
    jid = web.post("/api/swap", json={"mine": MINE, "want": "iPhone 15", "sources": ["olx"]}).json()["job"]
    for _ in range(100):
        job = web.get(f"/api/job/{jid}").json()
        if job["state"] != "running":
            break
        time.sleep(0.05)
    row = job["result"]["ready"][0]
    assert job["state"] == "done" and row["lot"]["ext_id"] == "1" and row["deal"]["kind"] == "pay" and job["result"]["word"] == "обмен"
    ask = {k: row["deal"][k] for k in ("ask_rub", "value_rub")}
    again = web.post("/api/swap/recount", json={"mine_rub": 60_000, "rows": [{**ask, "side": row["side"], "amount_rub": 0}]}).json()
    assert again[0]["kind"] == "get"


@pytest.mark.parametrize("body", [
    {"mine": "x", "sources": ["olx"]}, {"mine": "до 5 млн", "sources": ["olx"]}, {"mine": MINE, "want": " , ", "sources": ["olx"]},
    {"mine": MINE, "sources": ["ozon"]}, {"mine": MINE, "sources": ["olx"], "mine_rub": -1},
])
def test_page_rejects(web, body):
    answer = web.post("/api/swap", json=body)
    assert answer.status_code == 422 and answer.json()["detail"]


def test_page_keeps_swap_next_to_watch(web):
    body = {"query": "iphone 15", "sources": ["olx"]}
    web.post("/api/watch", json=body)
    assert not web.post("/api/watch", json={**body, "swap": MINE}).json()["existed"]
    assert web.post("/api/watch", json={**body, "swap": MINE}).json()["existed"]
    assert [w["swap"] for w in web.get("/api/watch").json()] == [MINE, ""]


def test_bot_sends_only_fitting_swaps(bot):
    from .test_bot import CHAT
    from .test_bot import lot as fresh

    bot.db.execute("INSERT INTO subs (chat_id, query, source, swap, active, started) VALUES (?,?,?,?,1,0)", (CHAT, f"обмен {MINE}", "olx", MINE))
    bot.tick("olx")  # первый обход только запоминает
    bot.tg.calls.clear()
    bot.feed = [fresh(1, "PlayStation 5", description="Меняю на айфон с моей доплатой"), fresh(2, "Steam Deck", description="Обмен на видеокарту"),
                fresh(3, "MacBook Air", price=None, description="", raw={"user_id": 9, "swap": True}), fresh(4, "Xbox Series S", description="Без обмена")]
    assert bot.tick("olx") == 2
    texts = "\n".join(str(c[1].get("text") or c[1].get("caption")) for c in bot.tg.calls)
    assert "🔁 Обмен" in texts and "🔁 хочет: айфон" in texts and "доплатит сам" in texts and "цена не указана" in texts
    assert "Steam Deck" not in texts and "Xbox" not in texts
    assert bot.tick("olx") == 0  # второй раз то же самое не шлём
