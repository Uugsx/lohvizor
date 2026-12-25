"""Цвет в запросе: в заголовке его часто не пишут, поэтому отсутствие цвета не повод прятать объявление."""
from __future__ import annotations

import re

COLORS = {
    "black": r"black|midnight|graphite|черн\w*|графит\w*|qora|schwarz\w*|noir\w*|negr[oa]|nero|czarn\w*|siyah",
    "white": r"white|starlight|бел(?:ый|ая|ое|ые|ого|ую)|oq|weiss\w*|weiß\w*|blanc\w*|bianc\w*|bial\w*|beyaz",
    "blue": r"blue|син(?:ий|яя|ее|ие)|голуб\w*|ko['‘’]?k|blau\w*|bleu\w*|azul|blu|niebiesk\w*|mavi",
    "red": r"(?:\(?product\)?\s*)?red|красн\w*|qizil|rot|rouge|roj[oa]|rosso|czerwon\w*|kirmizi",
    "green": r"green|зелен\w*|yashil|grun\w*|grün\w*|vert|verde|zielon\w*|yesil",
    "pink": r"pink|розов\w*|pushti|rosa|rose|pembe",
    "purple": r"purple|violet|lavender|фиолетов\w*|сиренев\w*|лаванд\w*|lila|mor",
    "yellow": r"yellow|желт\w*|sariq|gelb\w*|jaune|amarill[oa]",
    "gold": r"gold(?:en)?|золот\w*|oltin",
    "gray": r"gr[ae]y|silver|сер(?:ый|ая|ое|ые)|серебр\w*|kumush\w*|grau\w*|gris|silber\w*",
    "orange": r"orange|оранжев\w*",
}
_RX = {name: re.compile(rf"(?<!\w)(?:{rx})(?!\w)") for name, rx in COLORS.items()}
_ANY = re.compile(rf"(?<!\w)(?:{'|'.join(COLORS.values())})(?!\w)")
_TAIL = re.compile(r"[\s,]*(?:titanium|титан\w*|matte|матов\w*|(?:\d+\s*(?:gb|гб|tb|тб))|(?:64|128|256|512|1024))?")  # что бывает после цвета


# имя вещи, а не её цвет
_NAMES = re.compile(r"(?<!\w)(?:бел\w+\s+(?:медвед|ноч)|сер\w+\s+кардинал|красн\w+\s+(?:шапочк|полян)|черн\w+\s+(?:квадрат|пантер|вдов)|золот\w+\s+(?:рыбк|петуш))", re.I)


def _low(text: str) -> str:
    return text.lower().replace("ё", "е")


def named(text: str) -> set[str]:
    """Какие цвета названы."""
    low = _low(text)
    return {name for name, rx in _RX.items() if rx.search(low)}


def split(query: str) -> tuple[str, set[str]]:
    """«iphone 17 black» → («iphone 17», {black}). Цвет в середине имени («call of duty black ops») не трогаем."""
    low = _low(query)
    found = list(_ANY.finditer(low))
    if not found or _NAMES.search(low):
        return query, set()
    first, last = found[0], found[-1]
    if first.start() == 0 and len(found) == 1 and re.match(r"[а-я]", low) and len(low.split()) > 2:
        return query[first.end():].strip(), named(query)  # «чёрный iphone 17»
    rest = low[last.end():]
    before = low[:first.start()]
    if not re.fullmatch(rf"(?:{_TAIL.pattern})*", rest) or _ANY.sub("", low[first.start():last.end()]).strip(" ,/-+и"):
        return query, set()
    tail = re.sub(r"(?i)titanium|титан\w*|matte|матов\w*", "", query[last.end():])
    plain = " ".join((query[:first.start()] + " " + tail).split())
    if len(before.split()) < 2 and not re.search(r"\d", before):  # «Tefal black», «Black Shark 5»: тут цвет может быть именем
        return query, set()
    return plain, named(query)


def fits(title: str, asked: set[str]) -> bool:
    """Другой цвет не подходит, не названный подходит."""
    have = named(title)
    return not asked or not have or bool(have & asked)
