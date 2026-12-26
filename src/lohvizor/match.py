from __future__ import annotations

import math
import re
from functools import lru_cache
from typing import Any

from . import editions
from .normalize import norm_text, similarity, specs

# поколение модели: iPhone 13 ≠ iPhone 17, Galaxy S21 ≠ S26
MODEL = re.compile(r"\b(iphone|pixel|redmi|realme|honor|galaxy|samsung|xiaomi|playstation|airpods)\s*"
                   r"(?:galaxy\s+|note\s+|pro\s+)?([sam])?\s*(\d{1,3})(?!\d)")

MAC_CHIP = re.compile(r"\bmacbook\b.*?\bm([1-5])(?!\w)")


@lru_cache(maxsize=20000)
def generation(text: str) -> str:
    norm = norm_text(text)
    m = MODEL.search(norm)
    if not m:
        chip = MAC_CHIP.search(norm)  # MacBook на M1 и на M3 стоят по-разному
        return f"macbook:m{chip[1]}" if chip else ""
    brand = m.group(1).replace("galaxy", "samsung")
    return f"{brand}:{m.group(3)}{m.group(2) or ''}"


VARIANT = {"pro max": ("pro", "max"), "airwrap": ("airwrap",), "pro": ("pro",),
           "plus": ("plus",),
           "ultra": ("ultra",), "mini": ("mini",), "max": ("max",),
           # «se» только после iPhone или Watch: на Vinted.es «Se vende», на Blocket «se bilder»
           "air": ("air",), "iphone se": ("se",), "watch se": ("se",),
           # дешёвые и другие версии той же линейки: S23 FE, P30 Lite, планшет Galaxy Tab S8
           "fe": ("fe",), "lite": ("lite",), "tab": ("tab",),
           # Redmi Note и Galaxy Note это отдельные линейки, а не Xiaomi 12 и не Galaxy S
           "xiaomi note": ("note",), "galaxy note": ("note",), "samsung note": ("note",)}

MK = re.compile(r"\b(?:mk|mark) ?(\d|iv|iii|ii|i|lll|ll)\b")  # K240 MkII, K240 Studio: ревизия меняет цену
ROMAN = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "ll": "2", "lll": "3"}
STUDIO = re.compile(r"\bstudio\b")  # студийные ревизии наушников и микрофонов
# признаки, которые нельзя прощать даже близким текстом: это разные версии товара
HARD = frozenset({"studio", "se", "e", "mk1", "mk2", "mk3", "mk4"})


IPHONE_E = re.compile(r"\biphone \d{2} ?e\b")  # iPhone 16e дешевле обычного 16


@lru_cache(maxsize=20000)
def variant(text: str) -> frozenset[str]:
    """Линейка модели: pro/max/mini/plus — разные лоты, даже если база совпала."""
    norm = f" {norm_text(text)} "
    # все признаки сразу: «Redmi Note 12 Pro» это и Note, и Pro, иначе он равнялся Xiaomi 12 Pro.
    # Признак из двух слов ищем подряд: «Se vende iPhone 13» не iPhone SE
    found = {t for marker, toks in VARIANT.items() if f" {marker} " in norm for t in toks}
    for num in MK.findall(norm):
        found.add(f"mk{ROMAN.get(num, num)}")
    if STUDIO.search(norm):
        found.add("studio")
    if IPHONE_E.search(norm):
        found.add("e")
    if "playstation" in norm:
        found.discard("plus")  # у приставок такой версии нет: «1tb+ GTA» и «Grade A Plus» не про модель
    return frozenset(found | editions.marks(text))


def hard(clash: bool, a: frozenset[str], b: frozenset[str]) -> bool:
    """Расхождение по «жёсткому» признаку: MkII против Studio, SE против обычного."""
    return clash and bool((a | b) & HARD)


def score(buy_title: str, sell_title: str) -> float:
    base = similarity(buy_title, sell_title)
    a, b = specs(buy_title), specs(sell_title)
    if a and b:
        base += 0.15 if a == b else -0.10
    va, vb = variant(buy_title), variant(sell_title)
    if va != vb:
        base -= 0.20
        if hard(True, va, vb):
            base -= 0.15  # K240 MkII дешевле K240 Studio, прощать это нельзя
    ga, gb = generation(buy_title), generation(sell_title)
    if ga and gb and ga != gb:
        base -= 0.35
    return round(max(0.0, min(1.0, base)), 4)


ALIKE = 0.02  # разница в похожести названий, за которой нет смысла


def _cost(c: Any) -> float:
    row = dict(c)
    return float(row.get("price_rub") or row.get("price") or 0)  # из базы приходит sqlite3.Row, у него нет get


def pick(buy_title: str, candidates: list[dict], min_score: float,
         max_pairs: int) -> list[tuple[dict, float]]:
    need_variant = max(min_score, 0.85)  # Pro/Max/mini — только при очень близком тексте
    va = variant(buy_title)
    ga = generation(buy_title)
    scored = []
    for c in candidates:
        gb = generation(c["title"])
        if ga and gb and ga != gb:      # iPhone 13 ≠ iPhone 17: другая цена рынка
            continue
        if editions.clash(buy_title, c["title"]):  # 128 и 256 ГБ, PS5 и PS5 Digital, Nexia 2015 и 2020
            continue
        s = score(buy_title, c["title"])
        vb = variant(c["title"])
        # MkII против Studio и SE против обычного — разные лоты: текстовой близости мало
        need = 0.9 if hard(True, va, vb) else need_variant if vb != va else min_score
        if s >= need:
            scored.append((c, s))
    scored.sort(key=lambda x: x[1], reverse=True)
    # названия одинаково похожи, а цены разные: случайная дорогая завысила бы прибыль, берём обычную
    alike = [x for x in scored if x[1] >= scored[0][1] - ALIKE] if scored else []
    prices = sorted(_cost(c) for c, _ in alike if _cost(c))
    if prices:
        usual = prices[(len(prices) - 1) // 2]
        alike.sort(key=lambda x: abs((_cost(x[0]) or math.inf) - usual))
    return (alike + scored[len(alike):])[:max_pairs]


def model_query(title: str) -> str:
    """Поисковый запрос для Avito по заголовку OLX: модель + объём, без шума."""
    gen = generation(title)
    if not gen:
        return ""
    brand, _, num = gen.partition(":")
    head = f"galaxy {num}" if brand == "samsung" else f"{brand} {num}"
    parts = [head] + [s.split(":")[1].rstrip("gtm") for s in specs(title) if s.startswith("mem:")]
    if "ultra" in variant(title):
        parts.append("ultra")
    if "pro" in variant(title):
        parts.append("pro")
        if "max" in variant(title):
            parts.append("max")
    if "e" in variant(title):
        parts[0] += "e"
    return " ".join(parts)
