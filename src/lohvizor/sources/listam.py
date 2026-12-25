"""List.am (Армения): HTML-выдача на русском."""
from __future__ import annotations

from collections.abc import Iterator

from bs4 import BeautifulSoup

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from .common import HTML_HEADERS, day_time, leaf, price_text

SOURCE = "listam"
CURRENCY = "AMD"
SITE = "https://www.list.am"


def parse(html: str) -> list[Listing]:
    out = []
    for card in BeautifulSoup(html, "lxml").select('a[data-testid^="favorite-ad-card-"]'):
        def text(css: str, card=card) -> str:
            node = card.select_one(css)
            return node.get_text(" ", strip=True) if node else ""
        title = text(".pt")
        if not title:
            continue
        price, cur = price_text(text(".p"), CURRENCY)
        img = card.select_one("img[src]")
        src = str(img["src"]) if img else ""
        out.append(Listing(
            source=SOURCE, ext_id=str(card["data-testid"]).rsplit("-", 1)[-1], title=title,
            url=SITE + str(card.get("href") or "").split("?")[0], price=price, currency=cur,
            city=text(".l"), is_business=bool(text(".po111")),
            images=["https:" + src if src.startswith("//") else src] if src else [],
            published_at=day_time(text(".d"), "Сегодня", "Вчера", 4), raw={}))
    return out


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    def page(n: int) -> list[Listing]:
        params = {"q": search.query, **({"pg": str(n)} if n > 1 else {})}
        return parse(fetcher.get(f"{SITE}/ru/category", params=params, headers=HTML_HEADERS).text)

    yield from leaf(page, search)
