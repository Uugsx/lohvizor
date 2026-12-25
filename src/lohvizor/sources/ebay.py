"""eBay: официальный Browse API, а без ключа — открытая выдача поиска.

Ключ (`EBAY_OAUTH_TOKEN`) не обязателен: с ним берём API, без него — обычную
страницу поиска через переводчик (сайт режет адреса вне США, а гугловый
краулер забирает её со своего). Marketplace — в `EBAY_MARKETPLACE_ID`.
"""
from __future__ import annotations

import os
import re
from collections.abc import Iterator
from typing import Any
from urllib.parse import quote

from bs4 import BeautifulSoup

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from .bypass import get_text
from .common import leaf

SOURCE = "ebay"
CURRENCY = "USD"
SITE = "https://www.ebay.com"
API = "https://api.ebay.com/buy/browse/v1/item_summary/search"
TOKEN_ENV = "EBAY_OAUTH_TOKEN"
MARKET_ENV = "EBAY_MARKETPLACE_ID"
PER_PAGE = 50
MAX_PAGES = 4


def token() -> str:
    return os.environ.get(TOKEN_ENV, "").strip()


def available() -> bool:
    return True  # без ключа работает открытая выдача


def _num(node: Any) -> float | None:
    if isinstance(node, dict):
        try:
            return round(float(node.get("value") or 0), 2) or None
        except (TypeError, ValueError):
            return None
    return None


def _text(node: Any, *keys: str) -> str:
    """Строка из вложенного узла: API иногда кладёт вместо словаря строку или None."""
    for key in keys:
        node = node.get(key) if isinstance(node, dict) else None
    return str(node).strip() if isinstance(node, (str, int, float)) else ""


def parse(data: dict[str, Any]) -> list[Listing]:
    out = []
    for item in data.get("itemSummaries") or []:
        if not isinstance(item, dict):
            continue
        url = str(item.get("itemWebUrl") or "")
        if not url:
            continue
        price = item.get("price") or {}
        images = [str(i.get("imageUrl") or "") for i in [item.get("image"), *(item.get("additionalImages") or [])] if isinstance(i, dict)]
        listing = Listing(
            source=SOURCE, ext_id=str(item.get("itemId") or url.rsplit("/", 1)[-1]),
            title=str(item.get("title") or "").strip(), url=url, price=_num(price),
            currency=(_text(price, "currency") or CURRENCY).upper(),
            city=_text(item.get("itemLocation"), "city"),
            region=_text(item.get("itemLocation"), "country"),
            condition=_text(item, "condition"),  # в API это строка: «Used»
            seller=_text(item.get("seller"), "username"),
            is_business=_text(item.get("seller"), "sellerAccountType") == "BUSINESS",
            images=[i for i in images if i], raw={"id": item.get("itemId")})
        out.append(listing)
    return out


SEARCH = "https://www.ebay.com/sch/i.html?_nkw={q}&_sacat=0&_sop={sort}"
NEWEST, BEST = 10, 12  # порядок выдачи: новые и самые подходящие
_SHOP = "Shop on eBay"  # заглушка вместо товара в рекламных карточках
_ID = re.compile(r"/itm/(\d{6,})")
_MONEY = re.compile(r"\d[\d\s.,]*")


def parse_html(html: str) -> list[Listing]:
    """Открытая выдача: карточка, цена, ссылка. Рекламные заглушки пропускаем."""
    out: list[Listing] = []
    for card in BeautifulSoup(html, "lxml").select("li.s-card"):
        title = card.select_one(".s-card__title")
        price = card.select_one(".s-card__price")
        link = card.select_one("a[href*='/itm/']")
        if not title or not price or not link:
            continue
        name = re.sub(r"\s*Opens in a new window.*$", "", title.get_text(" ", strip=True)).strip()
        if not name or name == _SHOP:
            continue
        found = _ID.search(str(link.get("href") or ""))
        if not found:
            continue
        rows = [x.get_text(" ", strip=True) for x in card.select(".s-card__attribute-row")]
        money = _MONEY.search(price.get_text(" ", strip=True).replace(",", ""))
        image = card.select_one("img[src]") or card.select_one("img[data-defer-load]")
        out.append(Listing(
            source=SOURCE, ext_id=found[1], title=name,
            url=f"{SITE}/itm/{found[1]}", price=float(money.group(0).replace(" ", "")) if money else None,
            currency=CURRENCY, condition=next((r for r in rows if "condition" in r.lower()), ""),
            description=" · ".join(r for r in rows if r and not _MONEY.fullmatch(r))[:300],
            images=[str(image.get("src") or image.get("data-defer-load") or "")] if image else [],
            raw={"id": found[1]}))
    return out


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    key = token()
    if not key:
        yield from fetch_html(fetcher, search)
        return
    headers = {"Authorization": f"Bearer {key}",
               "X-EBAY-C-MARKETPLACE-ID": os.environ.get(MARKET_ENV, "EBAY_US").strip() or "EBAY_US"}
    want = max(1, search.limit)
    seen, offset = 0, 0
    streak = 0
    fixed = quote("buyingOptions:{FIXED_PRICE}", safe="")
    for _ in range(MAX_PAGES):
        size = min(PER_PAGE, want - seen)
        url = (f"{API}?q={quote(search.query)}&limit={size}&offset={offset}"
               f"&sort=newlyListed&filter={fixed}")
        data = fetcher.get_json(url, headers=headers)
        items = parse(data)
        if not items:
            return
        for item in items:
            yield item
            seen += 1
            if seen >= want:
                return
            if search.known:
                streak = streak + 1 if search.known(item) else 0
        if search.stop_after and streak >= search.stop_after:  # страницу смотрим целиком, не берём только следующую
            return
        offset += len(items)
        if len(items) < size:
            return


def fetch_html(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    """Без ключа: открытая выдача через переводчик, страница новых. Среди них много чехлов и чужих
    моделей, поэтому, когда просят больше (search.pages), добавляем страницу самых подходящих."""
    yield from leaf(lambda n: parse_html(get_text(fetcher, SEARCH.format(q=quote(search.query), sort=NEWEST if n == 1 else BEST))),
                    search, last=2)
