"""Один товар, написанный по-разному: ответ поиска обязан совпадать. Группы нашёл прогон тысяч запросов."""
from __future__ import annotations

import pytest

from lohvizor import compare
from lohvizor.normalize import one_name

GROUPS = [
    (["ps5", "ps 5", "пс5", "playstation 5", "PlayStation5", "сони плейстейшн 5", "плейстейшен 5"],
     ["Sony PlayStation 5 Slim GTA 6, 700 игр, Digital", "Игровая приставка Sony PlayStation 5 PS5 с дисководом"],
     ["Джойстики на PS5 DualSense", "Игры для PlayStation 5"]),
    (["rtx 3070", "rtx3070", "RTX-3070"], ["Видеокарта Palit RTX 3070 GamingPro", "Видеокарта RTX3070 8gb"],
     ["Asus TUF Dash F15, RTX 3070, i7-11370H", "RTX 3070 Ti Gaming X"]),
    (["rtx 3070 ti", "rtx3070ti", "RTX-3070 ti"], ["MSI GeForce RTX 3070 Ti Gaming", "Inno3D RTX3070Ti iChill"], ["Palit RTX 3070 8GB"]),
    (["rx 580", "rx580"], ["Sapphire Nitro+ RX 580", "Видеокарта rx580 8gb"], ["RX 5800"]),
    (["i5 12400f", "i5-12400f", "core i5 12400f", "intel core i5-12400f"], ["Процессор Intel Core i5-12400F", "i5 12400f box"], ["i5 13400f"]),
    (["apple watch 9", "apple watch series 9", "эпл вотч 9"], ["Apple Watch 9 45mm", "Apple Watch Series 9 45mm"], ["Apple Watch Series 8"]),
    (["steam deck", "steamdeck"], ["Steamdeck OLED 512 гб", "Steam Deck OLED 1TB"], []),
    (["xbox series x", "хбокс сериес х"], ["Xbox Series X 1TB"], ["Xbox Series S"]),
    (["кроссовки nike", "кроссовки найк"], ["Кроссовки Nike осень", "Кроссовки Найк"], ["Кроссовки Adidas"]),
    (["ноутбук asus", "ноутбук асус", "asus ноутбук"], ["Ноутбук Asus TUF"], ["Подставка для ноутбука Asus"]),
    (["sony wh-1000xm5", "sony wh1000xm5", "sony wh 1000xm5"], ["Sony WH-1000 XM5", "Sony wh1000xm5 inkl. Case", "SONY WH 1000 XM 5 B"], ["Sony WH-1000XM4"]),
    (["redmi note 13", "редми нот 13", "xiaomi redmi note 13"], ["Redmi note 13 8/256"], ["Redmi 13 8/256"]),
    (["redmi 13", "редми 13"], ["Смартфон Redmi 13"], ["Редми Ноте 13 8/256", "Redmi not 13"]),
    (["iphone 13", "айфон 13", "i phone 13", "apple iphone 13", "iphone13"], ["Восстановленный Apple Смартфон Айфон 13 256 Гб"], ["iPhone 13 Pro"]),
    (["iphone 15 pro", "Iphone15 pro", "iphone 15pro", "айфон15 про", "айфон 15 про"], ["iPhone 15 Pro 128gb", "Айфон 15 про 256"], ["iPhone 15 Pro Max", "iPhone 15"]),
    (["игровой пк", "игровой pc", "пк игровой"], ["Игровой ПК RTX 3070"], []),
    (["пылесос dyson", "dyson пылесос", "пылесос дайсон"], ["Пылесос Dyson V11"], ["Батарея для пылесоса Dyson V11"]),
]


@pytest.mark.parametrize(("queries", "fits", "alien"), GROUPS, ids=[g[0][0] for g in GROUPS])
def test_same_answer(queries: list[str], fits: list[str], alien: list[str]) -> None:
    for query in queries:
        assert [t for t in fits if not compare.relevant(t, query, [])] == [], query
        assert [t for t in alien if compare.relevant(t, query, [])] == [], query


@pytest.mark.parametrize("query", ["диван", "iphone 13", "sofa", "samsung s23", "гитара", "toyota camry 70", "ddr5 32gb"])
def test_plain_query_is_not_touched(query: str) -> None:
    assert one_name(query) == query
