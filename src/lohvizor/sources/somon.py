"""Somon.tj (Таджикистан): HTML-выдача с микроразметкой schema.org."""
from __future__ import annotations

import re
from collections.abc import Iterator

from bs4 import BeautifulSoup

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from .common import HTML_HEADERS, leaf, price_text

SOURCE = "somon"
CURRENCY = "TJS"
SITE = "https://somon.tj"


def parse(html: str) -> list[Listing]:
    out: dict[str, Listing] = {}
    for card in BeautifulSoup(html, "lxml").select('a[data-marker^="listing-advert_card"]'):
        def prop(name: str, card=card) -> str:
            node = card.select_one(f'meta[itemprop="{name}"]')
            return str(node.get("content") or "") if node else ""
        title = prop("name")
        ext_id = str(card["data-marker"]).rsplit(":", 1)[-1]
        if not title or not ext_id.isdigit():
            continue
        price, _ = price_text(prop("price"), CURRENCY)
        texts = list(card.parent.stripped_strings) if card.parent else []
        img = card.select_one("img[alt]")
        city = str(img["alt"]).rsplit(", ", 1)[-1] if img and ", " in str(img["alt"]) else ""
        state = "used" if "Б/у" in texts else "new" if any(re.match(r"Нов(ый|ое|ая)$", t) for t in texts) else ""
        out[ext_id] = Listing(
            source=SOURCE, ext_id=ext_id, title=title, url=SITE + str(card.get("href") or ""),
            price=price, currency=prop("priceCurrency") or CURRENCY,
            city="" if city in title else city, condition=state,
            images=[prop("image")] if prop("image") else [], raw={})
    return list(out.values())


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    def page(n: int) -> list[Listing]:
        params = {"q": search.query, **({"page": str(n)} if n > 1 else {})}
        return parse(fetcher.get(f"{SITE}/search/", params=params, headers=HTML_HEADERS).text)

    yield from leaf(page, search)
