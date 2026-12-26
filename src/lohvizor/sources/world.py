"""Площадки мира с простой выдачей: одна строка в SITES и общий разбор.

Берём только то, что сайт отдаёт обычным запросом и не закрывает в robots.txt.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urljoin, urlsplit

from bs4 import BeautifulSoup

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from . import access
from .common import HTML_HEADERS, leaf, price_text

Rows = Iterator[dict[str, Any]]
_NEXT = re.compile(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
_STYRIA_CARD = re.compile(r"### \[(?P<title>[^\]]+)\]\((?P<url>https://www\.\w+\.\w+/[^)\s]+-oglas-(?P<id>\d+))\)")
_STYRIA_PRICE = re.compile(r"\)\s*(?P<price>\d[\d.]*)\s*€")  # цена сразу за ссылкой на лот
_STYRIA_WHEN = re.compile(r"(?P<date>\d{2}\.\d{2}\.\d{4})\.(?P<city>[^\n]*)")
_VINTED = re.compile(r"^(?P<title>.+?), [^,:]{2,25}: .*?, (?P<price>\d[\d\s\u00a0.,]*[^\d\s,]{1,4}|[^\d\s,]{1,4}\s?\d[\d.,]*), [^:]*$", re.S)


@dataclass(frozen=True)
class Site:
    key: str
    title: str
    country: str
    currency: str
    url: str              # {q}: запрос
    rows: Callable[[str], Rows]
    city: bool = True     # площадка пишет город в выдаче
    city_url: str = ""    # добавка к url: сайт сам ищет по городу {city}
    region: str = ""      # выдача уже ограничена этим местом
    reader: bool = False  # сайт закрыт для программ: берём через читалку markdown
    more: str = ""        # добавка для следующих страниц: {n} номер, {skip} сколько пропустить; нет: сайт дальше не пускает
    step: int = 0         # на сколько сдвигать {skip}


# ---------- помощники ----------
def _dig(data: Any, *path: str | int) -> Any:
    for step in path:
        try:
            data = data[step]
        except (KeyError, IndexError, TypeError):
            return None
    return data


def _next(html: str) -> Any:
    m = _NEXT.search(html)
    if not m:
        raise RuntimeError("страница без данных: площадка изменила вёрстку или просит проверку")
    return json.loads(m[1])


def _iso(day: str) -> str:
    """21.12.2026 -> 2026-12-21: так же, как остальные площадки отдают дату."""
    try:
        return datetime.strptime(day, "%d.%m.%Y").date().isoformat()
    except ValueError:
        return ""


def _stamp(value: Any) -> str:
    """Секунды или миллисекунды с 1970 года -> ISO."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ""
    return datetime.fromtimestamp(number / 1000 if number > 1e11 else number, UTC).isoformat()


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def _text(node: Any) -> str:
    return node.get_text(" ", strip=True) if node else ""


def _walk(data: Any) -> Iterator[list[Any]]:
    if isinstance(data, dict):
        if isinstance(data.get("itemListElement"), list) and data.get("@type") != "BreadcrumbList":
            yield data["itemListElement"]
        for value in data.values():
            yield from _walk(value)
    elif isinstance(data, list):
        for value in data:
            yield from _walk(value)


# ---------- разбор ----------
def schema(html: str) -> Rows:
    """Разметка schema.org ItemList: ею пользуются многие площадки."""
    for script in _soup(html).select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except ValueError:
            continue
        for items in _walk(data):
            for entry in items:
                item = _dig(entry, "item")
                offer = _dig(item, "offers")
                if not isinstance(item, dict) or not isinstance(offer, dict):
                    continue
                state = str(offer.get("itemCondition") or item.get("itemCondition") or "").lower()
                image = item.get("image")
                price = offer.get("price") or offer.get("lowPrice")  # AggregateOffer отдаёт вилку цен
                yield {"title": item.get("name"), "url": item.get("url"), "price": price,
                       "currency": offer.get("priceCurrency"), "id": item.get("sku"),
                       "city": _dig(offer, "availableAtOrFrom", "name"),
                       "seller": _dig(offer, "seller", "name"), "description": item.get("description"),
                       "images": image if isinstance(image, list) else [image],
                       "condition": "new" if state.endswith("newcondition") else "used" if "used" in state else ""}


def craigslist(html: str) -> Rows:
    soup = _soup(html)
    for card in soup.select("li.cl-static-search-result"):
        link = card.select_one("a[href]")
        yield {"title": card.get("title"), "url": link and link["href"],
               "price": _text(card.select_one(".price")), "city": _text(card.select_one(".location"))}


def kijiji(html: str) -> Rows:
    for key, ad in (_dig(_next(html), "props", "pageProps", "__APOLLO_STATE__") or {}).items():
        if "Listing:" in key:
            cents = _dig(ad, "price", "amount")
            yield {"id": ad.get("id"), "title": ad.get("title"), "url": ad.get("url"),
                   "price": cents / 100 if cents else None, "city": _dig(ad, "location", "name"),
                   "published": ad.get("activationDate"), "images": ad.get("imageUrls"),
                   "description": ad.get("description")}


def preloved(html: str) -> Rows:
    """Preloved: только «For Sale», «Wanted» и «Sold» пропускаем."""
    for card in BeautifulSoup(html, "lxml").select("li.search-result[data-advert-id]"):
        name = card.select_one("a.search-result__title")
        kind = _text(card.select_one("[data-test-element=advert-type]"))
        if not name or kind.lower() != "for sale" or re.match(r"\W*(?:sold|wanted)\b", _text(name), re.I):
            continue
        cost, image = card.select_one("[itemprop=price]"), card.select_one("img.media-item[src]")
        yield {"id": card["data-advert-id"], "title": _text(name), "url": str(name["href"]).split("?")[0],
               "price": price_text(_text(cost), "GBP")[0], "city": _text(card.select_one("[data-test-element=advert-location]")),
               "images": image["src"] if image else None, "description": _text(card.select_one("[itemprop=description]"))}


def leboncoin(html: str) -> Rows:
    for ad in _dig(_next(html), "props", "pageProps", "searchData", "ads") or []:
        yield {"id": ad.get("list_id"), "title": ad.get("subject"), "url": ad.get("url"),
               "price": _dig(ad, "price", 0), "city": _dig(ad, "location", "city"),
               "images": _dig(ad, "images", "urls"), "seller": _dig(ad, "owner", "name"),
               "business": _dig(ad, "owner", "type") == "pro", "description": ad.get("body")}


def adevinta_nl(text: str) -> Rows:
    """Marktplaats и 2dehands. Блок topBlock пропускаем: это реклама магазинов."""
    data = json.loads(text)
    for ad in data.get("listings") or []:
        kind = _dig(ad, "priceInfo", "priceType")
        cents = _dig(ad, "priceInfo", "priceCents")
        yield {"id": ad.get("itemId"), "title": ad.get("title"), "url": ad.get("vipUrl"),
               "price": cents / 100 if cents and kind in ("FIXED", "MIN_BID") else None,
               "city": _dig(ad, "location", "cityName"), "seller": _dig(ad, "sellerInformation", "sellerName"),
               "images": ["https:" + u if u.startswith("//") else u for u in ad.get("imageUrls") or []],
               "business": bool(_dig(ad, "sellerInformation", "showWebsiteUrl")), "description": ad.get("description")}


def willhaben(html: str) -> Rows:
    ads = _dig(_next(html), "props", "pageProps", "searchResult", "advertSummaryList", "advertSummary")
    for ad in ads or []:
        info = {a["name"]: _dig(a, "values", 0) for a in _dig(ad, "attributes", "attribute") or []}
        yield {"id": ad.get("id"), "title": info.get("HEADING") or ad.get("description"),
               "url": f"/iad/{info['SEO_URL']}" if info.get("SEO_URL") else None,
               "price": info.get("PRICE/AMOUNT") or info.get("PRICE"), "city": info.get("LOCATION"),
               "published": info.get("PUBLISHED_String"), "images": [info.get("MMO")],
               "business": info.get("ISPRIVATE") == "0", "description": info.get("BODY_DYN")}


def jofogas(html: str) -> Rows:
    for ad in _dig(_next(html), "props", "pageProps", "adList", "ads") or []:
        city = next((_dig(p, "values", 0, "label") for p in ad.get("parameters") or [] if p.get("key") == "city"), "")
        yield {"id": ad.get("list_id"), "title": ad.get("subject"), "url": ad.get("url"),
               "price": _dig(ad, "price", "value"), "published": _stamp(_dig(ad, "list_time", "value")),
               "city": city, "description": ad.get("body")}


def styria(html: str) -> Rows:
    """Njuškalo и Bolha: один движок."""
    for card in _soup(html).select("article"):
        link = card.select_one('h3 a[href*="-oglas-"]')
        price = next((t for t in card.stripped_strings if "€" in t), "")
        if not link or not price:
            continue
        when, image = card.select_one("time[datetime]"), card.select_one("img[src]")
        yield {"id": link.get("name"), "title": _text(link), "url": link["href"], "price": price,
               "published": when and when["datetime"], "images": [image and image["src"]],
               "city": _text(when.find_next_sibling("span")) if when else ""}


_STYRIA_TAIL = re.compile(r"\s+[^\s]{1,3}\s+|\s+!\[")  # после города идёт продавец: « b btri», « J Jakov2**5,0**»


def _styr_city(raw: str) -> str:
    """«Krnjevo - Rijeka b btri» -> «Krnjevo - Rijeka»: город и район, без продавца и рейтинга."""
    parts = raw.split(" ![")[0].split(" - ")
    parts[-1] = _STYRIA_TAIL.split(parts[-1])[0].strip()
    return " - ".join(p.strip() for p in parts if p.strip())


def styria_md(text: str) -> Rows:
    """Njuškalo и Bolha через читалку: заголовок ссылкой, ценой и датой отдельными строками."""
    for m in _STYRIA_CARD.finditer(text):
        tail = text[m.end():m.end() + 400]
        price = _STYRIA_PRICE.search(tail)
        when = _STYRIA_WHEN.search(tail)
        if not price:
            continue
        yield {"id": m["id"], "title": m["title"], "url": m["url"], "price": price["price"],
               "published": when and _iso(when["date"]), "city": _styr_city(when["city"]) if when else ""}


def vinted_md(key: str) -> Callable[[str], Rows]:
    """Vinted странового домена: читалка отдаёт те же подписи, что и общий Vinted."""
    def rows(text: str) -> Rows:
        from .vinted import parse as vinted_parse  # vinted и world импортируют друг друга

        for lot in vinted_parse(text, source=key):
            yield {"id": lot.ext_id, "title": lot.title, "url": lot.url, "price": lot.price,
                   "condition": lot.condition, "description": lot.description, "images": lot.images}
    return rows


def vinted(html: str) -> Rows:
    """Подпись фото: «название, brand: …, condition: …, цена, цена с защитой»."""
    for image in _soup(html).select('img[data-testid$="--image--img"]'):
        m = _VINTED.match(str(image.get("alt") or ""))
        card = image.find_parent(attrs={"data-testid": re.compile(r"^product-item-id-\d+$")}) \
            or next(iter(list(image.parents)[2:3]), None)  # без карточки: третий предок, если он есть
        link = card.select_one('a[href*="/items/"]') if card else None
        if m and link:
            url = str(link["href"]).split("?")[0]
            yield {"id": re.search(r"/items/(\d+)", url)[1],  # type: ignore[index]
                   "title": m["title"], "url": url, "price": m["price"], "images": [image.get("src")]}


def avito_ma(html: str) -> Rows:
    ads = _dig(_next(html), "props", "pageProps", "componentProps", "facetedSearchResponse", "ads", "details")
    for ad in ads or []:
        yield {"id": ad.get("listId"), "title": ad.get("title"), "url": f"/vi/{ad.get('listId')}.htm",
               "price": _dig(ad, "price", "withoutCurrency"), "city": _dig(ad, "location", "city", "name"),
               "seller": _dig(ad, "seller", "name"), "published": ad.get("listTime"),
               "business": ad.get("sellerType") not in (None, "PRIVATE"), "description": ad.get("description"),
               "images": [_dig(ad, "media", "defaultImage", "paths", "standard")]}


def tayara(html: str) -> Rows:
    for ad in _dig(_next(html), "props", "pageProps", "searchedListingsAction", "newHits") or []:
        yield {"id": ad.get("id"), "title": ad.get("title"), "url": f"/item/{ad.get('id')}/",
               "price": ad.get("price"), "city": _dig(ad, "location", "governorate"),
               "seller": _dig(ad, "metadata", "publisher", "name"), "images": ad.get("images"),
               "published": _dig(ad, "metadata", "publishedOn"), "description": ad.get("description")}


def mymarket(html: str) -> Rows:
    for query in _dig(_next(html), "props", "pageProps", "dehydratedState", "queries") or []:
        for ad in _dig(query, "state", "data", "data", "Prs") or []:
            yield {"id": ad.get("product_id"), "title": _dig(ad, "lang_data", "title"),
                   "url": f"/en/pr/{ad.get('product_id')}", "price": ad.get("price"),
                   "seller": ad.get("shop"), "business": bool(ad.get("shop")),
                   "images": [_dig(ad, "photos", 0, "large")]}


def chotot(text: str) -> Rows:
    for ad in json.loads(text).get("ads") or []:
        yield {"id": ad.get("list_id"), "title": ad.get("subject"),
               "url": f"https://www.chotot.com/{ad.get('list_id')}.htm", "price": ad.get("price"),
               "city": ad.get("region_name"), "seller": ad.get("account_name"),
               "business": bool(ad.get("company_ad")), "images": [ad.get("image")],
               "published": _stamp(ad.get("list_time")), "description": ad.get("body")}


def yahoo_fleamarket(html: str) -> Rows:
    items = _dig(_next(html), "props", "initialState", "searchState", "search", "result", "items")
    for ad in items or []:
        if ad.get("itemStatus") == "OPEN":
            yield {"id": ad.get("id"), "title": ad.get("title"), "url": f"/item/{ad.get('id')}",
                   "price": ad.get("price"), "published": ad.get("openTime"),
                   "images": [ad.get("thumbnailImageUrl")],
                   "condition": "new" if ad.get("condition") == "new" else "used"}


def jmty(html: str) -> Rows:
    for card in _soup(html).select("li.p-articles-list-item"):
        link = next((a for a in card.select('a[href*="/article-"]') if _text(a)), None)
        price = next((t for t in card.stripped_strings if re.fullmatch(r"[\d,]+円", t)), "")
        if link:
            image, place = card.select_one("img[src]"), card.select_one('a[href^="/"]')
            yield {"title": _text(link), "url": link["href"], "price": price, "city": _text(place),
                   "images": [image and image["src"]]}


def revolico(html: str) -> Rows:
    state = _dig(_next(html), "props", "pageProps", "initialApolloState") \
        or _dig(_next(html), "props", "pageProps", "__APOLLO_STATE__") or {}
    for key, ad in state.items():
        if key.startswith("AdType:"):
            yield {"id": ad.get("id"), "title": ad.get("title"), "url": ad.get("permalink"),
                   # официальный курс песо далёк от рыночного: такие цены не сравниваем
                   "price": ad.get("price") if ad.get("currency") in ("USD", "EUR") else None,
                   "currency": ad.get("currency"), "published": ad.get("updatedOnToOrder")}


# ---------- площадки ----------
CITIES = {"newyork": "New York", "losangeles": "Los Angeles", "chicago": "Chicago", "miami": "Miami",
          "houston": "Houston", "sfbay": "San Francisco", "seattle": "Seattle", "atlanta": "Atlanta"}
VINTED = {"uk": ("GB", "GBP", "co.uk"), "it": ("IT", "EUR", "it"), "es": ("ES", "EUR", "es"),
          "ie": ("IE", "EUR", "ie"), "lt": ("LT", "EUR", "lt"), "cz": ("CZ", "CZK", "cz"),
          "sk": ("SK", "EUR", "sk"), "fr": ("FR", "EUR", "fr"), "us": ("US", "USD", "com")}
_NORDIC = "/recommerce/forsale/search?q={q}&sort=PUBLISHED_DESC"
_LRP = "/lrp/api/search?query={q}&limit=60&sortBy=SORT_INDEX&sortOrder=DECREASING"

SITES: dict[str, Site] = {s.key: s for s in (
    *(Site(f"craigslist_{area}", f"Craigslist {city}", "US", "USD",
           f"https://www.craigslist.org/search/area/{area}?cat=sss&query={{q}}&sort=date", craigslist, region=city)
      for area, city in CITIES.items()),
    Site("karrot_us", "Karrot", "US", "USD", "https://www.karrotmarket.com/us/buy-sell/?search={q}", schema, city=False),
    Site("kijiji", "Kijiji", "CA", "CAD", "https://www.kijiji.ca/b-canada/{path}/{more}k0l0?sort=dateDesc", kijiji, more="page-{n}/"),
    Site("preloved", "Preloved", "GB", "GBP", "https://www.preloved.co.uk/classifieds/all/uk/{q}", preloved),
    Site("revolico", "Revolico", "CU", "USD", "https://www.revolico.com/search?q={q}", revolico, city=False, more="&page={n}"),
    Site("leboncoin", "Leboncoin", "FR", "EUR", "https://www.leboncoin.fr/recherche?text={q}&sort=time", leboncoin,
         city_url="&locations={city}"),
    Site("marktplaats", "Marktplaats", "NL", "EUR", "https://www.marktplaats.nl" + _LRP, adevinta_nl, more="&offset={skip}", step=60),
    Site("tweedehands", "2dehands", "BE", "EUR", "https://www.2dehands.be" + _LRP, adevinta_nl, more="&offset={skip}", step=60),
    Site("willhaben", "willhaben", "AT", "EUR",
         "https://www.willhaben.at/iad/kaufen-und-verkaufen/marktplatz?keyword={q}&sort=1", willhaben, more="&page={n}"),
    Site("blocket", "Blocket", "SE", "SEK", "https://www.blocket.se" + _NORDIC, schema, city=False, more="&page={n}"),
    Site("finn", "FINN", "NO", "NOK", "https://www.finn.no" + _NORDIC, schema, city=False, more="&page={n}"),
    Site("dba", "DBA", "DK", "DKK", "https://www.dba.dk" + _NORDIC, schema, city=False, more="&page={n}"),
    Site("tori", "Tori", "FI", "EUR", "https://www.tori.fi" + _NORDIC, schema, city=False, more="&page={n}"),
    Site("jofogas", "Jófogás", "HU", "HUF", "https://www.jofogas.hu/magyarorszag?q={q}", jofogas, more="&o={n}"),
    Site("njuskalo", "Njuškalo", "HR", "EUR", "https://www.njuskalo.hr/?ctl=search_ads&keywords={q}&sort=new", styria_md,
         reader=True),
    Site("bolha", "Bolha", "SI", "EUR", "https://www.bolha.com/?ctl=search_ads&keywords={q}&sort=new", styria_md,
         reader=True),
    Site("vendora", "Vendora", "GR", "EUR", "https://vendora.gr/items?q={q}", schema, city=False, more="&page={n}"),
    *(Site(f"vinted_{key}", f"Vinted {key.upper()}", country, currency,
           f"https://www.vinted.{zone}/catalog?search_text={{q}}&order=newest_first", vinted_md(f"vinted_{key}"),
           city=False, reader=True)
      for key, (country, currency, zone) in VINTED.items()),
    Site("avito_ma", "Avito.ma", "MA", "MAD", "https://www.avito.ma/fr/maroc/{under}--%C3%A0_vendre", avito_ma, more="?o={n}"),
    Site("tayara", "Tayara", "TN", "TND", "https://www.tayara.tn/ads/k/{q}/", tayara, more="?page={n}"),
    Site("haraj", "Haraj", "SA", "SAR", "https://haraj.com.sa/search/{q}", schema),
    Site("mymarket", "MyMarket", "GE", "GEL", "https://www.mymarket.ge/ka/search?Keyword={q}", mymarket, city=False, more="&Page={n}"),
    Site("chotot", "Chợ Tốt", "VN", "VND",
         "https://gateway.chotot.com/v1/public/ad-listing?q={q}&limit=50&st=s,k", chotot, more="&o={skip}", step=50),
    Site("mudah", "Mudah", "MY", "MYR", "https://www.mudah.my/malaysia/all?q={q}", schema, city=False, more="&o={n}"),
    Site("yahoo_fleamarket", "Yahoo! フリマ", "JP", "JPY", "https://paypayfleamarket.yahoo.co.jp/search/{q}",
         yahoo_fleamarket, city=False, more="?page={n}"),
    Site("jmty", "ジモティー", "JP", "JPY", "https://jmty.jp/all/sale?keyword={q}", jmty, more="&page={n}"),
)}


def _pictures(value: Any, base: str) -> list[str]:
    """Ссылки на фото в одном виде: площадки отдают строку, список строк или список словарей."""
    if isinstance(value, (str, dict)):
        value = [value]
    out = []
    for item in value if isinstance(value, list) else []:
        if isinstance(item, dict):  # {"url": …}, {"src": …} или размеры: берём первую похожую на ссылку
            item = next((v for k in ("url", "contentUrl", "src", "large", "big", "original", "default")
                         if isinstance(v := item.get(k), str) and v), None) \
                or next((v for v in item.values() if isinstance(v, str) and "/" in v), None)
        if isinstance(item, str) and item.strip():
            link = urljoin(base, item.strip())
            if link.startswith(("http://", "https://")):
                out.append(link)
    return list(dict.fromkeys(out))[:5]


def parse(text: str, site: Site) -> list[Listing]:
    out: dict[str, Listing] = {}
    for row in site.rows(text):
        title, url = str(row.get("title") or "").strip(), str(row.get("url") or "")
        if not title or not url:
            continue
        url = urljoin(site.url, url)
        ext_id = str(row.get("id") or "") or urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
        price = row.get("price")
        if isinstance(price, str):
            price = price_text(price, site.currency)[0]
        out[ext_id] = Listing(
            source=site.key, ext_id=ext_id, title=title, url=url, price=float(price) if price else None,
            currency=str(row.get("currency") or site.currency), city=str(row.get("city") or "").strip(), region=site.region,
            condition=str(row.get("condition") or ""), seller=str(row.get("seller") or ""),
            is_business=bool(row.get("business")), description=str(row.get("description") or "")[:2000],
            images=_pictures(row.get("images"), url),
            published_at=str(row.get("published") or ""), raw={})
    return list(out.values())


def fetch(fetcher: Fetcher, search: Search, site: Site) -> Iterator[Listing]:
    words = " ".join(search.query.split())
    limits = search.sources.get(site.key)
    low, high = (limits.price_min, limits.price_max) if limits else (None, None)

    def page(n: int) -> list[Listing]:
        more = site.more.format(n=n, skip=(n - 1) * site.step) if n > 1 else ""
        url = site.url.format(q=quote(words, safe=""), path=quote(words.replace(" ", "-"), safe="-"),
                              under=quote(words.replace(" ", "_"), safe="_"), more=more)
        if search.city and site.city_url:
            url += site.city_url.format(city=quote(search.city.title()))
        if search.cars and "cat=sss" in url:
            url = url.replace("cat=sss", "cat=cta")  # Craigslist: ищут машину, а не бампер к ней
        if "{more}" not in site.url:
            url += more
        # прямой запрос, а если площадка закрыта программам — сразу читалка (sources/access.py)
        return parse(access.ask(fetcher, url, HTML_HEADERS, first="reader" if site.reader else "direct")[0], site)

    yield from leaf(page, search, last=0 if site.more else 1,
                    keep=lambda x: (not low or (x.price or 0) >= low) and (not high or (x.price or high + 1) <= high))
