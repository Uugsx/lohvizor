from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing

MAX_ITEMS = 400  # 10 страниц UI по 40
HEADERS = {"Accept": "application/json", "Referer": "https://www.olx.uz/"}




@dataclass(frozen=True)
class Site:
    key: str
    domain: str
    title: str
    country: str
    currency: str

    @property
    def api(self) -> str:
        return f"https://www.olx.{self.domain}/api/v1/offers/"

    @property
    def headers(self) -> dict[str, str]:
        return {"Accept": "application/json", "Referer": f"https://www.olx.{self.domain}/"}


# у всех стран OLX одинаковый API
SITES = {s.key: s for s in (
    Site("olx", "uz", "OLX.uz", "UZ", "UZS"), Site("olx_kz", "kz", "OLX.kz", "KZ", "KZT"),
    Site("olx_ua", "ua", "OLX.ua", "UA", "UAH"), Site("olx_pl", "pl", "OLX.pl", "PL", "PLN"),
    Site("olx_ro", "ro", "OLX.ro", "RO", "RON"), Site("olx_bg", "bg", "OLX.bg", "BG", "EUR"),
    Site("olx_pt", "pt", "OLX.pt", "PT", "EUR"))}

# раздел легковых машин. По «camry 70» во всех разделах сразу одни фары да бамперы: самих машин в выдаче не остаётся
CARS = {"olx": 108, "olx_kz": 108, "olx_ua": 108, "olx_pl": 84, "olx_ro": 84, "olx_pt": 378, "olx_bg": 360}

# id проверены по ответам API
CITIES = {"ташкент": 4, "андижан": 94, "бухара": 104, "джизак": 114, "нукус": 121, "карши": 132,
          "навои": 147, "наманган": 153, "самарканд": 161, "термез": 172, "гулистан": 182,
          "фергана": 187, "коканд": 189, "ургенч": 195}


def _param(offer: dict, key: str) -> dict | None:
    rows = offer.get("params")
    for p in rows if isinstance(rows, list) else []:
        if isinstance(p, dict) and p.get("key") == key:
            return p
    return None


def price_of(offer: dict) -> tuple[float | None, str]:
    p = _param(offer, "price")
    if not p:
        return None, ""
    val = p["value"] if isinstance(p.get("value"), dict) else {}
    cur = str(val.get("currency") or "").upper()
    raw = val.get("value")
    conv = val.get("converted_value")
    # цена уже в сумах — берём как есть
    if cur == "UZS" and isinstance(raw, (int, float)) and raw:
        return float(raw), "UZS"
    # иначе площадка отдаёт пересчёт в UZS
    if isinstance(conv, (int, float)) and conv:
        return float(conv), str(val.get("converted_currency") or "UZS").upper()
    # UYE — условная единица, привязана к USD (1:1)
    if cur == "UYE" and isinstance(raw, (int, float)) and raw:
        return float(raw), "UYE"
    if cur and isinstance(raw, (int, float)) and raw:  # другие страны: цена в местной валюте
        return float(raw), cur
    return None, ""


def condition_of(offer: dict) -> str:
    return str(_dict((_param(offer, "state") or {}).get("value")).get("key") or "")


def _dict(value: Any) -> dict[str, Any]:
    """Битое поле одного объявления не должно ронять всю страницу выдачи."""
    return value if isinstance(value, dict) else {}


def year_of(offer: dict) -> str:
    """Год выпуска машины: у OLX он отдельным полем, в названии его часто нет."""
    rows = offer.get("params")
    for p in rows if isinstance(rows, list) else []:
        if isinstance(p, dict) and "year" in str(p.get("key") or ""):
            found = re.search(r"(?<!\d)(?:19[5-9]\d|20[0-4]\d)(?!\d)", str(_dict(p.get("value")).get("key") or _dict(p.get("value")).get("label") or ""))
            if found:
                return found[0]
    return ""


def photo_url(photo: Any) -> str:
    """API отдаёт `link` с шаблоном размера `{width}x{height}`."""
    link = str(_dict(photo).get("link") or _dict(photo).get("url") or "")
    return link.replace("{width}", "800").replace("{height}", "800")


def swap_only(offer: dict) -> bool:
    """Вместо цены продавец выбрал «Обмен»."""
    return _dict((_param(offer, "price") or {}).get("value")).get("type") == "exchange"


def parse_offer(offer: dict[str, Any], source: str = "olx", swap: bool = False) -> Listing | None:
    """swap: ищут обмен, тогда объявление без цены тоже нужно."""
    if not isinstance(offer, dict) or not offer.get("id"):
        return None
    oid, url, title = str(offer["id"]), str(offer.get("url") or ""), str(offer.get("title") or "").strip()
    price, cur = price_of(offer)
    if not title or not url or (price is None and not (swap and swap_only(offer))):  # без цены арбитраж не считается
        return None
    loc, cat, user = (_dict(offer.get(k)) for k in ("location", "category", "user"))
    photos = offer.get("photos")
    return Listing(
        source=source,
        ext_id=oid,
        title=title,
        url=url,
        price=price,
        currency=cur,
        city=str(_dict(loc.get("city")).get("name") or ""),
        region=str(_dict(loc.get("region")).get("name") or ""),
        category=str(cat.get("id") or ""),
        condition=condition_of(offer),
        seller=str(user.get("name") or user.get("id") or ""),
        is_business=bool(offer.get("business")),
        description=str(offer.get("description") or "")[:2000],
        images=[u for u in map(photo_url, photos if isinstance(photos, list) else []) if u][:5],
        published_at=str(offer.get("created_time") or ""),
        raw={"user_id": user.get("id"), "params": offer.get("params"), "promotion": offer.get("promotion"), **({"swap": True} if swap_only(offer) else {}), **({"year": year} if (year := year_of(offer)) else {})},
    )


def alive(fetcher: Fetcher, ext_id: str, site: Site = SITES["olx"]) -> bool | None:
    """На месте ли объявление. None: площадка не ответила или ответила непонятно."""
    try:
        r = fetcher.get(f"{site.api}{ext_id}/", headers=site.headers, ok=(200, 404, 410))
        if r.status_code != 200:
            return False
        status = (r.json().get("data") or {}).get("status")
    except Exception:
        return None
    return status == "active" if status else None


def is_gone(fetcher: Fetcher, ext_id: str, site: Site = SITES["olx"]) -> bool:
    """Снято ли объявление. Сбой сети не считается снятием."""
    return alive(fetcher, ext_id, site) is False


def fetch(fetcher: Fetcher, search: Search, site: Site = SITES["olx"]) -> Iterator[Listing]:
    limit = max(1, min(search.limit, MAX_ITEMS))
    page_size = 50
    # среди новых по «ssd 1tb» почти одни ноутбуки: на страницу новых берём две самых подходящих
    orders = ["created_at:desc", "relevance:desc"] if search.best else ["created_at:desc"]
    offsets = dict.fromkeys(orders, 0)
    seen: set[str] = set()
    got = 0
    streak = 0
    cars = CARS.get(site.key) if search.cars else None
    while got < limit and orders:
        order = min(orders, key=lambda o: offsets[o] * (2 if o.startswith("created") else 1))
        offset = offsets[order]
        params: dict[str, Any] = {
            "offset": offset,
            "limit": min(page_size, limit - got),
            "query": search.query,
            "sort_by": order,
        }
        sq = search.source_query(site.key).as_params()
        # площадка понимает только filter_float_price:from/to, price_min/max игнорирует
        lo, hi = sq.pop("price_min", None), sq.pop("price_max", None)
        if lo:
            params["filter_float_price:from"] = int(lo)
        if hi:
            params["filter_float_price:to"] = int(hi)
        params.update(sq)
        if cars and "category_id" not in sq:
            params["category_id"] = cars
        data = fetcher.get_json(site.api, params=params, headers=site.headers)
        offers = data.get("data") or []
        if not offers and cars and not got:
            cars = None  # в разделе машин пусто: ищем везде, как раньше
            continue
        if not offers:
            orders.remove(order)
            continue
        for offer in offers:
            item = parse_offer(offer, site.key, True) if search.swap else parse_offer(offer, site.key)
            if item and not (search.best and item.ext_id in seen):
                seen.add(item.ext_id)
                got += 1
                yield item
                if search.known:
                    streak = streak + 1 if search.known(item) else 0
        # выдача идёт от новых: серия знакомых в конце страницы значит, что дальше только известное.
        # Саму страницу смотрим целиком: ниже знакомых бывают снижения цен
        if search.stop_after and streak >= search.stop_after:
            return
        offset += len(offers)
        offsets[order] = offset
        if offset >= int((data.get("metadata") or {}).get("total_elements") or 0) and len(offers) < page_size:
            orders.remove(order)
