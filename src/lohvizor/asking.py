"""Уборка в запросе до разбора: невидимые символы, эмодзи, опечатки в марках, слова с минусом."""
from __future__ import annotations

import re
import unicodedata

from rapidfuzz.distance import OSA

from . import goods, match
from .normalize import ALIASES, HIDDEN, is_car, norm_text, plain_letters

_MINUS = re.compile(r"(?<!\S)[-−–](?=[^\W\d_])([^\s,]+)")
_BRANDS = ("iphone", "samsung", "xiaomi", "redmi", "macbook", "playstation", "airpods", "nintendo", "айфон", "самсунг", "сяоми", "редми", "макбук")
_TYPO = 1  # столько букв может быть не так: «iphine», «айфн». Две правки уже делают из «airports» наушники
_KEEP = {"phone", "редкий", "radmin", "airpod", "red", "readme"}
# настоящие слова в одной букве от марки: правим, только если дальше номер модели («самсун с23», «афон 13»)
_REAL = {"реджи", "реми", "remi", "редки", "афон", "samsun", "самсун", "remy", "redm"}
_MODEL_NEXT = re.compile(r"(?:[sсaа]?\d{1,3}|note|нот|ноут|galaxy|pro|про)(?!\w)", re.I)
_GIG = re.compile(r"(?<=\d)\s?(?:гиг\w*|gig\w*)(?!\w)", re.I)
_NEW = re.compile(r"(?<!\w)(?:brand[\s-]+new|sealed)(?!\w)", re.I)
_NEW_EDGE = re.compile(r"^new\s+(?!balance|3ds|2ds|york|era|age|look)|\s+new$", re.I)
_IPHONE_X = re.compile(r"(?<!\w)(iphone|айфон)(?=(?:x[rs]?|х[рс]?|se)(?:\s?max)?(?!\w))", re.I)  # «iphonex 256»: X это модель
_WEIGHT = re.compile(r"\d\s*(?:г|гр|кг|мл|л|шт|м|см|мм|g|kg|ml)(?!\w)", re.I)
_LAND = re.compile(r"(?<!\w)(?:узбекистан\w*|ўзбекистон\w*|o['‘ʻ’]?zbekiston\w*|uzbekistan)(?!\w)", re.I)


def clean(text: str) -> str:
    """Без эмодзи и невидимых символов. Знаки валют и буквы любых языков остаются."""
    text = HIDDEN.sub("", plain_letters(text or ""))
    return " ".join("".join(" " if unicodedata.category(c) in ("So", "Cs", "Co", "Cn", "Cc", "Sk") and c not in "°^`" else c for c in text).split())


def _fix(word: str, after: str = "") -> str:
    """Опечатка в марке. after: следующее слово запроса."""
    low = word.lower()
    if len(low) < 4 or low in _KEEP or low in ALIASES or not low.isalpha() or norm_text(low) in _BRANDS:
        return word
    if low in _REAL and not _MODEL_NEXT.match(after):
        return word
    best = min(_BRANDS, key=lambda b: OSA.distance(low, b))
    same_edge = low[0] == best[0] or low[1:3] == best[1:3]
    return best if same_edge and OSA.distance(low, best) <= _TYPO else word


def tidy(text: str) -> str:
    """Запрос так, как его поймут площадки: «ipone 13 128гиг» -> «iphone 13 128 гб»."""
    text = _GIG.sub(" гб", clean(text))
    words = _IPHONE_X.sub(r"\1 ", text).split()
    text = " ".join(_fix(w, after) for w, after in zip(words, [*words[1:], ""], strict=True))
    text = _NEW.sub("новый", text)
    if _NEW_EDGE.search(text) and match.generation(text):
        text = _NEW_EDGE.sub(" новый ", text).strip()
    short = " ".join(_LAND.sub(" ", text).split())
    # «Чай Узбекистан 100 г»: страна тут название товара, а в «iphone 13 узбекистан» лишняя
    model = bool(match.generation(short) or is_car(short) or goods.key(short))
    return short if re.search(r"\d", short) and (model or not _WEIGHT.search(short) and _LAND.search(text.split()[-1])) else text


def split_minus(text: str) -> tuple[str, list[str]]:
    """«iphone 13 -чехол» -> («iphone 13», [«чехол»]). Одни минусы без товара не трогаем."""
    text = clean(text)
    rest = " ".join(_MINUS.sub(" ", text).split())
    return (rest, [w.strip(".,;") for w in _MINUS.findall(text)]) if norm_text(rest) else (text, [])


def add_stops(stop: str, more: list[str], limit: int = 300) -> str:
    """Слова с минусом к уже вписанным стоп-словам, без повторов."""
    own = [w.strip() for w in stop.split(",") if w.strip()]
    for word in more:
        if word.lower() not in (w.lower() for w in own) and len(", ".join([*own, word])) <= limit:
            own.append(word)
    return ", ".join(own)
