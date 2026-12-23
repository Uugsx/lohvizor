"""Vinted: каталожная страница через читалку r.jina.ai.

Сам сайт закрыт Fixie: на этом выходе 403 и напрямую, и через хост перевода,
поэтому и JSON API, и HTML недоступны. Читалка отдаёт готовый markdown с
названием, брендом, состоянием и ценой каждой карточки — этого хватает.
"""
from __future__ import annotations

import os
import re
from collections.abc import Iterator
from urllib.parse import quote

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing

SOURCE = "vinted"
CURRENCY = "EUR"
SITE = "https://www.vinted.lt"
CATALOG = f"{SITE}/catalog"
READER = "https://r.jina.ai/"
PER_PAGE = 24
HEADERS = {"Accept": "text/plain", "X-Return-Format": "markdown"}
# карточка читалки: подпись с метаданными (иногда с картинкой) и ссылка на лот.
# В сортировке по новизне читалка отдаёт ту же подпись текстом ссылки, без картинки
CARD = re.compile(r"(?:!\[Image \d+: (?P<imgalt>[^\]]*)\]\((?P<img>\S+)\)\s*\n+\s*)?"
                  r"\[(?P<alt>[^\]]*)\]\((?P<url>https://www\.vinted\.[a-z.]+/items/(?P<id>\d+)[^)]*)\)")
# скрытые лоты Vinted не показываем: они попадают в выдачу заглушками
DEAD = "This item is no longer available"
# цена в подписи: «40.00 €», «1 234,56 €» — разделитель бывает и точкой, и запятой
PRICE = re.compile(r"(\d[\d ]*)[.,](\d{2}) ?€")


def _price(text: str) -> float | None:
    for chunk in text.split(", "):
        m = PRICE.fullmatch(chunk.strip())
        if m:
            try:
                return round(float(m.group(1).replace(" ", "") + "." + m.group(2)), 2) or None
            except ValueError:
                return None
    return None


def _title(alt: str) -> str:
    """Название — всё, что в подписи не является брендом, состоянием, размером и ценой."""
    keep = [p for p in alt.split(", ") if not p.startswith(("brand: ", "condition: ", "size: "))
            and not PRICE.fullmatch(p.strip())]
    return ", ".join(keep).strip()


def _field(alt: str, name: str) -> str:
    for part in alt.split(", "):
        if part.startswith(f"{name}: "):
            return part[len(name) + 2:] .strip()
    return ""


def parse(text: str) -> list[Listing]:
    out: list[Listing] = []
    for m in CARD.finditer(text):
        alt = (m.group("imgalt") or m.group("alt")).lstrip(", ")
        if DEAD in text[m.end():m.end() + 400]:
            continue
        title = _title(alt)
        price = _price(alt)
        if not title or not price:
            continue
        out.append(Listing(
            source=SOURCE, ext_id=m.group("id"), title=title,
            url=m.group("url").split("?")[0], price=price, currency=CURRENCY,
            condition=_field(alt, "condition"), description=_field(alt, "brand"),
            images=[m.group("img")] if m.group("img") else [],
            raw={"id": m.group("id"), "size": _field(alt, "size")}))
    return out


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    want = max(1, search.limit)
    seen = 0
    streak = 0
    for page in range(1, want // PER_PAGE + 2):
        url = (f"{READER}{CATALOG}?search_text={quote(search.query)}"
               f"&order=newest_first&page={page}")
        try:
            text = fetcher.get(url, headers=HEADERS).text
        except RuntimeError as exc:
            raise RuntimeError(f"vinted: {exc}") from exc
        items = parse(text)
        if not items:
            return
        for item in items:
            yield item
            seen += 1
            if seen >= want:
                return
            if search.known:
                streak = streak + 1 if search.known(item) else 0
        # страница уже скачана, её смотрим целиком: ниже знакомых бывают снижения цен. Не берём только следующую
        if search.stop_after and streak >= search.stop_after:
            return


def available() -> bool:
    """Выключается переменной VINTED_OFF: читалка меняет лимиты без предупреждения."""
    return not os.environ.get("VINTED_OFF")
