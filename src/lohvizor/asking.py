"""Уборка в запросе до разбора: невидимые символы, эмодзи, опечатки в марках, слова с минусом."""
from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

from . import match
from .normalize import ALIASES, HIDDEN, norm_text, plain_letters

_MINUS = re.compile(r"(?<!\S)[-−–](?=[^\W\d_])([^\s,]+)")
_BRANDS = ("iphone", "samsung", "xiaomi", "redmi", "macbook", "playstation", "airpods", "nintendo", "айфон", "самсунг", "сяоми", "редми", "макбук")
_CLOSE = 80  # похожесть слова на марку, от которой это опечатка: «iphine», «айфн»
_KEEP = {"phone", "редкий", "radmin", "airpod", "red", "readme"}
_GIG = re.compile(r"(?<=\d)\s?(?:гиг\w*|gig\w*)(?!\w)", re.I)
_NEW = re.compile(r"(?<!\w)(?:brand[\s-]+new|sealed)(?!\w)", re.I)
_NEW_EDGE = re.compile(r"^new\s+(?!balance|3ds|2ds|york|era|age|look)|\s+new$", re.I)
_LAND = re.compile(r"(?<!\w)(?:узбекистан\w*|ўзбекистон\w*|o['‘ʻ’]?zbekiston\w*|uzbekistan)(?!\w)", re.I)


def clean(text: str) -> str:
    """Без эмодзи и невидимых символов. Знаки валют и буквы любых языков остаются."""
    text = HIDDEN.sub("", plain_letters(text or ""))
    return " ".join("".join(" " if unicodedata.category(c) in ("So", "Cs", "Co", "Cn", "Cc", "Sk") and c not in "°^`" else c for c in text).split())


def _fix(word: str) -> str:
    low = word.lower()
    if len(low) < 4 or low in _KEEP or low in ALIASES or not low.isalpha() or norm_text(low) in _BRANDS:
        return word
    best = max(_BRANDS, key=lambda b: fuzz.ratio(low, b))
    same_edge = low[0] == best[0] or low[1:3] == best[1:3]
    return best if same_edge and abs(len(best) - len(low)) <= 1 and fuzz.ratio(low, best) >= _CLOSE else word


def tidy(text: str) -> str:
    """Запрос так, как его поймут площадки: «ipone 13 128гиг» -> «iphone 13 128 гб»."""
    text = _GIG.sub(" гб", clean(text))
    text = " ".join(_fix(w) for w in text.split())
    text = _NEW.sub("новый", text)
    if _NEW_EDGE.search(text) and match.generation(text):
        text = _NEW_EDGE.sub(" новый ", text).strip()
    short = " ".join(_LAND.sub(" ", text).split())
    return short if re.search(r"\d", short) else text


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
