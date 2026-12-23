"""Wildberries: поиск через тот же JSON, что берёт приложение.

Прямой `search.wb.ru` отдаёт 403 без следа отпечатка, а через хост перевода
приходит нормальный ответ — иногда завёрнутый в HTML-обёртку, поэтому
`bypass.unwrap` его и распаковывает. Цены в копейках, делим на 100.
"""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from urllib.parse import quote

from ..config import Search, SourceQuery
from ..http_client import Fetcher
from ..models import Listing
from .avail import mark
from .bypass import get_json

SOURCE = "wildberries"
CURRENCY = "RUB"
SITE = "https://www.wildberries.ru"
SEARCH = "https://search.wb.ru/exactmatch/ru/common/v9/search"
DEST = "-1257786"  # Москва: цены и наличие считаются по складу доставки
PER_PAGE = 30
# диапазоны хостов картинок: номер корзины зависит от объёма vol
_BUCKETS = ((143, 1), (287, 2), (431, 3), (719, 4), (1007, 5), (1061, 6), (1115, 7),
            (1169, 8), (1223, 9), (1277, 10), (1323, 11), (1381, 12), (1435, 13),
            (1489, 14), (1543, 15), (1597, 16), (1651, 17), (1705, 18), (1759, 19),
            (1803, 20), (1851, 21), (1919, 22), (2043, 23), (2189, 24), (2405, 25))


def _kopeck(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number / 100, 2) or None


def photo(item: dict[str, Any]) -> str:
    """Ссылка на первое фото по id: корзина считается от объёма."""
    try:
        ident = int(item.get("id") or 0)
    except (TypeError, ValueError):
        return ""
    if not ident:
        return ""
    vol, part = ident // 100000, ident // 1000
    bucket = next((n for edge, n in _BUCKETS if vol <= edge), 25)
    return f"https://basket-{bucket:02d}.wbbasket.ru/vol{vol}/part{part}/{ident}/images/big/1.webp"


def parse(data: dict[str, Any]) -> list[Listing]:
    out = []
    for item in data.get("products") or []:
        ident = str(item.get("id") or "")
        name = str(item.get("name") or "").strip()
        if not ident or not name:
            continue
        left = item.get("totalQuantity")
        if left == 0:
            continue  # распродан: страница есть, купить нельзя
        brand = str(item.get("brand") or "").strip()
        sizes = item.get("sizes") or [{}]
        price = None
        for price_node in ((sizes[0].get("price") or {}),):
            price = _kopeck(price_node.get("product")) or _kopeck(price_node.get("basic"))
        price = price or _kopeck(item.get("salePriceU")) or _kopeck(item.get("priceU"))
        listing = Listing(
            source=SOURCE, ext_id=ident, title=f"{brand} {name}".strip(),
            url=f"{SITE}/catalog/{ident}/detail.aspx", price=price, currency=CURRENCY,
            seller=brand, description=str(item.get("entity") or ""), raw={"id": ident, "mark": mark(bool(left))})
        link = photo(item)
        listing.images = [link] if link else []
        out.append(listing)
    return out


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    want = max(1, search.limit)
    # свой склад доставки приходит в extra; без него в адрес попало бы «None» и площадка ответила бы пусто
    extra = (search.sources.get(SOURCE) or SourceQuery()).extra or {}
    dest = str(extra.get("dest") or "") or DEST
    seen = 0
    for page in range(1, want // PER_PAGE + 2):
        url = (f"{SEARCH}?appType=1&curr=rub&dest={dest}&query={quote(search.query)}"
               f"&resultset=catalog&sort=popular&spp=30&page={page}")
        items = parse(get_json(fetcher, url))
        if not items:
            return
        for item in items:
            yield item
            seen += 1
            if seen >= want:
                return
