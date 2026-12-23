"""Цены в магазинах: разметка, слежение, скидки по словам."""
import json
import socket
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from lotvizor import flip, server, shops
from lotvizor.db import Db
from lotvizor.i18n import english
from lotvizor.models import Listing
from lotvizor.sources import avito

from .test_server import yaml_cfg

URL = "https://shop.example/p/1"


def page(price, stock="InStock"):
    data = {"@context": "https://schema.org", "@graph": [{"@type": "BreadcrumbList"}, {"@type": "Product", "name": "Наушники AKG K361", "offers": [
        {"@type": "Offer", "price": f"{price}.00", "priceCurrency": "RUB", "availability": f"https://schema.org/{stock}"}]}]}
    return f'<html><h1>Наушники</h1><script type="application/ld+json">{json.dumps(data)}</script></html>'


CARD = """<article class="deal-card" data-permalink="deals/{n}" data-gtm-deal-id="{n}" data-gtm-store="OZON">
<span>9°</span><a href="/deals/{n}">{title}</a><span>{price}₽</span><span>9 000₽</span><p>Выходит 15 ₽ за штуку</p></article>"""


class Net:
    """Сеть понарошку: адрес → страница или ошибка."""

    def __init__(self, **pages):
        self.pages, self.asked = {URL: page(9000)}, []

    def get(self, url, params=None, **kw):
        self.asked.append(url)
        got = self.pages[url]
        if isinstance(got, Exception):
            raise got
        return SimpleNamespace(text=got, url=url)


@pytest.fixture(autouse=True)
def dns(monkeypatch):
    table = {"shop.example": "93.184.216.34", "router.example": "192.168.1.1"}

    def look(host, port, *a, **k):
        if host not in table:
            raise socket.gaierror
        return [(0, 0, 0, "", (table[host], 0))]
    monkeypatch.setattr(shops.socket, "getaddrinfo", look)


@pytest.fixture
def db(tmp_path):
    d = Db(tmp_path / "x.sqlite3")
    yield d
    d.close()


@pytest.mark.parametrize(("html", "want"), [
    (page(9000), (9000, "RUB", True)), (page(500, "OutOfStock"), (500, "RUB", False)),
    ('<h1>Мышь</h1><meta itemprop="price" content="1942"><meta itemprop="priceCurrency" content="RUR">', (1942, "RUB", True)),
    ('<title>Мышь</title><meta property="product:price:amount" content="1 299,50"><meta property="product:price:currency" content="KZT">', (1299.5, "KZT", True))])
def test_read_price(html, want):
    got = shops.read(html)
    assert (got["price"], got["currency"], got["in_stock"]) == want
    assert got["title"]


def test_page_without_price():
    assert shops.read("<h1>Клавиатуры</h1><script type='application/ld+json'>{плохой json</script>") is None


@pytest.mark.parametrize("url", ["https://router.example/x", "http://localhost/x", "ftp://shop.example/x", "https://a:b@shop.example/x",
                                 "https://shop.example:8765/x", "https://nowhere.example/", "https://www.ozon.ru/product/1", "просто текст"])
def test_bad_links_are_refused(url):
    with pytest.raises(shops.ShopError):
        shops.check_url(url)


def test_browser_check_is_a_refusal(db):
    net = Net()
    net.pages[URL] = "<title>Проверка браузера…</title>"
    with pytest.raises(shops.ShopError, match="не пускает"):
        shops.add(db, net, URL, None)


def test_drop_is_told_once(db):
    net, said = Net(), []
    item = shops.add(db, net, URL, None)
    assert shops.add(db, net, URL, None) == item  # второй раз та же строка
    assert shops.check(db, net, said.append) == 0  # только что смотрели
    for price, told in ((9000, 0), (8950, 0), (8000, 1), (8000, 1), (8500, 1)):
        net.pages[URL] = page(price)
        shops.check(db, net, said.append, every=0)
        assert len(said) == told, price
    assert "8 000 ₽, было 8 950 ₽" in said[0]
    row = shops.state(db)["items"][0]
    assert (row["price"], row["first"], row["low"]) == (8500, 9000, 8000)
    shops.remove(db, item)
    assert shops.state(db)["items"] == []


def test_target_and_stock(db):
    net, said = Net(), []
    shops.add(db, net, URL, 7000)
    for price, stock, told in ((8000, "InStock", 0), (6900, "OutOfStock", 0), (6900, "InStock", 1), (6800, "InStock", 1)):
        net.pages[URL] = page(price, stock)
        shops.check(db, net, said.append, every=0)
        assert len(said) == told, (price, stock)


def test_shop_that_stopped_answering_keeps_last_price(db):
    net = Net()
    shops.add(db, net, URL, None)
    net.pages[URL] = RuntimeError("GET x failed: shop.example blocked 403")
    shops.check(db, net, pytest.fail, every=0)
    row = shops.state(db)["items"][0]
    assert (row["price"], row["error"]) == (9000, "shop.example не пускает программы")


def test_discounts_by_words(db):
    net, said, new = Net(), [], shops.PEPPER + "/new"
    net.pages[new] = CARD.format(n=1, title="Наушники AKG K361", price="4 990") + CARD.format(n=2, title="Туалетная бумага", price="383")
    shops.add_words(db, "наушники akg", 5000)
    assert shops.collect(db, net, said.append) == 2
    assert len(said) == 1
    assert "OZON: 4 990 ₽, было 9 000 ₽" in said[0]
    assert shops.collect(db, net, said.append) == 0  # рано
    net.pages[new] += CARD.format(n=3, title="Наушники AKG N9", price="19 990")
    assert shops.collect(db, net, said.append, every=0) == 1
    assert len(said) == 1  # дороже предела
    assert [x["id"] for x in shops.state(db)["words"][0]["found"]] == ["1"]


def test_empty_word_shows_similar(db):
    """Слово не встретилось: вкладка не пустая, рядом лежит свежее по отдельным словам."""
    net, new = Net(), shops.PEPPER + "/new"
    net.pages[new] = CARD.format(n=1, title="Туалетная бумага", price="383") + CARD.format(n=2, title="Чехол для наушников", price="499")
    shops.add_words(db, "наушники akg", None)
    shops.collect(db, net, lambda _: None)
    w = shops.state(db)["words"][0]
    assert w["found"] == []
    assert [x["id"] for x in w["near"]] == ["2"]  # совпало по «наушников»
    net.pages[new] = CARD.format(n=3, title="Наушники AKG K361", price="4 990")
    shops.collect(db, net, lambda _: None, every=0)
    w = shops.state(db)["words"][0]
    assert [x["id"] for x in w["found"]] == ["3"]
    assert w["near"] == []  # точное нашлось — ближайшее не нужно


def test_page_api(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lotvizor.fetcher = Net()
    web = TestClient(api)
    item = web.post("/api/shops", json={"url": URL}).json()["id"]
    assert web.get("/api/shops").json()["items"][0]["title"] == "Наушники AKG K361"
    refused = web.post("/api/shops", json={"url": "https://www.ozon.ru/product/1"})
    assert refused.status_code == 422
    assert "не пускает" in refused.json()["detail"]
    assert web.delete(f"/api/shops/{item}").json() == {"ok": True}
    api.lotvizor.fetcher.pages[shops.PEPPER + "/new"] = CARD.format(n=1, title="Наушники AKG", price="500")
    word = web.post("/api/shops/words", json={"words": "наушники akg"}).json()["id"]
    assert len(web.get("/api/shops").json()["words"][0]["found"]) == 1
    web.delete(f"/api/shops/words/{word}")
    assert web.get("/api/shops").json()["words"] == []


def test_messages_have_english():
    assert english("shop.example: 8 000 ₽, было 9 000 ₽") == "shop.example: 8 000 ₽, was 9 000 ₽"


def test_avito_price_mark():
    badge = {"payload": {"badges": [{"title": "Оплата частями"}, {"title": "Рыночная цена"}]}}
    item = avito._item_from_api({"id": 1, "title": "PlayStation 5", "price": 20000, "iva": {"BadgeBarStep": [badge]}})
    assert item.raw["mark"] == "Рыночная цена"
    market = [(Listing(source="avito", ext_id=str(n), title="PlayStation 5", url=""), 30000.0) for n in range(10, 20)]
    plain = flip.estimate(Listing(source="avito", ext_id="2", title="PlayStation 5", url=""), 25000, market, {})
    marked = flip.estimate(item, 25000, market, {})
    assert "site" not in plain["why"]
    assert marked["why"] == [*plain["why"], "site"]
    assert marked["trust"] != "high"
