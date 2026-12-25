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
