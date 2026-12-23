from __future__ import annotations

import re
from functools import lru_cache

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


IPHONE_E = re.compile(r"\biphone \d{2} ?e\b")  # iPhone 16e дешевле обычного 16


@lru_cache(maxsize=20000)
def variant(text: str) -> frozenset[str]:
    """Линейка модели: pro/max/mini/plus — разные лоты, даже если база совпала."""
    norm = f" {norm_text(text)} "
    # все признаки сразу: «Redmi Note 12 Pro» это и Note, и Pro, иначе он равнялся Xiaomi 12 Pro.
    # Признак из двух слов ищем подряд: «Se vende iPhone 13» не iPhone SE
    found = {t for marker, toks in VARIANT.items() if f" {marker} " in norm for t in toks}
    if IPHONE_E.search(norm):
        found.add("e")
    return frozenset(found)


def score(buy_title: str, sell_title: str) -> float:
    base = similarity(buy_title, sell_title)
    a, b = specs(buy_title), specs(sell_title)
    if a and b:
        base += 0.15 if a == b else -0.10
    if variant(buy_title) != variant(sell_title):
        base -= 0.20
    ga, gb = generation(buy_title), generation(sell_title)
    if ga and gb and ga != gb:
        base -= 0.35
    return round(max(0.0, min(1.0, base)), 4)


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
        s = score(buy_title, c["title"])
        need = need_variant if variant(c["title"]) != va else min_score
        if s >= need:
            scored.append((c, s))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:max_pairs]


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
