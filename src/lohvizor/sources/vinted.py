"""Vinted: каталожная страница через читалку r.jina.ai.

Сам сайт закрыт Fixie: на этом выходе 403 и напрямую, и через хост перевода,
поэтому и JSON API, и HTML недоступны. Читалка отдаёт готовый markdown с
названием, брендом, состоянием и ценой каждой карточки — этого хватает.

Читалка годится и для страновых доменов (`vinted.de`, `vinted.fr`): свой домен
даёт свою страну выдачи, а закрытый для программ адрес остаётся за читалкой.
Маршрут выбирает `sources/access.py`: читалка первая, но если сайт однажды
пустит напрямую, страница возьмётся от него.
"""
from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterator
from urllib.parse import quote

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from . import access

SOURCE = "vinted"
CURRENCY = "EUR"
SITE = "https://www.vinted.lt"
CATALOG = f"{SITE}/catalog"
PER_PAGE = 24
HEADERS = access.READER_HEADERS
# карточка читалки: подпись с метаданными (иногда с картинкой) и ссылка на лот.
# В сортировке по новизне читалка отдаёт ту же подпись текстом ссылки, без картинки
CARD = re.compile(r"(?:!\[Image \d+: (?P<imgalt>[^\]]*)\]\((?P<img>\S+)\)\s*\n+\s*)?"
                  r"\[(?P<alt>[^\]]*)\]\((?P<url>https://www\.vinted\.[a-z.]+/items/(?P<id>\d+)[^)]*)\)")
# скрытые лоты Vinted не показываем: они попадают в выдачу заглушками
DEAD = "This item is no longer available"
# цена в подписи: «40.00 €», «1 234,56 €» — разделитель бывает и точкой, и запятой.
# у страновых доменов валюта своя (vinted.co.uk — фунт), поэтому знак входит в образец
SIGNS = {"€": "EUR", "£": "GBP", "$": "USD"}
PRICE = re.compile(r"(\d[\d\s\u00a0.,]*?)[.,](\d{2}) ?([€£$])")  # «1,250.00 £», «40.00 €»


def _price(text: str) -> tuple[float, str]:
    """Сумма и валюта из подписи: «1,250.00 £» -> (1250.0, GBP)."""
    for chunk in text.split(", "):
        m = PRICE.fullmatch(chunk.strip())
        if m:
            try:
                whole = re.sub(r"[^\d]", "", m.group(1))
                return round(float(whole + "." + m.group(2)), 2) or 0.0, SIGNS[m[3]]
            except ValueError:
                return 0.0, ""
    return 0.0, ""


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


def parse(text: str, source: str = SOURCE, currency: str = CURRENCY) -> list[Listing]:
    """source и currency — для страновых доменов: площадка та же, страна своя."""
    out: list[Listing] = []
    for m in CARD.finditer(text):
        alt = (m.group("imgalt") or m.group("alt")).lstrip(", ")
        if DEAD in text[m.end():m.end() + 400]:
            continue
        title = _title(alt)
        price, sign = _price(alt)
        if not title or not price:
            continue
        out.append(Listing(
            source=source, ext_id=m.group("id"), title=title,
            url=m.group("url").split("?")[0], price=price, currency=sign or currency,
            condition=_field(alt, "condition"), description=_field(alt, "brand"),
            images=[m.group("img")] if m.group("img") else [],
            raw={"id": m.group("id"), "size": _field(alt, "size")}))
    return out


def fetch(fetcher: Fetcher, search: Search, source: str = SOURCE, site: str = SITE,
          read: Callable[[str], list[Listing]] | None = None) -> Iterator[Listing]:
    """source, site и read — для странового домена: свой источник, свой каталог, свой разбор."""
    want = max(1, search.limit)
    parse_page = read or (lambda text: parse(text, source=source))
    seen = 0
    streak = 0
    for page in range(1, want // PER_PAGE + 2):
        url = f"{site}/catalog?search_text={quote(search.query)}&order=newest_first&page={page}"
        try:
            text, _ = access.ask(fetcher, url, headers=HEADERS, first="reader", shortest=4000)
        except RuntimeError as exc:
            raise RuntimeError(f"vinted: {exc}") from exc
        items = parse_page(text)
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
