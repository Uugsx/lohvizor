"""Больше подходящих объявлений: следующие страницы выдачи, чехол в придачу, экраны на замену."""
import pytest

from lohvizor import compare, sources
from lohvizor.config import Search
from lohvizor.models import Listing
from lohvizor.sources import ebay, kleinanzeigen, world
from lohvizor.sources.common import leaf


def lot(n):
    return Listing(source="x", ext_id=str(n), title=f"t{n}", url=f"u{n}", price=float(n), currency="USD")


def pages(*sheets):
    asked = []

    def page(n):
        asked.append(n)
        return [lot(i) for i in sheets[n - 1]] if n <= len(sheets) else []
    return page, asked


def test_one_page_by_default():
    page, asked = pages([1, 2], [3])
    assert [x.ext_id for x in leaf(page, Search("a", "a"))] == ["1", "2"] and asked == [1]


def test_next_page_only_when_needed():
    page, asked = pages([1, 2], [2, 3], [4])
    got = leaf(page, Search("a", "a", limit=9, pages=3))
    assert [next(got).ext_id, next(got).ext_id] == ["1", "2"] and asked == [1]
    assert [x.ext_id for x in got] == ["3", "4"] and asked == [1, 2, 3]


def test_same_page_again_stops():
    page, asked = pages([1, 2], [1, 2], [5])
    assert len(list(leaf(page, Search("a", "a", limit=9, pages=3)))) == 2 and asked == [1, 2]


def test_limit_and_filter():
    page, _ = pages([1, 2], [3, 4], [5])
    assert [x.ext_id for x in leaf(page, Search("a", "a", limit=2, pages=3), keep=lambda x: x.price > 2)] == ["3", "4"]


class Web:
    cfg = None

    def __init__(self):
        self.urls = []

    def get(self, url, **kw):
        self.urls.append(url)
        return type("R", (), {"text": "", "url": url})()


@pytest.mark.parametrize(("key", "second"), [("kijiji", "/page-2/k0l0?"), ("marktplaats", "&offset=60"), ("chotot", "&o=50"), ("tori", "&page=2")])
def test_second_page_address(monkeypatch, key, second):
    urls = []
    monkeypatch.setattr(world.access, "ask", lambda f, url, *a, **k: (urls.append(url), ("", "direct"))[1])
    monkeypatch.setattr(world, "parse", lambda text, site: [lot(len(urls))])
    list(world.fetch(None, Search("a", "iphone 13", pages=2), world.SITES[key]))
    assert len(urls) == 2 and second in urls[1] and second not in urls[0] and "{" not in "".join(urls)


def test_site_without_pages_asks_once(monkeypatch):
    urls = []
    monkeypatch.setattr(world.access, "ask", lambda f, url, *a, **k: (urls.append(url), ("", "direct"))[1])
    monkeypatch.setattr(world, "parse", lambda text, site: [lot(len(urls))])
    list(world.fetch(None, Search("a", "iphone 13", pages=4), world.SITES["karrot_us"]))
    assert len(urls) == 1


def test_kleinanzeigen_second_page(monkeypatch):
    web = Web()
    monkeypatch.setattr(kleinanzeigen, "parse", lambda html: [lot(len(web.urls))])
    list(kleinanzeigen.fetch(web, Search("a", "iphone 13", pages=2)))
    assert "seite:2/" in web.urls[1] and "sortierung:neueste" in web.urls[1]


def test_ebay_adds_best_match(monkeypatch):
    urls = []
    monkeypatch.delenv(ebay.TOKEN_ENV, raising=False)
    monkeypatch.setattr(ebay, "get_text", lambda f, url: urls.append(url) or "")
    monkeypatch.setattr(ebay, "parse_html", lambda html: [lot(len(urls))])
    assert len(list(ebay.fetch(None, Search("a", "iphone 16", pages=4)))) == 2
    assert "_sop=10" in urls[0] and "_sop=12" in urls[1]
    urls.clear()
    list(ebay.fetch(None, Search("a", "iphone 16")))
    assert len(urls) == 1  # слежение берёт только новые


def test_closed_sites_are_not_leafed():
    assert not {"avito", "ozon", "wildberries", "vinted", "vinted_uk", "njuskalo"} & sources.LEAFED


@pytest.mark.parametrize("title", [
    "iPhone 13 - 128GB - Voll funktionsfähig + Hülle,Folie & Ladekabel", "Apple iPhone 13 128GB + 2 Hüllen + OVP",
    "IPhone 13, Б/у, 128 ГБ, Синий, Защитное стекло, Чехол, В рассрочку", "iPhone 13 blå med deksel",
    "Apple iPhone 13 128GB blå med MagSafe-deksel", "Apple iPhone 13 rosa smartphone med blått skal",
    "Telemóvel iPhone 13 + 6 Capas", "Apple iPhone 13 128GB ピンク 本体 新品ケース付", "iPhone 13 display 100% original"])
def test_phone_with_a_case_is_a_phone(title):
    assert compare.relevant(title, "iphone 13", [])


@pytest.mark.parametrize("title", [
    "Hülle iPhone 13", "Чехол айфон 13. 14", "Capa iphone 13 North Face", "Чехол для iPhone 13 и 14", "Display iPhone 13",
    "Wyświetlacz LCD do Apple iPhone 13 OLED", "New - Burga iPhone 13 Case", "Nieuw hoesje iphone 13",
    "iphone 13 silicone case w magsafe", "Hülle und Folie iPhone 13", "iPhone 13 Magsafe Case Silicone"])
def test_a_case_is_not_a_phone(title):
    assert not compare.relevant(title, "iphone 13", [])


def test_screen_is_found_when_asked():
    assert compare.relevant("Display iPhone 13", "display iphone 13", [])


def test_finnish_console_and_bare_drive():
    assert compare.relevant("PlayStation 5 -pelikonsoli levyasemallinen", "playstation 5", [])
    assert not compare.relevant("PlayStation 5 peli Dead Island", "playstation 5", [])
    assert not compare.relevant("Sony - Playstation 5 (PS5) - Disc Drive Only", "playstation 5", [])


@pytest.mark.parametrize("shop", ["dns", "mvideo"])
def test_shop_says_when_page_came_empty(shop):
    from lohvizor.sources import dns, mvideo
    site = {"dns": dns, "mvideo": mvideo}[shop]
    link = {"dns": "https://www.dns-shop.ru/product/8e2d3c4b5a69/x/", "mvideo": "https://www.mvideo.ru/products/400"}[shop]

    def ask(text):
        web = type("W", (), {"get": lambda self, *a, **k: type("R", (), {"text": text})()})()
        return list(site.fetch(web, Search("a", "iphone 13", limit=40)))
    with pytest.raises(RuntimeError, match="без товаров"):
        ask("[Каталог](https://example.com) Москва Войти")
    assert ask("По запросу ничего не найдено") == []
    assert ask(f"[iPhone 13]({link}) Нет в наличии") == []  # товар есть, но распродан
    assert ask("Найдено 0 товаров") == []


BAZOS = """<div class="inzeraty inzeratyflex"><div class="inzeratynadpis"><a href="/inzerat/198308859/x.php"><img class="obrazek" src="https://www.bazos.sk/img/1.jpg"/></a>
<h2 class="nadpis"><a href="/inzerat/198308859/x.php">Iphone 13 256 GB</a></h2><span> - [25.12. 2026]</span><br/><div class="popis">Predám</div></div>
<div class="inzeratycena"><b><span>   {} </span></b></div><div class="inzeratylok">Bratislava<br/>811 01</div></div>"""


@pytest.mark.parametrize(("zone", "text", "price", "currency"), [("sk", "300 €", 300, "EUR"), ("cz", "7 500 Kč", 7500, "CZK"), ("cz", "Dohodou", None, "CZK")])
def test_bazos_card(zone, text, price, currency):
    from lohvizor.sources import bazos
    lot, = bazos.parse(BAZOS.format(text), f"bazos_{zone}", f"https://mobil.bazos.{zone}")
    assert (lot.price, lot.currency, lot.city, lot.published_at) == (price, currency, "Bratislava", "2026-12-25")
    assert lot.url == f"https://mobil.bazos.{zone}/inzerat/198308859/x.php" and lot.ext_id == "198308859" and lot.images


def bazos_urls(query, limit=50):
    from lohvizor.sources import simple_search
    urls = []

    def get(self, url, **kw):
        urls.append(url)
        if "//elektro." in url:
            raise RuntimeError(f"GET {url} failed: HTTP 404")
        return type("R", (), {"text": BAZOS.format("300 €")})()
    got = list(sources.fetch("bazos_sk", type("W", (), {"get": get})(), simple_search("bazos_sk", query, limit)))
    return urls, got


def test_bazos_opens_only_allowed_pages():
    urls, got = bazos_urls("iPhone 13")
    assert urls == ["https://mobil.bazos.sk/inzeraty/iphone-13/"] and len(got) == 1
    assert bazos_urls("PlayStation 5")[0] == ["https://pc.bazos.sk/inzeraty/playstation-5/"]
    urls, got = bazos_urls("detský kočík")
    assert urls[1] == "https://dom.bazos.sk/inzeraty/detsky-kocik/" and len(got) == 1  # раздел без такого товара не ошибка
    assert not any("hledat" in u for u in urls)
    assert bazos_urls("айфон")[0] == []


def test_preloved_rows():
    card = """<li class="search-result" data-advert-id="{i}"><span data-test-element="advert-type">{kind}</span>
    <h2><a class="search-result__title" href="/adverts/show/{i}/x?link=search">{title}</a></h2><span itemprop="price">£1,250</span>
    <span data-test-element="advert-location">Newark</span></li>"""
    html = card.format(i=1, kind="For Sale", title="iPhone 13") + card.format(i=2, kind="Wanted", title="iPhone") + card.format(i=3, kind="For Sale", title="SOLD iPhone")
    lot, = world.parse(html, world.SITES["preloved"])
    assert (lot.title, lot.price, lot.currency, lot.city, lot.url) == ("iPhone 13", 1250, "GBP", "Newark", "https://www.preloved.co.uk/adverts/show/1/x")


def test_wheel_and_game_are_not_a_console():
    for title in ("Thrustmaster T-GTII PS5, PS4 & PC with Next Level", "Assassin's Creed Shadows Playstation 5 PS5 Καινο"):
        assert not compare.relevant(title, "playstation 5", [])
