"""Ozon: поиск через мобильный entrypoint, доступ закрыт зарубежным IP.

Прямой `www.ozon.ru/api/...` отдаёт 403, а хост перевода тот же запрос
пропускает. Ответ — состояние виджета `tileGridDesktop-*`: в нём позиции
со sku, ссылкой, картинкой и блоком `priceV2` (сначала текущая цена,
второй элемент — зачёркнутая старая).
"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Iterator
from typing import Any
from urllib.parse import quote

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from .avail import mark, stock
from .bypass import get_json

SOURCE = "ozon"
CURRENCY = "RUB"
SITE = "https://www.ozon.ru"
ENTRY = "https://www.ozon.ru/api/entrypoint-api.bx/page/json/v2"
PER_PAGE = 36
_NUM = re.compile(r"\d[\d\s\u00a0]*")
_RATING = re.compile(r"^[\d.,]+$")
_TILE = "tileGridDesktop"


def _price(text: str) -> float | None:
    m = _NUM.search(text or "")
    if not m:
        return None
    value = float(re.sub(r"\D", "", m.group(0)) or 0)
    return value or None


def _text(node: Any) -> str:
    """Текст из блока состояния: строка или словарь с полем text."""
    if isinstance(node, str):
        return node.strip()
    if isinstance(node, dict):
        for key in ("text", "title", "value"):
            if isinstance(node.get(key), str):
                return str(node[key]).strip()
    return ""


def _title(states: list[dict[str, Any]]) -> str:
    """Название помечено `id: name`; без него берём самый длинный текст плитки."""
    texts = [_text(s.get("textDS")) for s in states if s.get("type") == "textDS"]
    named = [_text(s.get("textDS")) for s in states
             if s.get("type") == "textDS" and (s.get("id") == "name"
                                               or (s.get("textDS") or {}).get("testInfo", {}).get(
                                                   "automatizationId") == "tile-name")]
    return (named or sorted(texts, key=len, reverse=True) or [""])[0]


def _brand(states: list[dict[str, Any]]) -> str:
    """Бренд в списке меток; рейтинг «5.0» брендом не считается."""
    for state in states:
        if state.get("type") != "labelListV2":
            continue
        for label in (state.get("labelListV2") or {}).get("items") or []:
            text = _text(label.get("text"))
            if text and not _RATING.match(text) and "отзыв" not in text.lower():
                return text
    return ""


def parse(state: dict[str, Any]) -> list[Listing]:
    out: list[Listing] = []
    for key, raw in (state.get("widgetStates") or {}).items():
        if not key.startswith(_TILE):
            continue
        try:
            tile = json.loads(raw)
        except (TypeError, ValueError):
            continue
        for item in (tile.get("items") or []) if isinstance(tile, dict) else []:
            if not isinstance(item, dict):
                continue  # одна странная карточка не должна ронять всю страницу
            sku = str(item.get("sku") or "")
            link = str((item.get("action") or {}).get("link") or "")
            if not sku or not link:
                continue
            states = [s for s in item.get("mainState") or [] if isinstance(s, dict)]
            title = _title(states)
            prices = [s for s in states if s.get("type") == "priceV2"]
            price = None
            if prices:
                texts = (prices[0].get("priceV2") or {}).get("price") or []
                price = _price(_text(texts[0])) if texts else None
            if not price:  # без цены плитка бесполезна и в сравнении, и в оценке
                continue
            have = stock(json.dumps([item.get("multiButton"), states], ensure_ascii=False))
            if have is False:
                continue
            brand = _brand(states)
            if not title:
                title = link.strip("/").split("/")[-1].rsplit("-", 1)[0].replace("-", " ")
            images = [str(img.get("image", {}).get("link") or "")
                      for img in ((item.get("tileImage") or {}).get("items") or [])]
            out.append(Listing(
                source=SOURCE, ext_id=sku, title=title,
                url=SITE + link, price=price, currency=CURRENCY,
                seller=brand, description=brand, raw={"sku": sku, "mark": mark(have)}))
            out[-1].images = [i for i in images if i]
    return out


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    want = max(1, search.limit)
    seen = 0
    for page in range(1, want // PER_PAGE + 2):
        target = f"/search/?text={quote(search.query)}&sorting=price&page={page}"
        state = _state(fetcher, f"{ENTRY}?url={quote(target, safe='')}")
        items = parse(state)
        if not items:
            break
        for item in items:
            yield item
            seen += 1
            if seen >= want:
                return


def _state(fetcher: Fetcher, url: str) -> dict[str, Any]:
    """Виджет отдаётся не с первого раза: 429 приходит и на прогретый хост."""
    last = ""
    for attempt in range(3):
        try:
            return get_json(fetcher, url)
        except RuntimeError as exc:  # 429/408 Гарант не снимает: ждём и пробуем снова
            last = str(exc)
            if "429" not in last and "408" not in last:
                raise
            time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"ozon: {last}")
