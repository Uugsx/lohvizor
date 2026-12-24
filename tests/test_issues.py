"""Неточности из прогона запросами (24.12.2026): на каждый пункт списка свой тест."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from lohvizor import cities, compare, server, sources, zone
from lohvizor.bot import (
    compare_text,
    matches,
    nothing_asked,
    parse_price,
    price_left,
    split_condition,
    split_filters,
)
from lohvizor.config import load
from lohvizor.db import Db
from lohvizor.models import Listing
from lohvizor.normalize import norm_text, title_has

from .test_bot import CHAT, say
from .test_regressions import put
from .test_server import yaml_cfg
from .test_smoke import StubFx, make_cfg


def lot(source, ext_id, title, price, currency="RUB", **kw):
    return Listing(source=source, ext_id=str(ext_id), title=title, url=f"https://{source}/{ext_id}", price=price, currency=currency, **kw)


def run(tmp_path, monkeypatch, feed, query="iphone 13"):
    cfg = make_cfg(tmp_path)
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(feed[key]))
    return compare.run(cfg, Db(cfg.db), StubFx(), None, None, query, list(feed))


def rows(res):
    return {m["source"]: m for m in res["markets"]}


def sub(query, **kw):
    return {"query": query, "stop": "", "price_min": None, "price_max": None, "price_cur": "RUB", "city": "",
            "condition": "", "private_only": 0, **kw}


@pytest.fixture
def web(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    yield api.lohvizor, TestClient(api)
    api.lohvizor.db.close()


# 1
def test_no_profit_between_different_memory(tmp_path, monkeypatch):
    olx = [lot("olx", i, f"iPhone 13 {m}GB", p) for i, (m, p) in enumerate([(128, 28000), (128, 29000), (128, 30000), (256, 32000), (256, 33500)])]
    avito = [lot("avito", i, f"iPhone 13 {m}GB", p) for i, (m, p) in enumerate([(128, 27000), (128, 28000), (128, 29000), (256, 44000), (512, 52000), (512, 60000)])]
    links = {(x["buy"], x["sell"]): x for x in run(tmp_path, monkeypatch, {"olx": olx, "avito": avito})["links"]}
    pair = links["olx", "avito"]
    assert (pair["memory"], pair["deal"]["buy_rub"]) == ("128g", 29000)
    assert pair["deal"]["profit_rub"] <= 0


def test_too_few_alike_means_no_link(tmp_path, monkeypatch):
    olx = [lot("olx", i, f"iPhone 13 {m}GB", p) for i, (m, p) in enumerate([(128, 28000), (128, 29000), (256, 32000), (256, 33500)])]
    avito = [lot("avito", i, f"iPhone 13 {m}GB", p) for i, (m, p) in enumerate([(128, 36000), (256, 44000), (512, 52000), (512, 60000)])]
    assert run(tmp_path, monkeypatch, {"olx": olx, "avito": avito})["links"] == []


def test_new_is_not_the_price_of_used(tmp_path, monkeypatch):
    olx = [lot("olx", i, "iPhone 13 128GB", p, condition="used") for i, p in enumerate([28000, 29000, 30000])]
    avito = [lot("avito", i, "iPhone 13 128GB новый", p) for i, p in enumerate([50000, 51000, 52000])]
    assert run(tmp_path, monkeypatch, {"olx": olx, "avito": avito})["links"] == []


def test_named_memory_wins_over_unnamed():
    kinds = {("", False): [1.0] * 9, ("128g", False): [5.0, 6.0, 7.0]}
    assert compare.alike(kinds, kinds) == (("128g", False), 6.0, 6.0)


# 2 и 15
def test_locked_and_broken_do_not_make_the_price(tmp_path, monkeypatch):
    bad = [("iPhone 13 icloud заблокирован", 15000), ("iPhone 13 разбит экран", 16000), ("iPhone 13 copy", 14000), ("Плата iPhone 13", 10000)]
    good = [("iPhone 13 128", 30000), ("iPhone 13 128", 31000), ("iPhone 13 128", 32000)]
    row = rows(run(tmp_path, monkeypatch, {"olx": [lot("olx", i, t, p) for i, (t, p) in enumerate(bad + good)]}))["olx"]
    assert (row["min_rub"], row["median_rub"], row["sound"]) == (30000, 31000, 3)
    assert "Плата iPhone 13" not in [x["title"] for x in row["items"]]


@pytest.mark.parametrize("title", [
    "Плата iPhone 13", "Задняя крышка iPhone 13", "Аккумулятор iPhone 13", "Камера iPhone 13", "Коробка iPhone 13", "Кейс iPhone 13",
    "Зарядка iPhone 13", "Плёнка iPhone 13", "Держатель iPhone 13", "iPhone 13 аккумулятор", "iPhone 13 крышка задняя"])
def test_parts_are_accessories(title):
    assert not compare.relevant(title, "iphone 13", [])


@pytest.mark.parametrize("title", [
    "iPhone 13 аккумулятор 89%", "iPhone 13 камера отличная", "iPhone 13 с коробкой", "iPhone 13 + кейс", "iPhone 13 128 коробка чек",
    "Акб 92% iPhone 13", "iPhone 13 полный комплект, коробка"])
def test_part_words_about_the_phone_itself(title):
    assert compare.relevant(title, "iphone 13", [])


def test_part_can_be_searched_for():
    assert compare.relevant("Аккумулятор iPhone 13", "аккумулятор iphone 13", [])
    assert compare.relevant("Камера GoPro Hero 9", "gopro hero 9", [])


# 3
def test_one_outlier_is_not_a_copy():
    assert compare.copy_cut([15000, 36000, 38000, 42000, 48000]) == 0
    assert compare.copy_cut([10000, 11000, *[36000 + i * 1000 for i in range(16)]]) == 11000  # режем копии, а не половину


# 4
@pytest.mark.parametrize(("query", "title", "price", "ok"), [
    ("iphone 16", "iPhone 6 16gb", 5000, False), ("iphone 16", "iPhone 16 128", 60000, True),
    ("ps5", "Геймпад DualSense PS5", 5000, False), ("ps5", "FIFA 24 PS5", 2000, False), ("ps5", "PlayStation 5 Slim", 40000, True),
    ("airpods pro 2", "iPhone 15 Pro + AirPods Pro 2", 70000, False), ("airpods pro 2", "AirPods Pro 2", 15000, True)])
def test_bot_filters_like_the_page(query, title, price, ok):
    assert matches(sub(query), lot("avito", 1, title, price), StubFx()) is ok


# 6
@pytest.mark.parametrize("query", ["s23", "S23"])
def test_galaxy_without_brand(query):
    for title in ("Samsung Galaxy S23 256", "Samsung Galaxy S23", "Galaxy S23 8/256", "Samsung S23"):
        assert compare.relevant(title, query, [])
    assert compare.relevant("Samsung Galaxy S23 Ultra", "s23 ultra", [])
    assert not compare.relevant("Samsung Galaxy S23 Ultra", query, [])


# 7
def test_analysis_never_invents_a_price(web):
    app, client = web
    put(app.db, "olx", "1", "Dyson Airwrap", 10000.0)
    res = client.get("/api/analysis?min_margin=-9&min_profit=-999999").json()
    assert (res["items"], res["checked"], res["passed"]) == ([], 1, 0)


# 8
@pytest.mark.parametrize(("text", "price"), [
    ("iphone 13 до 5 миллионов", (None, 5e6, "RUB")), ("iphone 13 до 5 лямов", (None, 5e6, "RUB")), ("iphone 13 до 5кк", (None, 5e6, "RUB")),
    ("iphone 13 до 2 млрд сум", (None, 2e9, "UZS")), ("iphone 13 до 300 долл", (None, 300, "USD")),
    ("iphone 13 under 300 dollars", (None, 300, "USD")), ("iphone 13 40-60 тыс", (40000, 60000, "RUB")),
    ("iphone 13 4.5 mln", (None, 4.5e6, "RUB")), ("iphone 13 дешевле 4 млн 500 тыс", (None, 4.5e6, "RUB")),
    ("iphone 13 ,до 5 млн", (None, 5e6, "RUB")), ("iphone 13 500$", (None, 500, "USD")), ("iphone 13 400-600 тыс", (400000, 600000, "RUB")),
    ("iphone 13 до 30000 р", (None, 30000, "RUB")), ("iphone 13 до 5 миллионов рублей", (None, 5e6, "RUB"))])
def test_price_words(text, price):
    assert split_filters(text) == ("iphone 13", price, "", "")


@pytest.mark.parametrize("text", ["монитор 4k", "imac 5k", "galaxy s23", "iphone 13 128", "macbook pro 14", "iphone 13 128 gb", "ps5 1 tb", "ryzen 5 5600", "redmi 12 256"])
def test_model_is_not_a_price(text):
    assert split_filters(text)[:2] == (text, None)
    assert price_left(text) == ""


def test_unread_price_is_reported():
    assert price_left("iphone 13 до 5 млн примерно") == "до 5 млн примерно"
    assert price_left("iphone 13") == ""


# 9
def test_year_is_not_a_price():
    query, price, _, _ = split_filters("камри от 2015 до 20000$")
    assert (query, price) == ("камри от 2015", (None, 20000, "USD"))
    assert split_filters("часы от 2000 до 5000 руб")[1] == (2000, 5000, "RUB")
    assert compare.relevant("Toyota Camry 2018", query, [])
    assert compare.relevant("Toyota Camry", query, [])
    assert not compare.relevant("Toyota Camry 2009", query, [])
    assert sources.simple_search("olx", query, 10).query == "камри"


# 10
@pytest.mark.parametrize(("text", "price"), [
    ("5 млн 500 тыс", (None, 5.5e6, "UZS")), ("до 300 долл", (None, 300, "USD")), ("300 dollars", (None, 300, "USD")),
    ("2 млрд", (None, 2e9, "UZS")), ("до 5кк", (None, 5e6, "UZS")), ("5 млн - 12", (5e6, 12e6, "UZS")), ("5-12 млн", (5e6, 12e6, "UZS")),
    ("500 000 - 1 млн", (5e5, 1e6, "UZS")), ("300 kzt", (None, 300, "KZT")), ("до 12млнсум", (None, 12e6, "UZS"))])
def test_price_button(text, price):
    assert parse_price(text, "UZS") == price


# 11
@pytest.mark.parametrize("city", ["алматы", "бишкек", "астана", "самарканд", "москва"])
def test_neighbour_city_is_a_filter(city):
    assert split_filters(f"iphone 13 {city}") == ("iphone 13", None, "", city)


def test_foreign_city_does_not_empty_other_countries():
    assert not cities.filters("алматы", "avito")
    assert cities.filters("алматы", "olx_kz")
    assert split_filters("мотоцикл днепр")[3] == ""


# 12 и 13
@pytest.mark.parametrize(("query", "title"), [
    ("редми ноут 12", "Redmi Note 12 128GB"), ("сяоми редми ноут 12", "Xiaomi Redmi Note 12"), ("самсунг с23", "Samsung Galaxy S23"),
    ("айфон13", "iPhone 13"), ("airpods pro2", "AirPods Pro 2"), ("i phone 13", "iPhone 13"), ("макбук эир м1", "MacBook Air M1")])
def test_spelling_of_models(query, title):
    assert title_has(title, query)


def test_glued_russian_variant_is_another_model():
    assert not compare.relevant("Самсунг с23ультра 256г", "s23", [])


def test_laptop_is_still_a_laptop():
    assert norm_text("ноут xiaomi") == "laptop xiaomi"


# 14
def test_missing_rate_is_said_aloud(tmp_path, monkeypatch):
    res = run(tmp_path, monkeypatch, {"olx_kz": [lot("olx_kz", 1, "iPhone 13", 150000, "KZT")]})
    assert (rows(res)["olx_kz"]["no_rate"], rows(res)["olx_kz"]["unpriced"]) == ("KZT", 1)
    text = compare_text(res)
    assert "нет курса валюты" in text and "KZT" in text
    assert "не нашлось" not in text


# 16
def test_bot_says_the_price_is_mixed(tmp_path, monkeypatch):
    feed = {k: [lot(k, i, "Наушники JBL", p + i * 100) for i in range(4)] for k, p in (("olx", 1000), ("avito", 3000))}
    res = run(tmp_path, monkeypatch, feed, "наушники")
    assert res["mixed"] and res["links"]
    assert "по разным моделям" in compare_text(res)
    assert "Где выгодно" not in compare_text(res)


# 18
@pytest.mark.parametrize("query", ["a", "x" * 101])
def test_query_size_message_is_russian(web, query):
    answer = web[1].post("/api/compare", json={"query": query, "sources": ["olx"]})
    assert answer.status_code == 422
    assert "String" not in answer.text and any(w in answer.json()["detail"][0]["msg"] for w in ("две буквы", "100 знаков"))


# 19
def test_base_search_matches_words(web):
    app, client = web
    for i, title in enumerate(["iPhone 13 128", "iPhone 13 Pro Max", "iPhone 130", "Айфон 13"]):
        put(app.db, "olx", str(i), title, 1000.0 + i)

    def found(q):
        return [x["title"] for x in client.get("/api/listings", params={"q": q}).json()]
    assert found("iphone 13") == ["iPhone 13 128", "Айфон 13"]
    assert found("%") == found("_") == []
    assert len(found("")) == 4


# 20
def test_stop_word_is_a_word():
    assert compare.relevant("iPhone 13 Promo", "iphone 13", ["pro"])
    assert compare.stopped("iPhone 13 Pro", ["pro"]) and compare.stopped("Айфон 13 про", ["pro"])
    assert not compare.relevant("iPhone 13 после ремонта", "iphone 13", ["ремонт"])
    assert matches(sub("iphone 13", stop="pro"), lot("avito", 1, "iPhone 13 Promo", 30000), StubFx())


# 21
def test_both_conditions_mean_any():
    assert split_condition("iphone 13 б/у новый") == ("iphone 13", "")
    assert split_condition("iphone 13 новый или б/у") == ("iphone 13", "")


# 22 и 23
@pytest.mark.parametrize("title", [
    "iPhone 13, Б/у, 128 ГБ, Белый, Чехол", "iPhone 13, 128 ГБ, Чехол", "iPhone 13 не реплика", "iPhone 13 (стекло треснуто)",
    "Срочно продаю iPhone 13, ищу покупателя"])
def test_honest_listings_stay(title):
    assert compare.relevant(title, "iphone 13", [])


@pytest.mark.parametrize("title", ["iPhone 13, чехол", "iPhone 13 реплика", "ищу iPhone 13", "Стекло iPhone 13"])
def test_junk_still_goes(title):
    assert not compare.relevant(title, "iphone 13", [])


def test_example_rate_equals_the_code():
    assert load("config.example.yaml").fx["fallback_rub_uzs"] == 155.0


# --- второй заход -------------------------------------------------------
def ok(title, query):
    return compare.relevant(title, query, [])


# 24
@pytest.mark.parametrize(("query", "title"), [
    ("квартира", "Продам квартиру"), ("коляска", "Продам коляску"), ("стиральная машина", "Продаю стиральную машину"), ("шуба", "Продам шубу"),
    ("айфон", "Продам айфоны"), ("кроссовки", "Кроссовок Nike"), ("коляска", "Много колясок"), ("холодильник", "Холодильники Artel"), ("носок", "Носки"),
    ("авто", "Автомобиль Nexia"), ("диван", "Угловой диван")])
def test_word_forms(query, title):
    assert ok(title, query)


# 26
@pytest.mark.parametrize(("query", "title"), [
    ("шина", "Машина Nexia 3"), ("дом", "Домкрат"), ("дом", "Домашний кинотеатр"), ("кот", "Котёл газовый"), ("стол", "Столб бетонный"),
    ("сок", "Соковыжималка"), ("лук", "Лукойл"), ("car", "Card holder"), ("adidas samba", "Adidas Sambarose")])
def test_word_is_not_a_piece(query, title):
    assert not ok(title, query)


# 25
@pytest.mark.parametrize(("text", "query", "city"), [
    ("купить iphone 13", "iphone 13", ""), ("iphone 13 недорого", "iphone 13", ""), ("iphone 13 срочно", "iphone 13", ""), ("iphone 13 дешево", "iphone 13", ""),
    ("ищу айфон 13 128 гб в хорошем состоянии", "айфон 13 128 гб", ""), ("iphone 13 в Ташкенте", "iphone 13", "ташкент"),
    ("iphone 13 по ташкенту", "iphone 13", "ташкент"), ("iphone 13 в самарканде до 5 млн", "iphone 13", "самарканд"),
    ("iphone 13 до 5 млн в ташкенте", "iphone 13", "ташкент")])
def test_talk_and_prepositions(text, query, city):
    found = split_filters(text)
    assert (found[0], found[3]) == (query, city)
    assert ("5 млн" in text) == bool(found[1])


# 27
@pytest.mark.parametrize(("query", "title"), [
    ("квартира 2 комнаты", "2-комнатная квартира, 54 м²"), ("квартира 2 комнаты", "2 xonali kvartira"), ("2 комнатная квартира", "Квартира 2 комнаты"),
    ("двухкомнатная квартира", "2-к. квартира, 54 м²"), ("сдаю квартиру", "Сдаётся квартира"), ("сдаю квартиру", "Аренда квартиры")])
def test_flats(query, title):
    assert ok(title, query)


@pytest.mark.parametrize("title", ["Сдаю квартиру", "Сдаётся квартира", "Сдам квартиру", "Аренда квартиры"])
def test_rent_is_not_a_sale(title):
    assert not ok(title, "квартира")


# 28
def test_car_without_maker_and_years(tmp_path, monkeypatch):
    assert ok("Cobalt 2020 4 pozitsiya", "chevrolet cobalt")
    olx = [lot("olx", i, f"Chevrolet Cobalt {y}", p) for i, (y, p) in enumerate([(2014, 700000), (2014, 710000), (2014, 720000)])]
    avito = [lot("avito", i, f"Chevrolet Cobalt {y}", p) for i, (y, p) in enumerate([(2023, 1200000), (2023, 1210000), (2023, 1220000)])]
    res = run(tmp_path, monkeypatch, {"olx": olx, "avito": avito}, "chevrolet cobalt")
    assert res["links"] == [] and res["years"] == [2014, 2023]
    assert "2014-2023" in compare_text(res)


# 29
@pytest.mark.parametrize(("query", "title", "fits"), [
    ("rtx 4070", "RTX 4070 Ti", False), ("rtx 4070", "RTX 4070 Super", False), ("rtx 4070", "ПК с RTX 4070", False),
    ("rtx 4070", "Игровой ноутбук RTX 4070", False), ("rtx 4070", "MSI RTX 4070 12GB", True), ("ноутбук rtx 4070", "Игровой ноутбук RTX 4070", True),
    ("rtx 4070 ti", "Видеокарта RTX 4070 Ti", True), ("nintendo switch", "Nintendo Switch Lite", False), ("nintendo switch lite", "Nintendo Switch Lite", True),
    ("canon r6", "Canon R6 Mark II", False), ("canon r6 mark ii", "Canon R6 Mark II", True), ("canon r6", "Canon EOS R6 body", True)])
def test_neighbour_versions(query, title, fits):
    assert ok(title, query) is fits


# 30
@pytest.mark.parametrize(("query", "title"), [
    ("коляска", "Коляска для кукол"), ("lego", "Конструктор аналог LEGO"), ("apple watch 9", "Ремешок Apple Watch 9"), ("bmw x5", "Диски R20 BMW X5"),
    ("toyota camry 70", "Toyota Camry 70 бампер"), ("кондиционер", "Установка кондиционеров"), ("наушники akg", "Кабель для наушников AKG")])
def test_goods_for_the_goods(query, title):
    assert not ok(title, query)


@pytest.mark.parametrize(("query", "title"), [
    ("кондиционер", "Кондиционер Artel, установка бесплатно"), ("apple watch 9", "Apple Watch 9 + ремешок"), ("диски r20", "Диски R20 BMW X5"),
    ("toyota camry", "Toyota Camry 2018, коврики в подарок"), ("lego", "LEGO оригинал, аналогов нет")])
def test_goods_with_extras_stay(query, title):
    assert ok(title, query)


# 31
@pytest.mark.parametrize(("text", "city"), [
    ("казань", "казань"), ("екатеринбург", "екатеринбург"), ("новосибирск", "новосибирск"), ("ростов", "ростов-на-дону"), ("чирчик", "чирчик"),
    ("янгиюль", "янгиюль"), ("нижний новгород", "нижний новгород"), ("санкт петербург", "санкт-петербург"), ("в нижнем новгороде", "нижний новгород")])
def test_more_cities(text, city):
    assert split_filters(f"iphone 13 {text}") == ("iphone 13", None, "", city)


def test_avito_searches_in_any_city():
    from lohvizor.sources.avito_places import PLACES
    assert len(PLACES) > 3500
    assert cities.city_id("Йошкар-Ола", "avito") == 648760
    assert cities.city_id("йошкар ола", "avito") == 648760
    assert cities.city_id("Казань", "avito") == 650400
    assert cities.city_id("Троицк (Челябинская область)", "avito") == 661340
    assert sources.simple_search("avito", "iphone 14", 50, city_id=cities.city_id("Йошкар-Ола", "avito")).avito.location_id == 648760
    from lohvizor.sources.avito import _MAIN
    assert [c for c in _MAIN if cities.city_id(c, "avito") is None] == []
    missing = [t for t in cities.TOWNS["RU"].split() if cities.city_id(t.replace("_", " "), "avito") is None]
    assert missing == []


def test_city_hints_know_the_directory(web):
    names = web[1].get("/api/cities?sources=avito").json()
    assert "Йошкар-Ола" in names and "Ростов-на-Дону" in names
    assert "Казань" not in web[1].get("/api/cities?sources=olx").json()


@pytest.mark.parametrize("typed", ["Юнусабад", "Чиланзар", "г. Ташкент", "город Ташкент"])
def test_district_is_tashkent(typed):
    assert cities.city_id(typed, "olx") == 4
    assert not cities.filters(typed, "lalafo")
    assert not cities.filters("казань", "olx")


# 32
@pytest.mark.parametrize(("text", "price"), [
    ("до 5.000.000", (None, 5e6, "RUB")), ("до 5,000,000", (None, 5e6, "RUB")), ("до 100 000р", (None, 1e5, "RUB")), ("до 100 т.р.", (None, 1e5, "RUB")),
    ("до 100тыс.р", (None, 1e5, "RUB")), ("до 400 баксов", (None, 400, "USD")), ("до 400 долларов США", (None, 400, "USD")),
    ("5 mlngacha", (None, 5e6, "RUB")), ("narxi 5 mln", (None, 5e6, "RUB")), ("do 2000 zł", (None, 2000, "PLN")), ("bis 300 €", (None, 300, "EUR")),
    ("bis 300 euro", (None, 300, "EUR"))])
def test_more_price_words(text, price):
    assert split_filters(f"iphone 13 {text}")[:2] == ("iphone 13", price)


def test_price_and_condition_joined():
    assert split_filters("iphone 13 до 5 млн и б/у") == ("iphone 13", (None, 5e6, "RUB"), "used", "")


# 33
def test_edited_query_is_parsed(bot):
    say(bot, "/new iphone 13 до 4 млн сум")
    sid = bot.db.conn.execute("SELECT id FROM subs").fetchone()["id"]
    bot.pending[CHAT] = ("query", str(sid))
    say(bot, "iphone 14 до 5 млн сум б/у в ташкенте")
    row = bot.db.conn.execute("SELECT * FROM subs").fetchone()
    assert (row["query"], row["price_max"], row["price_cur"], row["condition"], row["city"]) == ("iphone 14", 5e6, "UZS", "used", "ташкент")


# 34
@pytest.mark.parametrize("place", ["Asia/Tashkent", "West Asia Standard Time"])  # так пояс называют Mac с Linux и Windows
def test_currency_follows_the_clock(bot, monkeypatch, place):
    monkeypatch.setattr(zone, "name", lambda: "Etc/UTC")
    assert bot.home_cur() == "RUB"
    monkeypatch.setattr(zone, "name", lambda: place)
    assert bot.home_cur() == "UZS"
    bot.cfg.home = "KZ"
    assert bot.home_cur() == "KZT"


# 35
def test_blank_stop_word_is_ignored():
    assert compare.relevant("iPhone 13", "iphone 13", [" ", ""])
    assert not compare.relevant("iPhone 13 Pro", "iphone 13 pro", ["про"])


# 36
@pytest.mark.parametrize("query", ["до 5 млн", "б/у", "ташкент", "13"])
def test_only_filters_is_explained(web, query):
    answer = web[1].post("/api/compare", json={"query": query, "sources": ["olx"]})
    assert answer.status_code == 422 and "что искать" in answer.json()["detail"]


def test_zero_price_means_no_limit():
    assert split_filters("iphone 13 до 0 сум") == ("iphone 13", None, "", "")
    assert not any(map(nothing_asked, ["iphone 13", "2107", "ps5", "квартира", "airpods до 100$"]))


# 38
def test_negative_thresholds_do_not_show_losses(web):
    app, client = web
    put(app.db, "olx", "1", "iPhone 13 128GB", 50000.0)
    put(app.db, "avito", "2", "iPhone 13 128GB", 40000.0)
    assert client.get("/api/analysis?min_margin=-5&min_profit=-100000").json()["items"] == []
    assert title_has("Джинсы Levi's 501", "levis 501")


# заметил на живой выдаче
def test_flats_and_consoles_have_no_copies(tmp_path, monkeypatch):
    prices = [2_000_000, 2_100_000, 2_200_000, 6_000_000, 7_000_000, 7_500_000, 8_000_000]
    row = rows(run(tmp_path, monkeypatch, {"olx": [lot("olx", i, "2 комнатная квартира", p) for i, p in enumerate(prices)]}, "квартира 2 комнаты"))["olx"]
    assert "copy_rub" not in row
    assert not ok("Покупаю iPhone 13", "iphone 13")
