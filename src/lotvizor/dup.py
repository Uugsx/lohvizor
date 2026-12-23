"""Копии одного лота: продавец переставляет объявление или заливает его на несколько площадок.

Дедуп по адресу объявления не ловит перезалив: у копии другой id и другой адрес.
Совпадает то, что остаётся прежним, — файлы фотографий. Ключ строим по имени
файла без размера, качества и параметров CDN: одна и та же картинка в разных
пресетах даёт одно имя. Заголовок к ключу добавляем, чтобы разные лоты с общей
заглушкой «нет фото» не склеились.

Копию не выкидываем из базы, а показываем один раз — самый дешёвый вариант:
второй и третий дубль только мешают в выдаче.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Iterator

from .models import Listing

_FILE = re.compile(r"[?#].*$")
_EXT = re.compile(r"\.(jpe?g|png|webp|avif|gif|bmp)$", re.IGNORECASE)
_SIZE = re.compile(r"[_-](\d{2,3}x\d{2,3}|\d{2,4}w|s\d{2,4})(?=\.[a-z]+$|$)", re.IGNORECASE)
_PRESET = re.compile(r"\d{2,4}x\d{2,4}|[a-z]{1,2}\d{2,4}|big|small|thumbs?|original", re.IGNORECASE)
RULES = "2"  # поменял правила ниже: увеличь, и база пересчитает отпечатки
WEAK = 6  # имя короче или без цифр («image», «1») есть у всех фото площадки
_EDGE = re.compile(r"[^a-zа-я0-9]+")


def _name(url: str) -> str:
    """Имя файла без пресета CDN: ozon `.../c1000/x.jpg`, avito `.../635x635/x.jpg`.

    OLX всем фото даёт имя `image;s=800x800`, Wildberries `1.webp`: по такому имени
    склеились бы разные товары, поэтому у общих имён берём и путь.
    """
    path = [p for p in _FILE.sub("", url).split("://")[-1].split(";")[0].split("/")[1:] if p]
    base = _SIZE.sub("", _EXT.sub("", path[-1])) if path else ""
    if len(base) >= WEAK and any(ch.isdigit() for ch in base):
        return base
    return "/".join([*(p for p in path[:-1] if not _PRESET.fullmatch(p)), base])


def _flat(text: str) -> str:
    return _EDGE.sub("", text.lower())[:60]


def key(title: str, images: Iterable[str]) -> str:
    """Отпечаток лота; пусто, если фотографий нет — такие не склеиваем."""
    names = sorted({_name(u) for u in list(images)[:2] if u})[:2]
    if not names:
        return ""
    return hashlib.sha1("|".join([_flat(title), *names]).encode()).hexdigest()


def stamp(item: Listing) -> str:
    return key(item.title, item.images)


def unique(items: Iterable[Listing]) -> list[Listing]:
    """По одному лоту на копию — самый дешёвый из дублей."""
    best: dict[str, Listing] = {}
    out: list[Listing] = []
    for item in items:
        mark = stamp(item)
        if not mark:
            out.append(item)
            continue
        old = best.get(mark)
        if old is None:
            best[mark] = item
            out.append(item)
        elif (item.price or float("inf")) < (old.price or float("inf")):
            out[out.index(old)] = item
            best[mark] = item
    return out


def pairs(items: Iterable[Listing]) -> Iterator[tuple[Listing, str]]:
    """Поток с пометкой копии: пустая строка — первая встреча, иначе ключ дубля."""
    seen: set[str] = set()
    for item in items:
        mark = stamp(item)
        yield item, "" if not mark or mark not in seen else mark
        seen.add(mark)
