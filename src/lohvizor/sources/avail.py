"""Есть ли товар в магазине. Нет в наличии: в выдачу не берём. Непонятно: берём, но говорим об этом."""
from __future__ import annotations

import re

IN_STOCK = "В наличии"  # пометка объявления; без неё страница просит уточнить наличие на сайте

_GONE = re.compile(r"нет в (наличии|продаже)|уведомить|узнать о поступлении|сообщить о (поступлении|наличии)|"
                   r"(товар|скоро) (закончился|появится)|распродан|снят с продажи|недоступен", re.IGNORECASE)
_HERE = re.compile(r"в корзину|\bкупить\b|(?<!нет )в наличии|самовывоз|доставим|addToCart", re.IGNORECASE)


def stock(text: str) -> bool | None:
    """True: можно купить, False: нельзя, None: магазин не написал. Отказ важнее: «Купить» бывает и в меню."""
    if _GONE.search(text):
        return False
    return True if _HERE.search(text) else None


def mark(have: bool | None) -> str:
    return IN_STOCK if have else ""
