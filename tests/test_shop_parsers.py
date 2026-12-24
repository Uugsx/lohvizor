"""Магазины по России через читалку: разбор живой разметки, мусор и дубли не попадают в выдачу."""
from lohvizor.sources import dns, mvideo

# реальная разметка читалки: подпись картинки, ссылка на лот, рейтинг, цена отдельной строкой
DNS = """[![Image 19: SSD Samsung 990 PRO 2TB MZ-V9P2T0BW](https://c.dns-shop.ru/a.webp)![Image 20: SSD Samsung 990 PRO 2TB](https://c.dns-shop.ru/b.webp)](https://www.dns-shop.ru/product/9f1a2b3c4d5e/samsung/)
[**4.92**|2.9k отзывов](https://www.dns-shop.ru/product/9f1a2b3c4d5e/samsung/?opinion=1)
[SSD Samsung 990 PRO 2TB [MZ-V9P2T0BW]](https://www.dns-shop.ru/product/9f1a2b3c4d5e/samsung/ "SSD")
[Сравнить](https://www.dns-shop.ru/product/9f1a2b3c4d5e/samsung/)
92 999₽
от 9 066₽ / мес
[![Image 21: Приставка Sony PlayStation 5 Slim](https://c.dns-shop.ru/c.webp)](https://www.dns-shop.ru/product/8e2d3c4b5a69/sony/)
[Приставка Sony PlayStation 5 Slim [1 ТБ]](https://www.dns-shop.ru/product/8e2d3c4b5a69/sony/ "Sony")
64 999₽
"""

# без цены: карточка есть, товара нет
DNS_EMPTY = """[![Image 5: Наушники Sony WH-1000XM5](https://c.dns-shop.ru/d.webp)](https://www.dns-shop.ru/product/7a1b2c3d4e5f/sony/)
[Наушники Sony WH-1000XM5](https://www.dns-shop.ru/product/7a1b2c3d4e5f/sony/ "Sony")
"""

MVIDEO = """[![Image 3: SSD Samsung 990 PRO 2TB](https://c.mvideo.ru/1.webp) +300 бонусов +125 92 999 ₽ SSD Samsung 990 PRO 2TB MZ-V9P2T0BW](https://www.mvideo.ru/products/30012345)
[![Image 4: Приставка Sony PlayStation 5](https://c.mvideo.ru/2.webp) +125 64 999 ₽ Приставка Sony PlayStation 5 Slim 1TB](https://www.mvideo.ru/products/30054321)
"""

MVIDEO_EMPTY = """[![Image 9: Наушники Sony](https://c.mvideo.ru/3.webp) Наушники Sony WH-1000XM5](https://www.mvideo.ru/products/sony-xm5-30099999)
"""


def test_dns_takes_title_price_and_id():
    got = dns.parse(DNS)
    assert [x.ext_id for x in got] == ["9f1a2b3c4d5e", "8e2d3c4b5a69"]
    assert got[0].title == "SSD Samsung 990 PRO 2TB MZ-V9P2T0BW"
    assert got[0].price == 92_999
    assert got[0].currency == "RUB"
    assert got[0].url == "https://www.dns-shop.ru/product/9f1a2b3c4d5e/samsung/"


def test_dns_skips_card_without_price():
    assert dns.parse(DNS_EMPTY) == []


def test_dns_does_not_duplicate_by_second_link():
    got = dns.parse(DNS)
    assert len(got) == len({x.ext_id for x in got})


def test_dns_installment_and_rating_are_not_prices():
    text = DNS.replace("92 999₽", "от 9 066₽ / мес")
    assert dns.parse(text)[0].price == 64_999


def test_mvideo_takes_price_without_bonus():
    got = mvideo.parse(MVIDEO)
    assert [x.ext_id for x in got] == ["30012345", "30054321"]
    assert got[0].price == 92_999
    assert got[1].title == "Приставка Sony PlayStation 5"


def test_mvideo_skips_card_without_price():
    assert mvideo.parse(MVIDEO_EMPTY) == []


def test_new_shops_are_registered_as_russian():
    from lohvizor.sources import REGISTRY

    for key in ("dns", "mvideo"):
        assert REGISTRY[key].shop
        assert REGISTRY[key].country == "RU"


def test_dns_skips_goods_out_of_stock():
    """Цена у распроданного на странице остаётся, а купить его нельзя."""
    first, second = DNS.split("[![Image 21")
    got = dns.parse(first + "Нет в наличии\nУведомить\n[![Image 21" + second + "Купить\n")
    assert [(x.ext_id, x.raw["mark"]) for x in got] == [("8e2d3c4b5a69", "В наличии")]


def test_dns_does_not_borrow_next_price():
    first, second = DNS.split("[![Image 21")
    got = dns.parse(first.replace("92 999₽\n", "") + "[![Image 21" + second)
    assert [x.ext_id for x in got] == ["8e2d3c4b5a69"]


def test_unknown_stock_is_not_called_available():
    assert {x.raw["mark"] for x in dns.parse(DNS)} == {""}


def test_mvideo_skips_goods_out_of_stock():
    first, second = MVIDEO.strip().split("\n")
    got = mvideo.parse(first + "\nНет в наличии\n" + second + "\nВ корзину\n")
    assert [(x.ext_id, x.raw["mark"]) for x in got] == [("30054321", "В наличии")]


def test_wildberries_and_ozon_stock():
    import json
    from pathlib import Path

    from lohvizor.sources import ozon, wildberries
    fix = Path(__file__).parent / "fixtures"
    data = json.loads((fix / "wildberries.json").read_text(encoding="utf-8"))
    data["products"][0]["totalQuantity"] = 0
    assert [x.ext_id for x in wildberries.parse(data)] == [str(data["products"][1]["id"])]
    shop = json.loads((fix / "ozon.json").read_text(encoding="utf-8"))
    assert {x.raw["mark"] for x in ozon.parse(shop)} == {"В наличии"}
    key = next(k for k in shop["widgetStates"] if k.startswith("tileGridDesktop"))
    tile = json.loads(shop["widgetStates"][key])
    tile["items"][0]["multiButton"] = {"ozonButton": {"type": "notify", "text": "Узнать о поступлении"}}
    shop["widgetStates"][key] = json.dumps(tile)
    assert len(ozon.parse(shop)) == 1


def test_mvideo_bonus_is_not_glued_to_price():
    """Живой случай: iPhone за 22 миллиарда, 22 100 бонусов приклеились к 441 990 ₽."""
    for text, price in (("+22 100 441 990 ₽", 441_990), ("22 100 441 990 ₽", 441_990), ("+5 369 105 223 ₽", 105_223),
                        ("+125 105 223 ₽", 105_223), ("+1 250 25 000 ₽", 25_000), ("+300 бонусов +125 92 999 ₽", 92_999),
                        ("1 250 000 ₽", 1_250_000), ("105 223 ₽", 105_223)):
        assert mvideo._price(text) == price, text


def test_saved_glued_prices_are_repaired(tmp_path):
    from lohvizor.db import Db

    db = Db(tmp_path / "x.db")
    for uid, price in (("mvideo:1", 22_100_441_990), ("mvideo:2", 92_999), ("olx:1", 18_687_730)):
        source, ext = uid.split(":")
        db.conn.execute("INSERT INTO price_log (uid, price, currency, ts) VALUES (?, ?, 'RUB', 1)", (uid, price))
        assert source and ext
    db.conn.commit()
    assert db.unglue() == 1 and db.unglue() == 0
    assert [r[0] for r in db.conn.execute("SELECT price FROM price_log ORDER BY uid")] == [441_990, 92_999, 18_687_730]
    db.close()


def test_photo_hosts():
    from lohvizor.sources import wildberries

    # пары vol и сервер сверены с настоящими фото 24.12.2026
    for vol, host in ((2002, 13), (4893, 27), (8497, 38), (10478, 42), (12894, 45), (16059, 49), (20001, 54), (23545, 59), (24930, 60),
                      (143, 1), (144, 2), (4565, 25), (9605, 40), (33413, 71)):
        assert f"basket-{host:02d}." in wildberries.photo({"id": vol * 100_000 + 7}), vol
    assert mvideo.parse(MVIDEO)[0].images == ["https://c.mvideo.ru/1.webp"]
