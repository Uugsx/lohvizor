"""М.Видео: поиск через читалку r.jina.ai.

Сайт — SPA: прямой запрос отдаёт пустой каркас, товары рисует скрипт.
Читалка скрипт исполняет и возвращает markdown, где карточка — строка с
подписью картинки «Image N: <название>», бонусами, ценой и ссылкой на
/products/<id>. Цена идёт последней суммой в рублях перед ссылкой.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from urllib.parse import quote

from ..config import Search
from ..http_client import Fetcher
from ..models import Listing
from .avail import mark, stock, unfinished

SOURCE = "mvideo"
CURRENCY = "RUB"
SITE = "https://www.mvideo.ru"
SEARCH = f"{SITE}/search"
READER = "https://r.jina.ai/"
HEADERS = {"Accept": "text/plain", "X-Return-Format": "markdown"}
# карточка: подпись картинки «Image N: <название>», ссылка на товар в той же строке
CARD = re.compile(r"!\[Image \d+: (?P<title>[^\]]{3,200})\]\((?P<pic>[^)\s]*)[^)]*\)")
PRODUCT = re.compile(r"https://www\.mvideo\.ru/products/(?P<id>\d+)")
CARD_GAP_URL = 900  # символов от подписи до ссылки на товар
# цена: сумма с разбивкой по три цифры перед знаком рубля. Перед ней стоят бонусы, около 5% от цены:
# «22 100 441 990 ₽» это 22 100 бонусов и 441 990 ₽, а не двадцать два миллиарда
PRICE = re.compile(r"(?P<price>\d{1,3}(?:[\s\u00a0]\d{3})+|\d{3,7})\s*₽")
BONUS = 0.15  # бонусов бывает около 5% от цены, с запасом 15%
MANY = 10_000_000  # дороже в М.Видео ничего нет: значит, спереди приклеились бонусы
JUNK = re.compile(r"^(в корзину|сравнить|купить)$|бонусов?$")


def _price(text: str) -> float | None:
    m = PRICE.search(text)
    if not m:
        return None
    value = int(re.sub(r"\D", "", m.group("price")) or 0)
    bonus = text[:m.start()].rstrip().endswith("+")
    if value >= MANY or (bonus and value >= 1_000_000):
        value %= 1_000_000
    elif bonus and (parts := re.findall(r"\d+", m.group("price"))) and len(parts) == 2 and int(parts[0]) < int(parts[1]) * BONUS:
        value = int(parts[1])  # «+40 799 ₽»: 40 бонусов и товар за 799 ₽
    return float(value) or None


def parse(text: str) -> list[Listing]:
    pairs: list[tuple[int, str, re.Match[str], str]] = []
    for m in CARD.finditer(text):
        link = PRODUCT.search(text, m.end(), m.end() + CARD_GAP_URL)
        if link:
            pairs.append((m.end(), " ".join(m.group("title").split()), link, m.group("pic")))
    pairs.sort(key=lambda x: x[0])
    out: list[Listing] = []
    taken: set[str] = set()
    for start, title, link, pic in pairs:
        pid = link.group("id")
        if not title or JUNK.search(title.lower()) or pid in taken:
            continue
        price = _price(text[start:link.start()])
        # кнопка бывает и до ссылки, и после неё: смотрим до подписи следующей карточки
        following = CARD.search(text, link.end())
        end = min(following.start() if following else len(text), link.end() + CARD_GAP_URL)
        have = stock(text[start:end])
        if not price or have is False:
            continue
        taken.add(pid)
        out.append(Listing(
            source=SOURCE, ext_id=pid, title=title,
            url=f"{SITE}/products/{pid}", price=price, currency=CURRENCY,
            images=[pic] if pic.startswith("https://") else [],
            raw={"id": pid, "mark": mark(have)}))
    return out


def fetch(fetcher: Fetcher, search: Search) -> Iterator[Listing]:
    want = max(1, search.limit)
    seen = 0
    streak = 0
    for page in range(1, want // 30 + 2):
        url = f"{READER}{SEARCH}?q={quote(search.query)}&page={page}"
        try:
            text = fetcher.get(url, headers=HEADERS).text
        except RuntimeError as exc:
            raise RuntimeError(f"mvideo: {exc}") from exc
        items = parse(text)
        if not items:
            if page == 1 and unfinished(text, PRODUCT):
                raise RuntimeError("mvideo: страница пришла без товаров")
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
