"""Неточности 58-143: разбор запроса и отбор объявлений."""
from __future__ import annotations

import pytest

from lohvizor import asking, auto, colors, compare, consoles, routes
from lohvizor.bot import (
    MAX_PRICE,
    handles,
    money,
    parse_price,
    price_left,
    split_filters,
    split_gain,
)
from lohvizor.models import Listing
from lohvizor.normalize import condition_kind, norm_text, published_slack
from lohvizor.sources import simple_search

from .test_smoke import StubFx

UZS5 = (None, 5_000_000.0, "UZS")


# 58, 59, 65, 66, 78, 79, 82, 85, 86, 138, 139, 142
@pytest.mark.parametrize(("text", "query", "price", "city"), [
    ("до 5 млн iphone 13", "iphone 13", UZS5, ""), ("iphone 13 до 5 млн 128", "iphone 13 128", UZS5, ""),
    ("ташкент iphone 13", "iphone 13", None, "ташкент"), ("iphone 13 ташкент 128", "iphone 13 128", None, "ташкент"),
    ("iphone 13 до 400$ б/у ташкент 128", "iphone 13 128", (None, 400.0, "USD"), "ташкент"),
    ("iphone 15 pro max 256 до 1000 долларов", "iphone 15 pro max 256", (None, 1000.0, "USD"), ""),
    ("iphone 15 pro max 1 тб до 15 млн", "iphone 15 pro max 1 тб", (None, 15_000_000.0, "UZS"), ""),
    ("айфон 13 около 5 млн", "айфон 13", UZS5, ""), ("айфон 13 примерно 5 млн", "айфон 13", UZS5, ""),
    ("iphone 13 в районе 5 млн", "iphone 13", UZS5, ""), ("iphone 13 максимум 5 млн", "iphone 13", UZS5, ""),
    ("iphone 13 бюджет 5 млн", "iphone 13", UZS5, ""), ("iphone 13 ~5 млн", "iphone 13", UZS5, ""),
    ("iphone 13 for 5 mln", "iphone 13", UZS5, ""), ("iphone 13 around 5 mln", "iphone 13", UZS5, ""),
    ("iphone 13 to 5 mln", "iphone 13", UZS5, ""), ("iphone 13 5 mln max", "iphone 13", UZS5, ""),
    ("iphone 13 below 5m sum", "iphone 13", UZS5, ""), ("iphone 13 до 5 млн до 6 млн", "iphone 13", (None, 6_000_000.0, "UZS"), ""),
    ("iphone 13 тошкент", "iphone 13", None, "тошкент"), ("iphone 13 toshkentda", "iphone 13", None, "toshkentda"),
    ("lada samara", "lada samara", None, ""), ("Лада Самара", "Лада Самара", None, "")])
def test_price_and_city_anywhere(text, query, price, city):
    got = split_filters(text, "UZS")
    assert (norm_text(got[0]), got[1], bool(got[3])) == (norm_text(query), price, bool(city))


def test_city_with_district_leaves_no_words():
    query, _, _, city = split_filters("iphone 13 128 ташкент чиланзар", "UZS")
    assert norm_text(query) == "iphone 13 128" and city


@pytest.mark.parametrize("text", ["iphone 13 new", "brand new iphone 13", "iphone 13 sealed"])
def test_english_condition(text):
    assert split_filters(text, "UZS")[::2] == ("iphone 13", "new")
    assert split_filters("new balance 574", "UZS")[::2] == ("new balance 574", "")


def test_price_has_a_ceiling():
    with pytest.raises(ValueError, match="слишком большое"):
        parse_price("до 99999999999999999999 сум")
    assert parse_price("до 5 млн", "UZS")[1] < MAX_PRICE


# 112, 85, 86
@pytest.mark.parametrize("text", ["iph\u00adone 13", "ｉｐｈｏｎｅ 13", "İPHONE 13", "iphοne 13", "🔥 iphone 13 🔥", "ipho\u200bne 13", "ipone 13", "iphine 13", "айфн 13"])
def test_odd_letters_and_typos_find_the_phone(text):
    assert norm_text(asking.tidy(text)) == "iphone 13"


def test_typo_fix_spares_other_words():
    assert asking.tidy("айфон 13 128гиг") == "айфон 13 128 гб"
    assert [asking.tidy(t) for t in ("phone case", "редкий кардинал", "samsung s23")] == ["phone case", "редкий кардинал", "samsung s23"]


# 80
def test_minus_words_become_stop_words():
    assert asking.split_minus("iphone 13 -чехол -копия") == ("iphone 13", ["чехол", "копия"])
    assert asking.split_minus("wi-fi роутер") == ("wi-fi роутер", []) and asking.split_minus("-чехол") == ("-чехол", [])
    assert asking.add_stops("Чехол", ["чехол", "копия"]) == "Чехол, копия"


# 72
def test_colour_inside_a_name_stays():
    for text in ("белый медведь игрушка", "серый кардинал книга"):
        assert colors.split(text)[0] == text
    assert colors.split("iphone 13 product red")[0] == "iphone 13"  # цвет узнан целиком, «product» не остаётся


# 73
def test_price_without_unit_is_explained():
    for text in ("ps5 до 4,5", "iphone 13 до 4.5"):
        assert price_left(split_filters(text, "UZS")[0]).startswith("до 4")
    assert not price_left("cobalt 2018-2020") and not price_left("cobalt 2018+")


# 78
def test_hunt_reads_the_gain():
    assert split_gain("iphone 13 прибыль 500 тыс", "UZS") == ("iphone 13", "500 тыс")
    assert split_gain("iphone 13", "UZS") == ("iphone 13", "")


# 108
def test_telegram_names():
    assert handles("пишите в телеграм @seller_uz.") == ["seller_uz"] and handles("t.me/seller_uz") == ["seller_uz"]
    assert handles("инстаграм @shop_uz") == [] and handles("почта a@mail.ru") == []


# 137
def test_money_is_readable():
    assert money(5000, "UYE").endswith("у.е.") and money(0.5, "USD") == "0.50 $" and money(1.99, "USD") == "1.99 $"
    assert "inf" not in money(float("inf"), "RUB") and money(2, "USD") == "2 $" and not money(5, "GEL").endswith("GEL")


# 114
def test_dates_without_time_are_loose():
    assert published_slack("2026-12-25") == 86400 and published_slack("2026-12-25T10:00:00") > 0
    assert published_slack("2026-12-25T10:00:00+05:00") == 0


def fits(title: str, query: str, year: int = 0) -> bool:
    return compare.relevant(title, query, [], year=year) and not compare.junk(title, query) and not compare.trade_only(title, query)


# 128, 129
@pytest.mark.parametrize(("query", "titles"), [
    ("iphone 13", ["Макет iPhone 13", "Корпус iPhone 13", "Кабель Lightning iPhone 13", "Наклейка iPhone 13", "Подставка iPhone 13", "Сим лоток iPhone 13",
                   "Face ID модуль iPhone 13", "Динамик iPhone 13", "iPhone 13 в рассрочку", "iPhone 13 в кредит", "Экран iPhone 13"]),
    ("nexia 3", ["Дверь Nexia 3", "Генератор Nexia 3", "Радиатор Nexia 3", "Глушитель Nexia 3", "Магнитола Nexia 3", "Nexia 3 на разборку", "Разбор Nexia 3",
                 "Обмен Nexia 3 на Cobalt"]),
    ("macbook air m1", ["Клавиатура MacBook Air M1", "Накладка MacBook Air M1", "Матрица MacBook Air M1", "Хаб USB-C MacBook Air M1"]),
    ("playstation 5", ["FIFA 24 PS5", "Диск Spider-Man PS5", "Кнопки PS5"])])
def test_parts_do_not_pass(query, titles):
    assert [t for t in titles if fits(t, query)] == []


@pytest.mark.parametrize(("query", "titles"), [
    ("iphone 13", ["iPhone 13 128 можно в рассрочку", "iPhone 13 128 корпус целый", "iPhone 13 динамик хрипит", "iPhone 13 с кабелем", "iPhone 13 + подставка",
                   "iPhone 13 экран идеальный", "iPhone 13, экран без царапин", "iPhone 13 новый экран"]),
    ("nexia 3", ["Nexia 3 2019 обмен", "Nexia 3 2020 белая, радиатор новый"]), ("macbook air m1", ["MacBook Air M1 клавиатура русская"]),
    ("playstation 5", ["PS5 с диском FIFA 24", "PS5 + FIFA 24", "PlayStation 5 с дисководом", "Диск версия PS5 Slim"])])
def test_goods_with_the_same_words_stay(query, titles):
    assert [t for t in titles if not fits(t, query)] == []


def test_game_first_is_not_a_console():
    assert consoles.grade("FIFA 24 PS5") == consoles.OTHER and consoles.grade("PS5 Slim FIFA 24") == consoles.SURE


# 130
def test_car_years():
    assert compare.split_years("cobalt 2018-2020") == ("cobalt", 2018, 2020)
    for query in ("cobalt 2018+", "cobalt не старше 2018", "cobalt от 2018"):
        assert compare.split_years(query) == ("cobalt", 2018, 0)
        assert fits("Cobalt 2019", query) and not fits("Cobalt 2015", query)
    assert fits("Cobalt 2019", "cobalt 2018-2020") and not fits("Cobalt 2022", "cobalt 2018-2020")
    assert fits("Cobalt 20 год", "cobalt 2020") and fits("Chevrolet Cobalt", "cobalt 2020", 2020)
    assert not fits("Chevrolet Cobalt", "cobalt 2020", 2018) and not fits("Chevrolet Cobalt", "cobalt 2020")
    assert simple_search("olx", "cobalt 2020", 10).query == "cobalt" and simple_search("avito", "cobalt 2020", 10).query == "cobalt 2020"
    assert simple_search("olx", "iphone 13", 10).query == "iphone 13"
    assert compare.made(Listing(source="olx", ext_id="1", title="Cobalt", url="", price=1, currency="UZS", raw={"year": "2020"})) == 2020


# 133
def test_car_itself_or_its_parts():
    assert all(compare.whole_car(q) for q in ("cobalt", "chevrolet cobalt 2020", "cobalt 2018-2020", "nexia 3"))
    assert not any(compare.whole_car(q) for q in ("коврики cobalt", "магнитола nexia 3", "iphone 13"))


def test_searching_the_accessory_itself():
    for title in ("iPhone 13 + чехол в подарок", "iPhone 13 128 чехол в подарок", "iPhone 13 с чехлом"):
        assert not fits(title, "чехол iphone 13")
    assert fits("Чехол iPhone 13", "чехол iphone 13") and fits("iPhone 13 чехол", "чехол iphone 13")
    assert fits("Экран iPhone 13", "дисплей iphone 13") and fits("Резина R16", "шины r16")


def test_flats():
    for title in ("Продаю 2-комн. кв.", "Двушка", "2-комнатная квартира"):
        assert fits(title, "2 комнатная квартира")
    assert not fits("Комната в 2-комнатной квартире", "2 комнатная квартира") and not fits("3-комн. кв.", "2 комнатная квартира")
    assert not fits("Продается 4-х комнатная квартира, дом 13/2", "2 комнатная квартира")


# 126
@pytest.mark.parametrize(("title", "kind"), [
    ("почти новый iPhone 13", "used"), ("iPhone 13 в состоянии нового", "used"), ("iPhone 13 новое состояние", "used"), ("Новая батарея, iPhone 13", ""),
    ("iPhone 13 новый экран", ""), ("iPhone 13. Новый чехол в подарок", ""), ("Новый Год скидка iPhone 13", ""), ("Новые цены! iPhone 13", ""),
    ("Новый iPhone 13", "new"), ("Новый чехол iPhone 13", "new"), ("iPhone 13 новый, запечатан", "new")])
def test_new_is_about_the_thing_itself(title, kind):
    assert condition_kind("", title) == kind


# 140
def test_weight_is_guessed_by_the_goods():
    assert auto.weigh("PlayStation 5 Slim") == 5 and auto.weigh("iPhone 13") == auto.weigh("Чехол PS5") == 0.5 and auto.weigh("MacBook Air M1") == 3
    fx = StubFx()
    route = {"from": "UZ", "to": "RU", "per_kg": 100, "currency": "RUB"}
    assert [routes.cost(route, 1000, fx, w, g)[0] for w, g in ((None, None), (None, 5), (2, 5))] == [50, 500, 200]
    assert routes.cost({**route, "weight_kg": 1}, 1000, fx, None, 5)[0] == 100  # свой вес маршрута важнее догадки
    light, heavy = (routes.best(1000, "RUB", 90000, "RUB", "olx", "avito", fx, {"auto": ["shipping"]}, [], None, g) for g in (0.5, 5))
    assert heavy.profit_rub < light.profit_rub
