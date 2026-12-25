from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from typing import Any

from bs4 import BeautifulSoup

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from ..relay import Relay, RelayError
from .avito_places import PLACES

# Публичный ключ мобильного клиента Avito. Меняется с версиями app —
# если API отвечает {"status":"badRequest"}, обнови ключ из свежего APK.
APP_KEY = "af0deccbgcgidddjgnvljitntccdduijhdinfgjgfjir"
MOBILE_API = "https://m.avito.ru/api/10/items"
WEB_JSON = "https://www.avito.ru/web/1/main/items"
WEB_SEARCH = "https://www.avito.ru/{slug}"
RUSSIA_ID = 621540
SORT_DATE = 104  # параметр `s`: сначала свежие
CITIES = {name.lower().replace("ё", "е"): num for name, num in PLACES.items()}  # все города и области Avito
# одно название в разных областях: без уточнения имеют в виду большой город. Остальные («Октябрьский») выбирают с областью
_MAIN = {"киров": "кировская", "сургут": "ханты-мансийский", "благовещенск": "амурская", "волжский": "волгоградская", "железногорск": "красноярский",
         "междуреченск": "кемеровская", "михайловск": "ставропольский", "озерск": "челябинская", "березовский": "свердловская",
         "красногорск": "московская", "железнодорожный": "московская", "дубна": "московская", "ивантеевка": "московская", "чехов": "московская",
         "троицк": "московская", "краснознаменск": "московская", "кизляр": "дагестан", "ревда": "свердловская", "заречный": "пензенская"}
CITIES |= {short: num for name, num in CITIES.items() for short, _, area in (name.partition(" ("),) if area and area.startswith(_MAIN.get(short, "-"))}
HEADERS = {
    "Accept": "application/json, text/html;q=0.9",
    "User-Agent": ("Avito/128.0 (iPhone; iOS 17.0) Safari/605.1.15"),
}
PRICE_RE = re.compile(r"([\d\s\u00a0]+)")


def _num(v: Any) -> float | None:
    if isinstance(v, (int, float)):
        return float(v) or None
    if isinstance(v, str):
        m = PRICE_RE.search(v.replace("\u00a0", " "))
        if m:
            n = float(re.sub(r"\s", "", m.group(1)))
            return n or None
    return None


def _stable_id(href: str) -> str:
    """ID по ссылке: встроенный hash() меняется между запусками и плодит дубли."""
    return str(int(hashlib.sha256(href.encode()).hexdigest()[:12], 16) % 10**12)


def _biggest(img: dict[str, Any]) -> str:
    """Самый крупный размер фото: Avito кладёт размеры от мелкого («208x156») к крупному."""
    def area(key: str) -> int:
        m = re.fullmatch(r"(\d+)x(\d+)", str(key))
        return int(m[1]) * int(m[2]) if m else 0
    sized = [(area(k), v) for k, v in img.items() if isinstance(v, str) and v]
    return max(sized, key=lambda kv: kv[0])[1] if sized else ""


PRICE_MARKS = {"Цена ниже рыночной", "Отличная цена", "Хорошая цена", "Рыночная цена"}


def _digits(v: Any) -> float | None:
    """«−20%», «20» -> 20."""
    m = re.search(r"\d+(?:[.,]\d+)?", str(v)) if v is not None and not isinstance(v, bool) else None
    return float(m[0].replace(",", ".")) if m else None


def _pick(data: Any, keys: tuple[str, ...]) -> list[Any]:
    """Значения по именам полей на любой глубине: вложенность у Avito меняется чаще, чем названия."""
    if isinstance(data, list):
        return [x for part in data for x in _pick(part, keys)]
    if not isinstance(data, dict):
        return []
    return [v for k, v in data.items() if k in keys and isinstance(v, (int, float, str))] + \
        [x for v in data.values() if isinstance(v, (dict, list)) for x in _pick(v, keys)]


OLD_KEYS = ("old_string", "oldString", "oldPrice", "old_price", "stringWithoutDiscount", "priceWithoutDiscount")
PERCENT_KEYS = ("percent", "discountPercent")
NEW_KEYS = ("value", "price", "string", "fullString")


def _sale(value: dict[str, Any], full: float | None) -> float | None:
    """Цена со скидкой. На распродаже priceDetailed.value это цена ДО скидки, а сколько платить, написано рядом.

    Верим только числам, которые сходятся между собой: иначе остаётся полная цена.
    """
    if not full:
        return full
    steps = (value.get("iva") or {}).get("PriceStep") if isinstance(value.get("iva"), dict) else None
    detailed = value.get("priceDetailed") if isinstance(value.get("priceDetailed"), dict) else {}
    flat = {k: value.get(k) for k in (*OLD_KEYS, *PERCENT_KEYS)}
    places = [steps, detailed, flat]
    olds = [n for v in _pick(places, OLD_KEYS) if (n := _num(v))]
    percent = next((n for v in _pick(places, PERCENT_KEYS) if (n := _digits(v)) and 0 < n < 100), None)
    if olds and not any(abs(old - full) <= 1 for old in olds):
        return full  # зачёркнута другая цена: значит, full уже со скидкой
    if not olds and not percent:
        return full
    lower = [n for v in _pick([steps, detailed], NEW_KEYS) if (n := _num(v)) and full * 0.05 <= n < full]
    if percent:
        wanted = full * (1 - percent / 100)
        near = [n for n in lower if abs(n - wanted) <= max(1.0, full * 0.015)]
        return min(near, key=lambda n: abs(n - wanted)) if near else float(round(wanted))
    return min(lower) if len(set(lower)) == 1 else full


def _unread(value: dict[str, Any]) -> dict[str, str]:
    """Скидка в ответе есть, а цену не поняли: оставляем кусок в базе, чтобы было что разбирать."""
    steps = (value.get("iva") or {}).get("PriceStep") if isinstance(value.get("iva"), dict) else None
    text = json.dumps(steps, ensure_ascii=False) if steps else ""
    return {"price_step": text[:1500]} if "discount" in text.lower() else {}


def _mark(value: dict[str, Any]) -> str:
    """Плашка Avito о цене. Бывает у телефонов, приставок и машин, у мелочи её нет."""
    for step in (value.get("iva") or {}).get("BadgeBarStep") or []:
        payload = step.get("payload") if isinstance(step, dict) else None
        for badge in (payload.get("badges") or []) if isinstance(payload, dict) else []:
            if isinstance(badge, dict) and badge.get("title") in PRICE_MARKS:
                return str(badge["title"])
    return ""


def _seller(value: dict[str, Any]) -> tuple[str, str]:
    """(номер профиля, имя). Avito называет продавца примерно у половины объявлений."""
    for step in (value.get("iva") or {}).get("UserInfoStep") or []:
        profile = (step.get("payload") or {}).get("profile") if isinstance(step, dict) and isinstance(step.get("payload"), dict) else None
        if isinstance(profile, dict):
            m = re.match(r"(?:https://www\.avito\.ru)?/(?:brands|user)/([\w-]+)", str(profile.get("link") or ""))
            if m:
                return m[1], str(profile.get("title") or "")
    # профиль Avito присылает не всегда, а `sellerId`/`shopId` есть и в обычном ответе:
    # по ним скрытие продавца работает, когда имени в объявлении нет вовсе
    for key in ("sellerId", "shopId"):
        value_id = value.get(key)
        if isinstance(value_id, bool):
            continue
        if isinstance(value_id, (int, str)) and str(value_id).strip():
            return str(value_id).strip(), ""
    return "", ""


def _item_from_api(value: dict[str, Any]) -> Listing | None:
    title = (value.get("title") or "").strip()
    url = value.get("url") or value.get("urlPath") or ""
    if not title:
        return None
    if url.startswith("/"):
        url = "https://www.avito.ru" + url
    iid = value.get("id")
    if iid in (None, ""):  # без id все такие объявления склеились бы в одно «avito:None»
        m = re.search(r"_(\d+)(?:\?|$)", url)
        if not m and not url:
            return None
        iid = m.group(1) if m else _stable_id(url)
    loc = value.get("location") or {}
    city = loc.get("name") if isinstance(loc, dict) else str(loc or "")
    price_obj = value.get("priceDetailed") or {}
    price = _num(price_obj.get("value") if isinstance(price_obj, dict) else None) or _num(value.get("price"))
    full, price = price, _sale(value, price)
    images = []
    for img in value.get("images") or []:
        if isinstance(img, dict):
            images.append(_biggest(img))
        elif isinstance(img, str):
            images.append(img)
    seller_id, name = _seller(value)
    return Listing(
        source="avito", ext_id=str(iid), title=title, url=url, price=price, currency="RUB",
        city=str(city or ""), region="", category=str(value.get("categoryId") or ""),
        condition=(value.get("condition") or "") if isinstance(value.get("condition"), str) else "",
        seller=str((value.get("seller") or {}).get("name") or "") if isinstance(value.get("seller"), dict) else name,
        is_business=bool(value.get("isBusiness") or value.get("shopId")),
        description=(value.get("description") or "")[:2000],
        images=[i for i in images if i][:5],
        published_at=str(value.get("time") or value.get("sortTimeStamp") or ""),
        raw={"sortTimeStamp": value.get("sortTimeStamp"),
             "reserved": bool(value.get("isReserved")), "user_id": seller_id, "mark": _mark(value),
             **({"full_price": full} if full != price else _unread(value))},
    )


def parse_api(payload: dict[str, Any]) -> list[Listing]:
    res = payload.get("result") if isinstance(payload, dict) else None
    items = (res or {}).get("items") if isinstance(res, dict) else payload.get("items")
    if not items and isinstance(payload, dict):
        items = (payload.get("catalog") or {}).get("items")
    out: list[Listing] = []
    for it in items or []:
        value = it.get("value") if isinstance(it, dict) and "value" in it else it
        if not isinstance(value, dict):
            continue
        try:
            lst = _item_from_api(value)
        except (AttributeError, TypeError, ValueError, KeyError):  # одно битое объявление не роняет всю страницу
            continue
        if lst:
            out.append(lst)
    return out


def parse_html(html: str) -> list[Listing]:
    soup = BeautifulSoup(html, "lxml")
    out: list[Listing] = []
    for card in soup.select('div[data-marker="item"]'):
        a = card.select_one('a[data-marker="item-title"], a[itemprop="url"]')
        title = (a.get("title") or a.get_text(" ", strip=True)) if a else ""
        href = a.get("href") if a else ""
        if not title or not href:
            continue
        if href.startswith("/"):
            href = "https://www.avito.ru" + href
        m = re.search(r"_(\d+)(?:\?|$)", href)
        ext_id = card.get("data-item-id") or (m.group(1) if m else _stable_id(href))
        price_el = card.select_one('[data-marker="item-price"], meta[itemprop="price"]')
        price = None
        if price_el is not None:
            price = _num(price_el.get("content") or price_el.get("data-value") or price_el.get_text(" ", strip=True))
        geo = card.select_one('[data-marker="item-address"]')
        date_el = card.select_one('[data-marker="item-date"]')
        img = card.select_one('img[itemprop="image"], img[data-marker="item-photo"]')
        out.append(Listing(
            source="avito", ext_id=str(ext_id), title=title.strip(), url=href,
            price=price, currency="RUB",
            city=(geo.get("title") or geo.get_text(" ", strip=True)) if geo else "",
            condition="", seller="", is_business=False,
            images=[img.get("src")] if img and img.get("src") else [],
            published_at=date_el.get_text(" ", strip=True) if date_el else "",
            raw={},
        ))
    return out


def _api_params(search: Search) -> dict[str, Any]:
    sq = search.avito.as_params()
    params: dict[str, Any] = {"key": APP_KEY, "query": sq.get("query") or search.query, "page": 1,
                              "limit": max(1, min(search.limit, 50))}
    for src, dst in (("sort", "s"), ("location_id", "locationId"), ("category_id", "categoryId"),
                     ("price_min", "priceMin"), ("price_max", "priceMax")):
        if sq.get(src) is not None:
            params[dst] = sq[src]
    return params


MAX_PAGES = 6  # по 50 объявлений, между страницами канал сам держит паузу


def _relay_params(search: Search) -> dict[str, Any]:
    sq = search.avito.as_params()
    params: dict[str, Any] = {
        "query": sq.get("query") or search.query,
        "locationId": sq.get("location_id", RUSSIA_ID),
        "page": 1,
        "display": "list",
        "limit": max(1, min(search.limit, 50)),
    }
    for src, dst in (("sort", "s"), ("category_id", "categoryId"), ("price_min", "priceMin"),
                     ("price_max", "priceMax")):
        if sq.get(src) is not None:
            params[dst] = sq[src]
    return params


def fetch_relay(relay: Relay, search: Search) -> list[Listing]:
    """Основной канал: JSON каталога через translate.goog. Бросает RelayError."""
    params = _relay_params(search)
    items = parse_api(relay.get_json(params))
    if not items:
        raise RelayError("relay: пустой ответ каталога")
    seen = {x.ext_id for x in items}
    more = items
    streak = 0
    for item in items:  # сколько знакомого идёт подряд с самого начала выдачи
        streak = streak + 1 if search.known and search.known(item) else 0
    # заметно неполная страница последняя; чуть неполная бывает из-за рекламы
    while (len(more) >= params["limit"] * 0.6 and len(items) < search.limit
           and params["page"] < MAX_PAGES and not (search.stop_after and streak >= search.stop_after)):
        params = {**params, "page": params["page"] + 1}
        try:
            more = [x for x in parse_api(relay.get_json(params)) if x.ext_id not in seen]
        except Exception:  # первая страница есть: показываем её
            break
        seen |= {x.ext_id for x in more}
        items += more
        for item in more:  # выдача отсортирована по дате: серия знакомых обрывает обход
            if search.known:
                streak = streak + 1 if search.known(item) else 0
    return items[:search.limit]


def _asked(item: Listing, sq: dict[str, Any]) -> bool:
    """Объявление из общей выдачи подходит под город и цену запроса."""
    low, high, place = sq.get("price_min"), sq.get("price_max"), sq.get("location_id")
    if item.price is not None and ((low and item.price < low) or (high and item.price > high)):
        return False
    if place in (None, RUSSIA_ID):
        return True
    names = [name for name, number in CITIES.items() if number == place]
    where = item.city.lower().replace("ё", "е")
    return any(name.replace("ё", "е") in where for name in names)


def fetch_direct(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    """Прямой канал: mobile API → веб-JSON → HTML. Нужен российский IP/прокси."""
    sq = search.avito.as_params()
    query = sq.get("query") or search.query
    try:
        payload = fetcher.get_json(MOBILE_API, params=_api_params(search), headers=HEADERS)
        items = parse_api(payload)
        if items:
            yield from items
            return
    except Exception:
        pass
    try:
        params = {"query": query, "limit": max(1, min(search.limit, 50)), "page": 1}
        for src, dst in (("sort", "s"), ("location_id", "locationId"), ("category_id", "categoryId"),
                         ("price_min", "priceMin"), ("price_max", "priceMax")):
            if sq.get(src) is not None:
                params[dst] = sq[src]
        payload = fetcher.get_json(WEB_JSON, params=params, headers=HEADERS)
        items = parse_api(payload)
        if items:
            yield from items
            return
    except Exception:
        pass
    # страница выдачи не умеет ни раздел, ни город по номеру: с разделом сюда не идём, а город и цену проверяем сами
    if sq.get("category_id") is not None:
        raise RuntimeError("Avito не ответил с этим разделом")
    html = fetcher.get(WEB_SEARCH.format(slug="rossiya"),
                       params={"q": query, **({"s": sq["sort"]} if sq.get("sort") else {})}, headers=HEADERS).text
    yield from (x for x in parse_html(html) if _asked(x, sq))


def fetch(fetcher: Fetcher, search: Search, relay: Relay | None = None,
          channel: str = "auto") -> Iterator[Listing]:
    """Порядок каналов задаёт `avito.channel`: auto | relay | direct."""
    order = {"auto": ("relay", "direct"), "relay": ("relay",),
             "direct": ("direct",)}.get(channel or "auto", ("relay", "direct"))
    errors: list[str] = []
    for ch in order:
        if ch == "relay":
            if relay is None or not relay.available():
                errors.append("relay недоступен")
                continue
            try:
                items = fetch_relay(relay, search)
            except Exception as exc:
                errors.append(str(exc))
                continue
            yield from items
            return
        try:
            items = list(fetch_direct(fetcher, search))
        except Exception as exc:
            errors.append(f"direct: {exc}")
            continue
        if items:
            yield from items
            return
        errors.append("direct: пусто")
    raise RuntimeError("; ".join(errors) or "каналы недоступны")
