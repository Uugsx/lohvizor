"""ДНС: поиск через читалку r.jina.ai.

Сайт закрыт Qrator: прямой запрос отдаёт 401 и страницу челленджа, JSON-API
каталога тоже. Читалка челлендж проходит и отдаёт markdown, где у каждой
карточки есть ссылка вида /product/<хеш>/<слаг>/, название в квадратных
скобках и цена строкой ниже «92 999₽».
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from urllib.parse import quote

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from .avail import mark, stock, unfinished

SOURCE = "dns"
CURRENCY = "RUB"
SITE = "https://www.dns-shop.ru"
SEARCH = f"{SITE}/search/"
READER = "https://r.jina.ai/"
HEADERS = {"Accept": "text/plain", "X-Return-Format": "markdown"}
# карточка: подпись картинки «Image N: <название>», за ней ссылка на лот
CARD = re.compile(r"!\[Image \d+: (?P<title>[^\]]{3,200})\]\([^)]*\)")
PRODUCT = re.compile(r"https://www\.dns-shop\.ru/product/(?P<id>[0-9a-f]{8,})/[^)\s]*")
CARD_GAP_URL = 600  # символов от подписи до ссылки на лот
# без картинки: текст в квадратных скобках и ссылка на лот
TEXT = re.compile(r"\[(?P<title>[^\[\]]{3,200})\]"
                  r"\((?P<url>https://www\.dns-shop\.ru/product/(?P<id>[0-9a-f]{8,})/[^)\s]*)[^)]*\)")
# цена стоит отдельной строкой после характеристик: «92 999₽». Рассрочка
# «от 9 066₽/ мес» идёт с «/» и в полное совпадение не попадает
PRICE = re.compile(r"^\s*(?P<price>\d[\d\s\u00a0]{2,14})₽\s*$", re.M)
CARD_GAP = 1600  # символов от названия до цены: дальше начинается следующая карточка
# вторая и следующие ссылки на тот же лот: рейтинг, «отзывы», «отличная надёжность»
JUNK = re.compile(r"[|]|отзыв|^[*\d.,\s]+$|^(сравнить|купить|в корзину)|надёжност")


def _price(text: str) -> float | None:
    m = PRICE.search(text)
    if not m:
        return None
    return float(re.sub(r"\D", "", m.group("price")) or 0) or None


def _card(text: str, link: re.Match[str]) -> str:
    """Текст карточки после ссылки, до следующего товара: чужие цена и «Нет в наличии» сюда не попадают."""
    end = min(len(text), link.end() + CARD_GAP)
    other = next((m.start() for m in PRODUCT.finditer(text, link.end(), end) if m.group("id") != link.group("id")), end)
    return text[link.end():other]


def parse(text: str) -> list[Listing]:
    pairs: list[tuple[int, str, re.Match[str]]] = []
    for m in CARD.finditer(text):
        link = PRODUCT.search(text, m.end(), m.end() + CARD_GAP_URL)
        if link:
            pairs.append((m.start(), " ".join(m.group("title").split()), link))
    for m in TEXT.finditer(text):
        pairs.append((m.start(), " ".join(m.group("title").split()), m))
    pairs.sort(key=lambda x: x[0])
    out: list[Listing] = []
    taken: set[str] = set()
    for _, title, link in pairs:
        pid = link.group("id")
        if not title or JUNK.search(title.lower()) or pid in taken:
            continue
        card = _card(text, link)
        price, have = _price(card), stock(card)
        if have is False:
            taken.add(pid)
        if not price or have is False:
            continue
        taken.add(pid)
        out.append(Listing(
            source=SOURCE, ext_id=pid, title=title,
            url=link.group(0).split("?")[0], price=price, currency=CURRENCY,
            raw={"id": pid, "mark": mark(have)}))
    return out


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    want = max(1, search.limit)
    seen = 0
    streak = 0
    for page in range(1, want // 30 + 2):
        url = f"{READER}{SEARCH}?q={quote(search.query)}&p={page}"
        try:
            text = fetcher.get(url, headers=HEADERS).text
        except RuntimeError as exc:
            raise RuntimeError(f"dns: {exc}") from exc
        items = parse(text)
        if not items:
            if page == 1 and unfinished(text, PRODUCT):
                raise RuntimeError("dns: страница пришла без товаров")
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
