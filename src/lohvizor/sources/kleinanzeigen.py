"""Kleinanzeigen.de: HTML-выдача, данные берём из data-атрибутов и JSON-LD."""
from __future__ import annotations

import json
import re
from collections.abc import Iterator
from urllib.parse import quote

from bs4 import BeautifulSoup

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from .common import HTML_HEADERS, central_europe, day_time, leaf, price_text

SOURCE = "kleinanzeigen"
CURRENCY = "EUR"
SITE = "https://www.kleinanzeigen.de"
_PRICE = re.compile(r"^[\d.]+\s*€(\s*VB)?$")
_PLACE = re.compile(r"^\d{5}\s+\S")


def parse(html: str) -> list[Listing]:
    out = []
    for card in BeautifulSoup(html, "lxml").select("article[data-adid]"):
        meta: dict = {}
        script = card.select_one('script[type="application/ld+json"]')
        if script:
            try:
                meta = json.loads(script.string or "{}")
            except ValueError:
                meta = {}
        if not isinstance(meta, dict):  # JSON-LD бывает списком: такую карточку разбираем по разметке
            meta = {}
        heading = card.select_one("h2, h3")
        title = heading.get_text(" ", strip=True) if heading else str(meta.get("title") or "")
        if not title:
            continue
        texts = [t.get_text(" ", strip=True) for t in card.find_all(["p", "span"])]
        price, cur = price_text(next((t for t in texts if _PRICE.match(t)), ""), CURRENCY)
        when = next((t for t in texts if re.match(r"(Heute|Gestern),|\d{2}\.\d{2}\.\d{4}$", t)), "")
        out.append(Listing(
            source=SOURCE, ext_id=str(card["data-adid"]), title=title,
            url=SITE + str(card.get("data-href") or ""), price=price, currency=cur,
            city=next((t for t in texts if _PLACE.match(t)), ""),
            description=str(meta.get("description") or "")[:2000],
            images=[meta["contentUrl"]] if meta.get("contentUrl") else [],
            published_at=day_time(when, "Heute", "Gestern", central_europe()), raw={}))
    return out


def url_for(search: Search) -> str:
    sq = search.source_query(SOURCE)
    slug = quote("-".join(search.query.lower().split()), safe="-")
    price = ""
    if sq.price_min or sq.price_max:
        price = f"preis:{int(sq.price_min or 0) or ''}:{int(sq.price_max or 0) or ''}/"
    if search.cars and not search.city:
        return f"{SITE}/s-autos/sortierung:neueste/{price}{slug}/k0c216"  # только раздел машин, без запчастей
    return f"{SITE}/s-sortierung:neueste/{price}{slug}/k0"


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    if search.city:  # форма поиска сама узнаёт город и переводит на адрес с его номером: k0l3331
        words = {"keywords": search.query, "locationStr": search.city.title(), "sortingField": "SORTING_DATE"}
        page = fetcher.get(f"{SITE}/s-suchanfrage.html", params=words, headers=HTML_HEADERS)
        if re.search(r"/k0l\d+", str(page.url)):
            for item in parse(page.text)[:search.limit]:
                item.region = search.city  # в карточке только район: «13585 Spandau»
                yield item
            return
    first = url_for(search)

    def sheet(n: int) -> list[Listing]:
        url = first if n == 1 else first.replace("/s-", f"/s-seite:{n}/", 1)
        return parse(fetcher.get(url, headers=HTML_HEADERS).text)

    yield from leaf(sheet, search)
