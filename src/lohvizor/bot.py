"""Telegram-бот: подписки на свежие объявления, карточки с кнопками, статусы сделок.

Два потока: основной читает команды (long polling), второй обходит площадки.
Писать продавцу и бронировать бот не умеет намеренно: последний шаг за человеком.
"""
from __future__ import annotations

import contextlib
import html
import math
import os
import re
import sqlite3
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

import requests

from . import (
    asking,
    compare,
    consoles,
    digest,
    dup,
    flags,
    flip,
    hunt,
    life,
    match,
    shops,
    sites,
    stock,
    swap,
    updates,
    zone,
)
from .cities import (
    canon,
    city_id,
    district,
    filters,
    fits,
    inner_city,
    known,
    latin,
    split_words,
    tail_city,
)
from .config import Config, load
from .db import Db
from .engine import best_deal
from .fx import Fx
from .hidden import PAGE as FROM_PAGE
from .hidden import seller_key
from .http_client import Fetcher
from .i18n import echo, english_payload
from .models import Listing
from .normalize import condition_kind, norm_text, published_slack, published_ts
from .relay import Relay
from .sources import REGISTRY, of_country, simple_search, world
from .sources import fetch as fetch_source

API = "https://api.telegram.org/bot{token}/{method}"
MAX_TEXT = 4000  # предел Telegram 4096, с запасом
PAGE = 50            # сколько свежих объявлений смотрим за обход
MAX_PER_TICK = 10    # не заваливаем чат: остальное придёт следующим обходом
DROP = 0.97          # снижение цены от 3% считаем новостью
COPY_LIMIT = 256     # предел Telegram для кнопки копирования
DIGEST_TICK = 300.0  # сек: как часто смотреть, не пора ли слать сводку
SCAN_WORKERS = 4     # сколько площадок обходим одновременно
MAX_QUERY = 100      # знаков в запросе подписки
MAX_TEMPLATE = 180   # знаков в сообщении продавцу: с названием ещё влезает в кнопку Telegram
STOP_AFTER_SEEN = 5  # столько знакомых подряд: дальше листать нечего
FRESH_GAP = 8.0      # пауза, пока лента отдаёт новые: секунды, а не минут
HOT_FLOOR = {"avito": 60.0}  # сек, чаще не ходим даже за новыми
DEALS_SHOWN = 15     # столько сделок показывает /deals
LIST_AT_ONCE = 5     # столько карточек /list шлём сразу
SEND_GAP = 1.0       # сек между карточками в один чат: Telegram просит не чаще раза в секунду
DEFAULT_TEXT_EN = "Hello! Is “{title}” still available? I would like to buy it."
DEFAULT_TEXT = "Здравствуйте! Объявление «{title}» ещё актуально? Готов забрать."
CURRENCIES = (("UZS", r"сум|sum|uzs|so['‘ʻ’]?m|сўм"), ("KZT", r"тенге|тг|kzt|₸"), ("UAH", r"грн|гривен|uah|₴"),
              ("PLN", r"zł|злот|pln"), ("RON", r"лей|леев|lei|ron"), ("KGS", r"\bсом|kgs"),
              ("AMD", r"драм|amd|֏"), ("TJS", r"сомони|tjs"), ("USD", r"\$|долл|dollar|бакс|usd|(?<!\w)[уy]\.?\s?[еe]\.?(?!\w)"),
              ("EUR", r"€|евро|eur"), ("RUB", r"₽|руб|rub|(?<![^\W\d])р(?!\w)"))
SIGNS = {"RUB": "₽", "UZS": "сум", "EUR": "€", "USD": "$", "KZT": "₸", "UAH": "грн", "PLN": "zł",
         "RON": "lei", "KGS": "сом", "AMD": "֏", "TJS": "сомони", "GBP": "£", "UYE": "у.е.", "GEL": "₾", "CZK": "Kč", "HUF": "Ft",
         "BGN": "лв", "SEK": "kr", "NOK": "kr", "DKK": "kr", "JPY": "¥", "KRW": "₩", "VND": "₫", "CAD": "C$", "MDL": "лей", "MAD": "дирхам"}
CONDITIONS = {"": "любое", "new": "новое", "used": "б/у"}
DEAL_NAMES = {"work": "в работе", "bought": "куплено", "sold": "продано", "dropped": "отказ"}
HELP = (
    "Слежу за объявлениями по твоим фильтрам.\n\n"
    "/new iphone 13 128: новая подписка\n"
    "/new iphone 13 до 5 млн сум: сразу с ценой\n"
    "/new iphone 13 б/у самарканд: с состоянием и городом\n"
    "/hunt iphone 13 до 5 млн сум: только то, что выгодно перепродать\n"
    "/swap iphone 13 на iphone 15: кто готов меняться\n"
    "/swap iphone 13: все, кому нужна твоя вещь\n"
    "/compare iphone 13 128: сравнить цены по площадкам\n"
    "/list: подписки и фильтры\n"
    "/deals: сделки в работе\n"
    "/digest: сводка сейчас, «/digest off» выключает утреннюю\n"
    "/text: шаблон сообщения продавцу\n"
    "/status: когда площадки отвечали в последний раз"
)
COMMANDS = [("new", "новая подписка"), ("hunt", "охота на выгодное"), ("swap", "обмен"), ("compare", "сравнить цены"),
            ("list", "мои подписки"), ("deals", "сделки"), ("digest", "сводка за сутки"),
            ("text", "шаблон сообщения"), ("status", "состояние площадок")]
TOO_LONG = "Запрос длинный, взял только начало. Чем он короче, тем больше найдётся."
NOTHING = "Это условия, а что искать, не сказано. Добавь название, например: iphone 13 до 5 млн сум"
PROMPTS = {
    "query": "Что искать? Например: iphone 13 128",
    "swap": "Что отдаёшь и что хочешь? Например: iphone 13 128 на iphone 15. Без «на» пришлю всех, кому нужна твоя вещь.",
    "price": "Цена: «5000-12000», «до 12 млн сум», «от 5000». «0» снимает фильтр.",
    "gain": "Охота: пришлю только то, что можно перепродать на той же площадке. Прибыль от скольки? "
            "Например: «500 тыс сум» или «5000 руб». «0» выключает охоту.",
    "city": "Город или несколько через запятую: «Ташкент, Москва». «0» снимает фильтр.",
    "stop": "Стоп-слова через запятую: «копия, ремонт, запчасти». «0» снимает фильтр.",
}

_SWAP_ASK = re.compile(r"(?:обмен|обмін|(?:по|об)?меняю|obmen|swap|trade)\w*\s*:?\s+\S", re.I)
MAX_PRICE = 1e13  # больше не стоит ничего: это опечатка
_MULT = ((1e9, r"миллиард\w*|млрд|mlrd|milliard|billion"), (1e6, r"миллион\w*|млн|mln|million|лям\w*|(?:кк|kk)(?![a-zа-яё])"),
         (1e3, r"тысяч\w*|тыс|ming|минг|[кk](?![a-zа-яё])"))  # ming: тыс. по-узбекски
_M = "(?:" + "|".join(rx for _, rx in _MULT) + ")"  # «300 kzt» это не 300 тысяч
_NUM = re.compile(rf"(\d{{1,3}}(?:[.,]\d{{3}}){{2,}}(?!\d)|\d[\d\s\u00a0]*(?:[.,]\d+)?)\s*({_M})?", re.I)


def _times(word: str | None) -> float:
    """Множитель словом: «миллионов», «лямов», «кк», «тыс»."""
    return next((n for n, rx in _MULT if word and re.fullmatch(rx, word, re.I)), 1.0)


_PHONES = (
    re.compile(r"(?<!\d)\+?998[\s\-()]*\d{2}[\s\-()]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}(?!\d)"),
    re.compile(r"(?<!\d)(?:\+?7|8)[\s\-(]*[79]\d{2}[\s\-)]*\d{3}[\s\-]*\d{2}[\s\-]*\d{2}(?!\d)"),  # Россия, Казахстан
    re.compile(r"(?<!\d)\+?996[\s\-()]*\d{3}[\s\-()]*\d{3}[\s\-]*\d{3}(?!\d)"),  # Кыргызстан
    # на OLX.uz номер часто пишут без +998: «90 123 45 67». Только с разделителями, чтобы не принять цену за номер
    re.compile(r"(?<![\d+])(?:9\d|33|88|77|50|20|55|71)[\s\-()]+\d{3}[\s\-]+\d{2}[\s\-]+\d{2}(?!\d)"),
)


# --- разбор текста ------------------------------------------------------
def parse_price(text: str, default_cur: str = "RUB") -> tuple[float | None, float | None, str]:
    """«5-12 млн сум» -> (5e6, 12e6, UZS). Одно число без «от» считается верхней границей."""
    low = text.lower()
    cur = default_cur
    # «сомони» проверяется раньше «сом», поэтому берём самое длинное совпадение
    named = [(len(m.group(0)), code) for code, rx in CURRENCIES if (m := re.search(rx, low))]
    if named:
        cur = max(named)[1]
    else:
        cur = next((c for c in sorted({s.currency for s in REGISTRY.values()}) if c.lower() in low), cur)
        cur = "GBP" if "£" in low else "JPY" if "円" in low or "¥" in low else cur
    found: list[tuple[float, float]] = []
    ends = 0
    for m in _NUM.finditer(low):
        raw = re.sub(r"[\s\u00a0]", "", m.group(1)).replace(",", ".")
        raw = raw.replace(".", "") if raw.count(".") > 1 else raw  # «5.000.000»
        if not m.group(2) and re.fullmatch(r"\d+\.\d{3}", raw):  # «12.000» это 12 тысяч
            raw = raw.replace(".", "")
        value, times = float(raw), _times(m.group(2))
        # «5 млн 500 тыс» это одна сумма, а не две
        if found and times > 1 and found[-1][1] > times and value * times < found[-1][1] and not low[ends:m.start()].strip(" .\u00a0"):
            found[-1] = (found[-1][0] + value * times / found[-1][1], found[-1][1])
        else:
            found.append((value, times))
        ends = m.end()
    if not found:
        raise ValueError("не вижу числа")
    if any(n * t > MAX_PRICE for n, t in found):
        raise ValueError("слишком большое число")
    # «5-12 млн», «5 млн - 12»: множитель относится к обоим числам. Полную сумму «500 000 - 1 млн» не трогаем
    shared = next((t for _, t in reversed(found[:2]) if t > 1), 1.0)
    if len(found) > 1 and found[0][1] == 1 < found[1][1] and found[0][0] > found[1][0]:
        shared = 1.0  # «от 10 до 5 млн»: десять миллионов тут никто не называл
    nums = [n * (t if t > 1 or n >= 1000 else shared) for n, t in found[:2]]
    if len(nums) == 2:
        return min(nums), max(nums), cur
    if not nums[0]:
        return None, None, cur
    return (nums[0], None, cur) if re.search(r"\b(от|from|over|min)\b", low) else (None, nums[0], cur)


def ago(seconds: float) -> str:
    """«40 с», «12 мин», «3 ч», «2 дн»: так читать /status проще, чем 7380 секунд."""
    sec = max(0, int(seconds))
    for size, unit in ((86400, "дн"), (3600, "ч"), (60, "мин")):
        if sec >= size:
            return f"{sec // size} {unit}"
    return f"{sec} с"


def phones(text: str) -> list[str]:
    """Телефоны, которые продавец сам написал в описании."""
    out: list[str] = []
    for rx in _PHONES:
        for m in rx.finditer(text or ""):
            digits = re.sub(r"\D", "", m.group(0))
            if len(digits) == 11 and digits[0] == "8":
                digits = "7" + digits[1:]
            if len(digits) == 9:  # узбекский номер без кода страны
                digits = "998" + digits
            if "+" + digits not in out:
                out.append("+" + digits)
    return out[:3]


_HANDLE = re.compile(r"(?<![\w@./])@([a-z][a-z0-9_]{4,31})(?![\w@]|\.\w)|(?<![\w.])(?:https?://)?t(?:elegram)?\.me/(?!joinchat|share|addstickers|\+)([a-z][a-z0-9_]{4,31})(?!\w)", re.I)
_OTHER_NET = re.compile(r"(?:инст\w*|insta\w*|\big|tik\s?tok|тик\s?ток|facebook|фейсбук|\bvk|\bвк)\W{0,4}$", re.I)


def handles(text: str) -> list[str]:
    """Telegram продавца из описания: на OLX.uz часто пишут «tg: @user» вместо телефона."""
    out: list[str] = []
    for m in _HANDLE.finditer(text or ""):
        name = m[1] or m[2]
        if m[1] and _OTHER_NET.search(text[max(0, m.start() - 20):m.start()]):
            continue  # «инстаграм @shop_uz» это не Telegram
        if name.lower() not in (h.lower() for h in out):
            out.append(name)
    return out[:2]


def sub_sources(sub: Any) -> list[str]:
    """Площадки подписки: «both» из первой версии либо ключи через запятую."""
    if sub["source"] == "both":
        return ["olx", "avito"]
    return [k for k in sub["source"].split(",") if k in REGISTRY]


def titles(keys: list[str]) -> str:
    return ", ".join(REGISTRY[k].title for k in keys)


def price_to(value: float, src: str, dst: str, fx: Fx) -> float:
    if src == dst:
        return value
    rub, unit = fx.to_rub(value, src), fx.to_rub(1, dst)
    if not rub or not unit:
        raise ValueError(f"нет курса {src} или {dst}")
    return rub / unit


def swap_of(sub: Any) -> str:
    """Что отдают взамен. Пусто у обычного слежения."""
    return (sub["swap"] or "") if "swap" in sub.keys() else ""  # noqa: SIM118 -- sqlite3.Row отдаёт значения


def swap_lines(item: Listing) -> list[str]:
    """Что продавец хочет взамен и кто доплачивает."""
    offer = swap.terms(item)
    out = [f"🔁 хочет: {cut(offer.wants, 90)}" if offer.wants else "🔁 готов меняться, рассмотрит варианты"]
    if offer.pay in SIDES:
        out.append(f"💵 {SIDES[offer.pay]}")
    return out


SIDES = {"you": "доплата с тебя", "them": "доплатит сам", "both": "доплата в любую сторону", "even": "без доплаты"}


def matches(sub: Any, item: Listing, fx: Fx) -> bool:
    # тот же отбор, что в сравнении цен: без «куплю», чехлов, других моделей и игр к приставке
    give = swap_of(sub)
    if give and not swap.suits(item, give):
        return False  # следим за обменом: продавец не меняется или хочет другое
    if give and swap.anyone(sub["query"], give):
        if compare.stopped(item.title, split_words(sub["stop"])) or not compare.for_sale(item.title.lower()):
            return False
    elif not compare.relevant(swap.offered(item.title) if give else item.title, sub["query"], split_words(sub["stop"]), year=compare.made(item)):
        return False
    elif not give and compare.trade_only(item.title, sub["query"]):
        return False  # «Обмен Nexia 3 на Cobalt»: не продают, а меняют
    if consoles.asked(sub["query"]) and (cost := fx.to_rub(item.price, item.currency)) \
            and not consoles.only([(item, cost)], sub["query"], compare.is_broken):
        return False  # «Elden Ring PS5»: игру от приставки отличает цена
    if sub["price_min"] or sub["price_max"]:
        rub = fx.to_rub(item.price, item.currency)
        if not rub:
            return False
        price = price_to(rub, "RUB", sub["price_cur"], fx)
        if price < (sub["price_min"] or 0) or price > (sub["price_max"] or float("inf")):
            return False
    if not fits(sub["city"], item):
        return False
    # часть площадок не сообщает состояние и тип продавца: неизвестное не отбрасываем
    kind = condition_kind(item.condition, item.title)
    if sub["condition"] and kind and kind != sub["condition"]:
        return False
    return not (sub["private_only"] and item.is_business)


# --- оформление ---------------------------------------------------------
def plain(text: str) -> str:
    """OLX отдаёт описание с <br /> и сущностями."""
    return html.unescape(re.sub(r"<[^>]+>", " ", text or ""))


def money(value: float | None, cur: str = "RUB") -> str:
    if not value or not math.isfinite(value):
        return "цена не указана"
    digits = 2 if value < 100 and round(value, 2) != round(value) else 0  # «1.99 $» это не 2 $
    return f"{value:,.{digits}f}".replace(",", " ") + f" {SIGNS.get(cur, cur)}"


def whole_words(text: str, limit: int = MAX_QUERY) -> str:
    """Начало длинного запроса, не обрывая слово посередине."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    head, _, _ = text[:limit + 1].rpartition(" ")
    return head or text[:limit]


def cut(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def button(text: str, data: str) -> dict[str, str]:
    return {"text": text, "callback_data": data}


def price_label(sub: Any) -> str:
    lo, hi, cur = sub["price_min"], sub["price_max"], sub["price_cur"]
    if lo and hi:
        return f"{money(lo, cur)} – {money(hi, cur)}"
    if lo:
        return f"от {money(lo, cur)}"
    return f"до {money(hi, cur)}" if hi else "любая"


TRUST = {"high": "оценка надёжная", "medium": "оценка примерная"}


def nice(value: float) -> float:
    """Цена для торга без хвоста: 4 213 700 станет 4 210 000."""
    step = 10 ** max(0, len(str(int(value))) - 3)
    return int(value // step * step)


def pace_line(pace: dict[str, Any]) -> str:
    return (f"⏱ уходят примерно за {pace['days']} дн." if "days" in pace else f"⏱ висят дольше {pace['over']} дн.")


def flip_line(deal: dict[str, Any], cash: Callable[[float | None], str]) -> str:
    where = f" в городе {deal['city']}" if deal["city"] else ""
    text = (f"💰 перепродать{where}: около {cash(deal['sell_rub'])}, "
            f"разница {cash(deal['profit_rub'])} (+{deal['margin'] * 100:.0f}%)")
    return text + ("\n⚠️ подозрительно дёшево, проверь перед покупкой" if deal["doubtful"] else "")


def sub_text(sub: Any) -> str:
    state = "🟢 работает" if sub["active"] else "⏸ на паузе"
    give = swap_of(sub)
    if give:  # обмену важно, что на что. Цену, состояние и продавца пишем, только если их задали
        lines = ["🔁 <b>Обмен</b> · " + state, f"отдаю: {html.escape(give)}",
                 "хочу: " + ("что угодно" if swap.anyone(sub["query"], give) else html.escape(sub["query"])),
                 f"площадки: {titles(sub_sources(sub)) or 'не выбраны'}", f"город: {html.escape(sub['city'] or 'любой')}"]
        if sub["price_min"] or sub["price_max"]:
            lines.append(f"цена: {price_label(sub)}")
        if sub["condition"]:
            lines.append(f"состояние: {CONDITIONS[sub['condition']]}")
        if sub["private_only"]:
            lines.append("продавец: только частники")
        if sub["stop"]:
            lines.append(f"стоп-слова: {html.escape(sub['stop'])}")
        return "\n".join(lines)
    lines = [f"<b>{html.escape(sub['query'])}</b> · {state}",
             f"площадки: {titles(sub_sources(sub)) or 'не выбраны'}",
             f"цена: {price_label(sub)}",
             *([f"🎯 охота: прибыль от {money(sub['gain'], sub['price_cur'])}"] if sub["gain"] else []),
             f"город: {html.escape(sub['city'] or 'любой')}",
             f"состояние: {CONDITIONS[sub['condition']]}",
             f"продавец: {'только частники' if sub['private_only'] else 'любой'}",
             f"стоп-слова: {html.escape(sub['stop'] or 'нет')}"]
    blind = [k for k in sub_sources(sub) if not REGISTRY[k].details]
    if blind and (sub["condition"] or sub["private_only"]):
        lines.append(f"<i>{titles(blind)}: состояние и тип продавца известны не всегда, "
                     "такие объявления тоже придут</i>")
    everywhere = [k for k in sub_sources(sub) if sub["city"] and not filters(sub["city"], k)]
    if everywhere:
        lines.append(f"<i>город не фильтруется: {titles(everywhere)}</i>")
    return "\n".join(lines)


def sub_keyboard(sub: Any) -> dict[str, Any]:
    def b(text: str, action: str) -> dict[str, str]:
        return button(text, f"s:{sub['id']}:{action}")
    return {"inline_keyboard": [
        [b("⏸ Пауза", "off") if sub["active"] else b("▶️ Запустить", "on")],
        [b("Запрос", "query"), b("Площадки", "source"), b("Цена", "price")],
        [b("🎯 Охота", "gain"), b("Город", "city"), b("Состояние", "condition")],
        [b("Частники", "private"), b("Стоп-слова", "stop")],
        [b("🗑 Удалить", "del")],
    ]}


def flag(country: str) -> str:
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in country)


def source_keyboard(sub: Any, country: str = "") -> dict[str, Any]:
    """Без страны: выбранные площадки и список стран. Со страной: её площадки."""
    def b(text: str, action: str) -> dict[str, str]:
        return button(text, f"s:{sub['id']}:{action}")
    chosen = sub_sources(sub)
    shown = of_country(country) if country else chosen
    keys = [b(("✅ " if k in chosen else "") + REGISTRY[k].title, f"src.{k}") for k in shown]
    rows = [keys[i:i + 2] for i in range(0, len(keys), 2)]
    if country:
        rows.append([b("‹ Все страны", "source")])
    else:
        flags = [b(f"{flag(c)} {c}", f"cc.{c}") for c in sorted({s.country for s in REGISTRY.values()})]
        rows += [flags[i:i + 5] for i in range(0, len(flags), 5)]
    return {"inline_keyboard": [*rows, [b("Готово", "show")]]}


def deal_keyboard(uid: str, status: str) -> dict[str, Any] | None:
    if status == "work":
        return {"inline_keyboard": [[button("🛒 Куплено", f"buy:{uid}"),
                                     button("✖️ Отказ", f"drop:{uid}")]]}
    if status == "bought":
        return {"inline_keyboard": [[button("💰 Продано", f"sell:{uid}"), button("➕ Вложил", f"extra:{uid}")]]}
    return None


# «$500», «500 долларов», «5 mln so'm»: знак валюты бывает впереди, слово длиннее и с апострофом
_AMOUNT = (rf"(?:[$€₽£]\s*)?\d[\d\s\u00a0.,]*(?:{_M})?\.?\s*(?:\d{{1,3}}\s*{_M}\.?\s*)?"
           r"(?:[уy]\.\s?[еe]\.?|[^\W\d_]{1,9}(?:['‘ʻ’][^\W\d_]{1,3})?|[$€₽₸₴֏£¥円])?\.?")  # «у.е.» это доллары
# «5 mln gacha», «5 000 000 gacha»: «до» по-узбекски стоит после суммы. Разряды только по три цифры,
# иначе в «iphone 13 5 mln gacha» номер модели прилип бы к сумме
_STRICT = r"(?:\d{1,3}(?:[.,]\d{3}){2,}|(?:\d{1,3}(?:[\s\u00a0]\d{3})+|\d+)(?:[.,]\d+)?)"
_GACHA = (rf"{_STRICT}\s*(?:{_M})?\.?\s*"
          r"(?:[^\W\d_]{1,9}(?:['‘ʻ’][^\W\d_]{1,3})?|[$€₽₸₴֏£¥円])?\.?\s*gacha")
# «15 pro max 256», «airpods max 300$»: тут max это модель, а не «не дороже»
_MAX = r"(?<!pro )(?<!про )(?<!xs )(?<!mi )(?<!airpods )max"
_PRICE_TAIL = re.compile(
    rf"[\s,;]+((?:до|от|не дороже|дешевле|under|below|up to|from|over|do|bis|{_MAX})\s*{_AMOUNT}"
    rf"(?:\s*(?:до|to|-|–)\s*{_AMOUNT})?|{_GACHA})\s*$", re.I)
# «iphone 13 40-60 тыс», «iphone 13 4.5 mln», «iphone 13 500$»: без «до», зато с множителем или валютой
_CUR = "(?:" + "|".join(rx for _, rx in CURRENCIES) + r")[^\W\d_]*(?:['‘ʻ’][^\W\d_]+)?\.?"
_ONE = rf"(?:[$€₽£]\s?)?{_STRICT}\s*(?:{_M})?\.?(?:\s*\d{{1,3}}\s*{_M}\.?)?\s*(?:{_CUR})?"
_BARE_PRICE = re.compile(rf"[\s,;]+({_ONE}(?:\s*[-–]\s*{_ONE})?)\s*$", re.I)
_ANY_UNIT = re.compile(rf"\d\s*{_M}|[$€₽₸₴֏£¥円]|\d\s*(?:{_CUR})", re.I)
# «камри от 2015 до 20000$»: год остаётся в запросе. Ровные 2000 это цена
_YEAR_TAIL = re.compile(r"\s+(?:от|from|с)\s+((?:19[89]\d|20[0-3]\d)(?<!00))(?:\s*(?:г\.?|года?))?"
                        r"(?=\s+(?:до|не дороже|дешевле|under|below|up to|to)\s|\s*$)", re.I)


_WORTH = rf"(?=[$€₽£]?\s?\d[\d\s\u00a0.,]*(?:{_M}|(?:{_CUR})(?!\w)|[$€₽₸₴֏£¥円]))"  # дальше сумма с единицей
_ABOUT = re.compile(rf"(?<!\w)(?:в\s+районе|около|примерно|где-то|порядка|приблизительно|around|about|approx\w*|for|максимум|макс\.?|бюджет|budget"
                    rf"|не\s+(?:более|больше)|no\s+more\s+than|less\s+than|~|≈)\s*:?\s*(?:(?:до|up\s+to|to)\s+)?{_WORTH}", re.I)
_TO = re.compile(rf"(?<!\w)to\s+{_WORTH}", re.I)
_AFTER = re.compile(rf"(?<!\S)((?:до\s+)?)({_ONE})\s+(?:max|maximum|максимум|макс\.?|примерно|atrofida)(?=\s|$)", re.I)
_TWICE = re.compile(rf"(?<!\w)до\s+{_ONE}\s+(?=до\s+\d)", re.I)
_INNER = re.compile(rf"(?<![^\s,;])((?:до|от|не\s+дороже|дешевле|under|below|up\s+to|from|over)\s*)?({_ONE}(?:\s*(?:(?(1)(?:до|to)|(?!))|[-–])\s*{_ONE})?)(?=[\s,;]|$)", re.I)


def _after(m: re.Match[str]) -> str:
    """«iphone 13 5 mln max»: 13 это модель, предел только 5 mln."""
    skip = 0 if m[1] else _model_number(m.string[:m.start(2)], m[2])
    price = m[2][skip:].strip()
    return f"{m[2][:skip]} до {price}".strip() if _ANY_UNIT.search(price) else m[0]


def _price_words(text: str) -> str:
    """«около 4 млн», «бюджет 4 млн», «~4 млн», «5 mln max»: всё это «до»."""
    text = re.sub(r"(?<=\d)\s?m(?=\s*(?:sum|so['‘ʻ’]?m|uzs|сум)(?!\w))", " mln", text, flags=re.I)
    text = _AFTER.sub(_after, _ABOUT.sub("до ", text))
    if not re.search(r"(?<!\w)(?:from|от|over)(?!\w)", text, re.I):
        text = _TO.sub("до ", text)
    return _TWICE.sub("", text)


def _hoist_price(text: str) -> str:
    """Цена из начала или середины в конец: «до 5 млн iphone 13» -> «iphone 13 до 5 млн». Только с единицей, иначе это модель."""
    for m in _INNER.finditer(text):
        start = m.start()
        if not m[1] and (skip := _model_number(text[:start], m[2])):
            start += skip
        phrase = text[start:m.end()].strip()
        alone = re.fullmatch(r"(\d+)\s*[кk]", phrase, re.I)
        if not _ANY_UNIT.search(phrase) or (alone and int(alone[1]) < 20):
            continue
        rest = f"{text[:start].strip(' ,;')} {text[m.end():].strip(' ,;')}".strip()
        if norm_text(rest):
            return f"{rest} {phrase if m[1] else 'до ' + phrase}"  # без «до» сумма прилипла бы к «128» перед ней
    return text


def _model_number(before: str, tail: str) -> int:
    """Длина номера модели, прилипшего к сумме: «iphone 13 500$». 0: не прилип."""
    first = tail.split()[0]
    if len(first) <= 2 and not compare.match.generation(before) and compare.match.generation(f"{before} {first}"):
        return len(first)  # номер модели: 13, 7, 23, не 500
    return 0


def _bare_price(text: str) -> re.Match[str] | None:
    """Сумма без «до»: только с множителем или валютой, иначе это модель, память или год."""
    m = _BARE_PRICE.search(text)
    if m and (skip := _model_number(text[:m.start()], m[1])):
        m = _BARE_PRICE.search(text, m.start(1) + skip)
    if not m or not _ANY_UNIT.search(m[1]):
        return None
    lone = re.fullmatch(r"(\d+)\s*[кk]", m[1].strip(), re.I)
    return None if lone and int(lone[1]) < 20 else m  # «монитор 4k», «imac 5k» это не цена


def price_left(query: str) -> str:
    """Похожее на цену, которое разобрать не вышло: о нём говорим, а не отдаём пустую выдачу молча."""
    m = re.search(rf"(?<!\w)(?:до|от|не дороже|дешевле|under|below|up to)\s*[$€₽£]?\s*\d.*|\d[\d\s.,]*(?:{_M}|(?:{_CUR})(?!\w)).*", query, re.I)
    return "" if not m or compare.split_years(query)[0] != query or re.fullmatch(r"\d{1,2}\s*[кk]", m[0].strip(), re.I) else m[0].strip()


def split_price(text: str, default_cur: str = "RUB") -> tuple[str, tuple[float | None, float | None, str] | None]:
    """«iphone 13 до 5 млн сум» -> («iphone 13», (None, 5e6, UZS)).

    Цену в конце запроса люди пишут часто, а в названиях объявлений её нет: без разбора
    такое слежение не нашло бы ничего. Число без «до/от» в конце (модель, год) не трогаем.
    """
    year = _YEAR_TAIL.search(text)
    if year and norm_text(text[:year.start()]):
        rest, price = split_price(text[:year.start()] + text[year.end():], default_cur)
        return (f"{rest} от {year[1]}", price) if price else (text, None)
    m = _PRICE_TAIL.search(text)
    # «iphone 13 500$ gacha»: «13» это модель, а не разряд суммы «13 500»
    if m and m.group(1).lower().endswith("gacha") and (skip := _model_number(text[:m.start()], m[1])):
        m = _PRICE_TAIL.search(text, m.start(1) + skip)
    m = m or _bare_price(text)
    if not m or not norm_text(text[:m.start()]):
        return text, None
    tail = m.group(1)
    words = re.findall(r"[^\W\d_]+(?:['‘ʻ’][^\W\d_]+)?", tail.lower())
    known = {"до", "от", "не", "дороже", "дешевле", "under", "below", "up", "to", "from", "over",
             "do", "bis", "max", "gacha", "у", "е", "y", "e"}
    if any(w not in known and _times(w) == 1 and not any(re.fullmatch(rx, w) or re.match(rx, w) for _, rx in CURRENCIES) for w in words):
        return text, None  # «от 2010 camry»: дальше идут слова, это не цена
    try:
        lo, hi, cur = parse_price(tail, default_cur)
    except ValueError:
        return text, None
    low = tail.lower()
    unit = (re.search(rf"\d\s*{_M}|[$€₽₸₴֏£¥円]", low)
            or any(re.search(rx, low) for _, rx in CURRENCIES))
    if not unit and not all(v is None or (v >= 1000 and not 1990 <= v <= 2035) for v in (lo, hi)):
        return text, None  # «до 5», «from 2023»: без валюты и множителя это скорее модель или год
    # «до 0 сум» это «без ограничения»: слова убираем, условия нет
    return text[:m.start()].strip(" ,;"), (lo, hi, cur) if lo or hi else None


# «/new iphone 13 б/у»: состояние в запросе это фильтр, а не слово, которое должно быть в названии
# английское «new» не берём: «New Balance», «New 3DS» это названия
_COND_WORD = re.compile(r"(?<!\w)(?:(?<!как )(новый|новая|новое|новые|yangi|янги|запечатанный)"
                        r"|(used|б/у|бу|б\.у\.?|ishlatilgan|ишлатилган))(?![\w/])", re.I)


def split_condition(text: str) -> tuple[str, str]:
    """«iphone 13 б/у» -> («iphone 13», «used»). Слова состояния вырезаются, если без них запрос не пустой."""
    found = {"new" if m[1] else "used" for m in _COND_WORD.finditer(text)}
    rest = re.sub(r"\s{2,}", " ", _COND_WORD.sub(" ", text)).strip(" ,")
    if not found or not norm_text(rest):
        return text, ""
    if len(found) > 1:  # «б/у новый», «новый или б/у»: подходит любое
        return re.sub(r"\s+(?:и|или|or|and)$", "", rest), ""
    return rest, found.pop()


def split_city(text: str) -> tuple[str, str]:
    """«iphone 13 самарканд», «iphone 13 в Ташкенте» -> («iphone 13», город): город в конце запроса это фильтр."""
    rest, place = tail_city(text)
    if not place or not norm_text(rest):
        return text, ""
    shorter, again = tail_city(rest)  # «ташкент чиланзар»: город и его район
    return (shorter if again and canon(again) == canon(place) and norm_text(shorter) else rest), place


# «хочу купить айфон 13 срочно»: в названиях объявлений этого нет, а в чат так и пишут
_TALK = re.compile(r"(?<![\w-])(?:привет|здравствуйте|пожалуйста|хочу|хотел\w*|купить|куплю|ищу|нужен|нужна|нужно|нужны|найди|найти|недорог\w*|подешевле"
                   r"|д[её]шево|срочно|не\s*дорого|в\s+(?:очень\s+)?(?:хорошем|отличном|идеальном|нормальном)\s+состоянии|в\s+наличии|arzon|kerak|sotiladi|sotaman|сотилади|сотаман)(?![\w-])", re.I)


def split_talk(text: str) -> str:
    """Запрос без служебных слов. Если кроме них ничего нет, остаётся как был."""
    rest = " ".join(_TALK.sub(" ", text).split()).strip(" ,")
    return rest if norm_text(rest) else text


_COUNT = {"полутора": 1.5, "одного": 1, "двух": 2, "трех": 3, "четырех": 4, "пяти": 5, "шести": 6, "семи": 7, "восьми": 8, "девяти": 9, "десяти": 10, "двенадцати": 12,
          "пятнадцати": 15, "двадцати": 20, "тридцати": 30, "сорока": 40, "пятидесяти": 50, "шестидесяти": 60, "семидесяти": 70, "восьмидесяти": 80, "девяноста": 90, "ста": 100,
          "двухсот": 200, "трехсот": 300, "четырехсот": 400, "пятисот": 500, "шестисот": 600, "семисот": 700, "восьмисот": 800, "девятисот": 900,
          "один": 1, "два": 2, "три": 3, "четыре": 4, "пять": 5, "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10, "пятьдесят": 50, "сто": 100, "двести": 200, "триста": 300, "пятьсот": 500}
_COUNT_RX = "|".join(sorted((w.replace("е", "[её]") for w in _COUNT), key=len, reverse=True))
_SPOKEN = re.compile(rf"(?<!\w)({_COUNT_RX})(?=\s+(?:до\s+(?:{_COUNT_RX})\s+)?(?:миллион|млн|тысяч|тыс|лям))", re.I)
_MIXED_SUM = re.compile(r"(\d+)\s*(?:млн|mln|миллион\w*)(?:(\d{3})(?!\d)(?:\s*(?:тыс\w*|ming))?|\s+(\d{3})\s*(?:тыс\w*|ming))", re.I)  # «до 5 млн 128»: 128 это память


def _tidy_price(text: str) -> str:
    """Одно написание цены: «100 т.р.» и «100тыс.р» -> «100 тыс руб», «narxi 5 mlngacha» -> «5 mln gacha»."""
    text = _SPOKEN.sub(lambda m: f"{_COUNT[m[1].lower().replace('ё', 'е')]:g}", text)  # «до пяти миллионов»
    text = re.sub(r"(?<!\w)(?:до\s+)?полмиллиона(?!\w)", "до 500 тыс", text, flags=re.I)
    text = _MIXED_SUM.sub(lambda m: f"{int(m[1]) * 1000 + int(m[2] or m[3])} тыс", text)  # «4млн500»
    text = re.sub(r"(?<=\d)\s*т(?:ыс)?\.?\s?р\.?(?=$|[\s,;–-])", " тыс руб", text, flags=re.I)
    text = re.sub(r"(долл\w*)\s+сша(?!\w)", r"\1", text, flags=re.I)
    text = re.sub(r"(?<=[a-z\d$])(?<!\s)gacha(?!\w)", " gacha", text, flags=re.I)
    text = re.sub(rf"(?<!\w)за\s+(?=[$€₽£]?\d[\d\s.,]*(?:{_M}|(?:{_CUR})))", "до ", text, flags=re.I)  # «128 за 400$» иначе читается как 128 400
    return re.sub(r"(?<!\w)(?:narxi|narx|цена|ценой|стоимость|за)\s+(?=(?:до\s+|от\s+)?\d)", "", text, flags=re.I)


def split_filters(text: str, default_cur: str = "RUB", city: bool = True
                  ) -> tuple[str, tuple[float | None, float | None, str] | None, str, str]:
    """Запрос -> (название, цена, состояние, город) при любом порядке слов в конце.

    Цена и город узнаются только последними, поэтому сначала убираем состояние, а потом
    снимаем их с конца по очереди: «iphone 13 до 5 млн сум ташкент б/у».
    """
    query, condition = split_condition(split_talk(_price_words(_tidy_price(asking.tidy(asking.split_minus(text)[0])))))
    price, place = None, ""
    for turn in range(4):  # город за ценой либо цена за городом
        if turn == 2:  # в конце больше ничего нет: ищем в начале и в середине
            query = query if price else _hoist_price(query)
            if city and not place:
                rest, place = inner_city(query)
                query = rest if place and norm_text(rest) else query
        if city and not place:
            query, place = split_city(query)
        if not price:
            query, price = split_price(query, default_cur)
        query = _LOOSE.sub("", query)
    return query, price, condition, place


_GAIN = re.compile(rf"(?<!\w)(?:с\s+)?(?:прибыл\w+|навар\w*|profit|gain|foyda\w*)\s*(?:от|from|over)?\s*((?:[$€₽£]\s?)?\d[\d\s\u00a0.,]*(?:{_M})?\.?\s*(?:{_CUR})?)", re.I)


def split_gain(text: str, default_cur: str) -> tuple[str, str]:
    """«iphone 13 прибыль 500 тыс» -> («iphone 13», «500 тыс»)."""
    m = _GAIN.search(text)
    rest = " ".join(f"{text[:m.start()]} {text[m.end():]}".split()) if m else text
    return (rest, m[1].strip()) if m and norm_text(rest) else (text, "")


_LOOSE = re.compile(r"[\s,]+(?:и|или|and|or)$", re.I)  # «до 5 млн и б/у»: союз остался от убранного условия


def nothing_asked(text: str, city: bool = True) -> bool:
    """«до 5 млн», «б/у», «ташкент», «13»: одни условия, а что искать, не сказано."""
    word = "товар"
    query = split_filters(f"{word} {text}", city=city)[0]
    return query.casefold() == word or bool(re.fullmatch(r"\d{1,2}", text.strip()))


def memory_name(size: str) -> str:
    """«128g» -> «128 ГБ»."""
    return size.replace("g", " ГБ").replace("t", " ТБ").replace("m", " МБ")


def compare_text(data: dict[str, Any], cash: Callable[[float | None], str] = money) -> str:
    rows = sorted((m for m in data["markets"] if m["count"]), key=lambda m: m["median_rub"])
    mixed = bool(data.get("mixed"))
    lines = [f"<b>{html.escape(data['query'])}</b>, обычная цена и сколько объявлений"]
    lines += [f"{m['title']}: {cash(m['median_rub'])}, от {cash(m['min_rub'])} ({m['count']})" for m in rows]
    failed = [m["title"] for m in data["markets"] if m["error"]]
    norate = [f"{m['title']} ({m['no_rate']})" for m in data["markets"] if m.get("unpriced")]
    empty = [m["title"] for m in data["markets"] if not m["count"] and not m["error"] and not m.get("unpriced")]
    if mixed and rows:
        lines.append("<i>Это средняя цена по разным моделям. Напиши модель, и посчитаю точно</i>")
    if span := data.get("years"):
        lines.append(f"<i>Тут машины {span[0]}-{span[1]} годов вместе. Допиши год, и посчитаю точнее</i>")
    if norate:
        lines.append(f"нет курса валюты, цены не пересчитать: {', '.join(norate)}")
    if empty:
        lines.append(f"не нашлось: {', '.join(empty)}")
    if failed:
        lines.append(f"не ответили: {', '.join(failed)}")
    good = [] if mixed else [x for x in data["links"] if x["deal"]["profit_rub"] > 0][:3]
    if good:
        lines.append("\n<b>Где выгодно</b>")
    for x in good:
        d = x["deal"]
        way = html.escape(d["route"]) if d["route"] else "маршрут не задан, доставка примерная"
        what = ", ".join(w for w in (memory_name(x.get("memory", "")), "новые" if x.get("new") else "") if w)
        lines.append(f"{REGISTRY[x['buy']].title} → {REGISTRY[x['sell']].title}{f' ({what})' if what else ''}: "
                     f"{cash(d['profit_rub'])} ({d['margin'] * 100:.0f}%), {way}"
                     + (". Слишком выгодно: проверь, что это один и тот же товар" if x.get("doubtful") else ""))
    if good:
        lines.append("<i>Это цены из объявлений, продают обычно дешевле</i>")
    return "\n".join(lines)


def split_text(text: str, limit: int = MAX_TEXT) -> list[str]:
    """Режет текст по строкам на части не длиннее limit. Строку длиннее limit режет по словам."""
    parts: list[str] = []
    cur = ""
    for line in text.split("\n"):
        while len(line) > limit:  # одна огромная строка: теги в таких строках не встречаются
            cut_at = line.rfind(" ", 0, limit)
            cut_at = cut_at if cut_at > 0 else limit
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(line[:cut_at])
            line = line[cut_at:].lstrip()
        if cur and len(cur) + 1 + len(line) > limit:
            parts.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    if cur or not parts:
        parts.append(cur)
    return parts


# --- транспорт ----------------------------------------------------------
class Telegram:
    """Токен входит в URL, поэтому тексты исключений наружу не отдаём."""

    def __init__(self, token: str) -> None:
        self._token = token

    def call(self, method: str, payload: dict[str, Any] | None = None,
             timeout: float = 20) -> dict[str, Any]:
        for _ in range(2):
            try:
                res = requests.post(API.format(token=self._token, method=method),
                                    json=payload or {}, timeout=timeout).json()
            except (requests.RequestException, ValueError) as exc:
                return {"ok": False, "error_code": 0, "description": type(exc).__name__}
            wait = (res.get("parameters") or {}).get("retry_after")
            if res.get("ok") or not wait:
                return res
            time.sleep(min(float(wait), 60))
        return res


class Bot:
    def __init__(self, cfg: Config, db: Db, fetcher: Fetcher, fx: Fx, tg: Any,
                 chats: set[str]) -> None:
        self.cfg, self.db, self.fetcher, self.fx, self.tg = cfg, db, fetcher, fx, tg
        self.chats = chats
        self.relay = Relay(cfg)
        other = max(60.0, float(cfg.bot.get("other_interval") or 120))
        self.intervals = dict.fromkeys(REGISTRY, other)
        self.intervals["olx"] = max(5.0, float(cfg.bot.get("olx_interval") or 60))
        self.intervals["avito"] = max(5.0, float(cfg.bot.get("avito_interval") or 180))
        self.hot: set[str] = set()  # по площадке только что шли новые: следующий обход раньше
        self.cfg_mtime = self.config_mtime()
        self.last_ok: dict[str, float] = {}
        self.last_error: dict[str, str] = {}
        self.comparing = threading.Lock()
        self.pending: dict[str, tuple[str, str]] = {}  # чат -> (что ждём, для чего)
        self._send_lock = threading.Lock()
        self._send_at: dict[str, float] = {}  # чат -> когда можно слать следующую карточку
        self.send_gap = SEND_GAP
        self.me = ""

    def config_mtime(self) -> float:
        try:
            return self.cfg.path.stat().st_mtime
        except OSError:
            return 0.0

    def reload_config(self) -> None:
        """Настройки, сохранённые в веб-радаре, действуют без перезапуска бота."""
        mtime = self.config_mtime()
        if mtime == self.cfg_mtime:
            return
        self.cfg_mtime = mtime
        cfg = load(self.cfg.path)
        old, self.cfg, self.fetcher, self.relay = self.cfg, cfg, Fetcher(cfg), Relay(cfg)
        if old.lang != cfg.lang:
            self.show_commands()

    def call(self, method: str, payload: dict[str, Any], **kw: Any) -> dict[str, Any]:
        return self.tg.call(method, english_payload(payload) if self.cfg.lang == "en" else payload, **kw)

    def default_cur(self, keys: list[str]) -> str:
        """Валюта цены, написанной без валюты: одной площадки или страны пользователя."""
        return REGISTRY[keys[0]].currency if len(keys) == 1 and not self.cfg.cur else self.home_cur()

    def sub_cur(self, sub: Any) -> str:
        """Валюта подписки: в какой назвали цену или прибыль, в той и продолжаем."""
        return sub["price_cur"] if sub["price_min"] or sub["price_max"] or sub["gain"] else self.default_cur(sub_sources(sub))

    def home_cur(self) -> str:
        if self.cfg.cur:  # выбрана на странице: «Цены в»
            return self.cfg.cur
        keys = of_country(self.cfg.home or zone.country())  # страницу ещё не открывали: страна по часам компьютера
        return REGISTRY[keys[0]].currency if keys else "RUB"

    def cash(self, rub: float | None) -> str:
        """Рубли расчётов в валюте показа: выбранной или своей страны."""
        cur = self.home_cur()
        unit = self.fx.to_rub(1, cur)
        return money(rub / unit, cur) if rub and unit else money(rub)

    def diff(self, rub: float) -> str:
        return ("-" if rub < 0 else "+") + self.cash(abs(rub)) if rub else "0"

    def show_commands(self) -> None:
        self.call("setMyCommands", {"commands": [{"command": c, "description": d} for c, d in COMMANDS]})

    def say(self, chat: str, text: str, keyboard: dict | None = None) -> dict[str, Any]:
        # Telegram не берёт сообщение длиннее 4096 знаков: длинный /status при ошибках на многих
        # площадках не приходил вовсе. Режем по строкам, кнопки у последней части.
        parts = split_text(text)
        res: dict[str, Any] = {}
        for i, part in enumerate(parts):
            payload: dict[str, Any] = {"chat_id": chat, "text": part, "parse_mode": "HTML",
                                       "link_preview_options": {"is_disabled": True}}
            if keyboard and i == len(parts) - 1:
                payload["reply_markup"] = keyboard
            res = self.call("sendMessage", payload)
            if not res.get("ok"):
                break
        return res

    def ask(self, chat: str, field: str, target: str, text: str) -> None:
        self.pending[chat] = (field, target)
        self.say(chat, text, {"force_reply": True})

    def sub(self, chat: str, sub_id: str) -> sqlite3.Row | None:
        return self.db.conn.execute("SELECT * FROM subs WHERE id=? AND chat_id=?",
                                    (sub_id, chat)).fetchone()

    # --- обход площадок -------------------------------------------------
    def fetch(self, sub: Any, source: str) -> list[Listing]:
        cur = REGISTRY[source].currency
        lo, hi = (price_to(v, sub["price_cur"], cur, self.fx) if v else None
                  for v in ((None, None) if sub["gain"] else (sub["price_min"], sub["price_max"])))  # охоте нужен весь рынок
        twins, give = self.twins(sub, source), swap_of(sub)
        channel = self.cfg.avito_channel
        if channel == "auto" and not self.cfg.proxies:
            channel = "relay"  # без прокси прямой путь только тратит время на отказы
        found: dict[str, Listing] = {}
        for text in swap.watch_texts(sub["query"], give, source) if give else [sub["query"]]:  # «обмен iPhone 13» и «obmen iPhone 13»
            search = simple_search(source, text, PAGE, lo, hi, city_id(sub["city"], source), latin(sub["city"]))
            search.swap = bool(give)
            if not any(s["gain"] for s in twins):  # охоте нужен весь рынок, обычной подписке — только новые
                search.known = lambda item: self._known(item, twins)
                search.stop_after = STOP_AFTER_SEEN
            try:
                for item in fetch_source(source, self.fetcher, search, self.relay, channel):
                    found.setdefault(item.uid, item)
            except RuntimeError as exc:
                if "пустой ответ" not in str(exc):  # по редкому запросу объявлений может не быть
                    raise
        items = list(found.values())
        at = time.time()
        for item in items:
            item.raw = {**(item.raw or {}), "_at": at}
        with contextlib.suppress(sqlite3.Error):  # статистика не важнее самих находок
            life.sweep(self.db, source, f"bot|{self.query_key(sub, source)}", items)
        return [i for i in items if not (i.raw or {}).get("reserved")]

    def query_key(self, sub: Any, source: str) -> tuple:
        """Подписки с одинаковым ключом делят один запрос к площадке."""
        limits = (None, None, "") if sub["gain"] else (sub["price_min"], sub["price_max"], sub["price_cur"])
        return (norm_text(sub["query"]), *limits, city_id(sub["city"], source), latin(sub["city"]), *(("swap",) if swap_of(sub) else ()))

    def twins(self, sub: Any, source: str) -> list[Any]:
        key = self.query_key(sub, source)
        rows = self.db.conn.execute("SELECT * FROM subs WHERE active=1 AND id<>?", (sub["id"],)).fetchall()
        return [sub, *(s for s in rows if s["chat_id"] in self.chats and source in sub_sources(s) and self.query_key(s, source) == key)]

    def _known(self, item: Listing, subs: list[Any]) -> bool:
        """Объявление уже видели все подписки этого запроса. База не годится: туда пишет и поиск на странице."""
        return all(self.db.conn.execute("SELECT 1 FROM sub_seen WHERE sub_id=? AND uid=?", (s["id"], item.uid)).fetchone()
                   for s in subs)

    def tick(self, source: str) -> int:
        """Один обход площадки по всем активным подпискам."""
        sent = 0
        cache: dict[tuple, list[Listing] | None] = {}
        for sub in self.db.conn.execute("SELECT * FROM subs WHERE active=1").fetchall():
            if source not in sub_sources(sub) or sub["chat_id"] not in self.chats:
                continue
            key = self.query_key(sub, source)
            if key not in cache:
                try:
                    cache[key] = self.fetch(sub, source)
                    sites.note(self.db, source, len(cache[key] or []))
                except Exception as exc:  # тот же запрос второй подписки повторно не дёргаем
                    sites.note(self.db, source, 0, str(exc) or type(exc).__name__)
                    self.last_error[source] = str(exc)[:200]
                    cache[key] = None
            if cache[key] is None:
                continue
            self.last_ok[source] = time.time()
            self.last_error.pop(source, None)
            sent += self.process(sub, source, cache[key])
        return sent

    def process(self, sub: Any, source: str, items: list[Listing]) -> int:
        primed = source in sub["primed"].split(",")
        rows = self.db.conn.execute("SELECT uid, price, cur FROM sub_seen WHERE sub_id=?", (sub["id"],)).fetchall()
        seen, seen_cur = {r["uid"]: r["price"] for r in rows}, {r["uid"]: r["cur"] for r in rows}
        hidden = {r["key"] for r in self.db.conn.execute(
            "SELECT key FROM hidden WHERE chat_id IN (?,?)", (sub["chat_id"], FROM_PAGE))}
        sent, stuck = 0, False
        live = {item.uid for item in items}
        deals: dict[str, dict[str, Any]] = {}
        if sub["gain"]:
            # неподходящие не помечаем: рынок сдвинется, и объявление ещё может подойти
            deals = hunt.fitting(self.cfg, self.db, self.fx, source, items, sub["query"], split_words(sub["stop"]),
                                 price_to(sub["gain"], sub["price_cur"], "RUB", self.fx), lambda x: matches(sub, x, self.fx))
            found = {item.uid: item for item in items}
            items = [found[uid] for uid in reversed(deals)]  # ниже обход с конца: выгодные уйдут первыми
        for item in reversed(items):  # от старых к новым
            old = seen.get(item.uid)
            price = item.price or 0
            was = seen_cur.get(item.uid) or item.currency
            if moved := bool(old and was != item.currency):  # продавец сменил валюту: сравниваем деньги, а не числа
                try:
                    old = price_to(old, was, item.currency, self.fx)
                except ValueError:
                    old = None
            if item.uid not in seen:
                ts = published_ts(item.published_at)
                notify = bool(sub["gain"]) or (primed and (ts is None or ts + published_slack(item.published_at) >= sub["started"]))
            else:
                notify = bool(old and price and price <= old * DROP)
                if not notify and price <= (old or 0) and not moved:
                    continue  # мелкие колебания копим, иначе плавное снижение не заметим
            seen[item.uid] = price
            notify = (notify and f"uid:{item.uid}" not in hidden and seller_key(item) not in hidden
                      and matches(sub, item, self.fx) and not self.already_sent(sub, item)
                      and not (old is None and self.reposted(sub, item, live)))
            if notify:
                if sent >= MAX_PER_TICK or stuck:
                    continue
                if not self.send_listing(sub, item, old, items, deals.get(item.uid)):
                    # нет связи или бот заблокирован в чате: остальные карточки не шлём,
                    # иначе каждая ждёт свой таймаут; не помечаем, повторим следующим обходом
                    stuck = True
                    continue
                sent += 1
            self.mark(sub["id"], item, notify)
        if not primed:
            self.db.execute("UPDATE subs SET primed=primed || ? WHERE id=? AND started=?",
                            (source + ",", sub["id"], sub["started"]))
        return sent

    def already_sent(self, sub: Any, item: Listing) -> bool:
        """Одно объявление по двум подпискам чата приходит один раз."""
        return self.db.conn.execute(
            "SELECT 1 FROM sub_seen x JOIN subs s ON s.id=x.sub_id"
            " WHERE s.chat_id=? AND x.uid=? AND x.sent=1 AND x.price<=? AND COALESCE(x.cur, ?)=?",
            (sub["chat_id"], item.uid, item.price or 0, item.currency, item.currency)).fetchone() is not None

    def reposted(self, sub: Any, item: Listing, live: set[str]) -> bool:
        """Продавец снял объявление и выложил заново по той же цене: это не новое.

        Прежнее должно пропасть из выдачи: магазин с десятью одинаковыми телефонами сразу это не повтор.
        Фото важнее продавца: перезалив ловим и с другого аккаунта, и с другой ценой.
        """
        if photo := dup.stamp(item):
            rows = self.db.conn.execute(
                "SELECT s.uid FROM sub_seen s JOIN listings l ON l.uid=s.uid"
                " WHERE s.sub_id=? AND l.photo=? AND s.uid<>? AND s.sent=1", (sub["id"], photo, item.uid)).fetchall()
            if any(r["uid"] not in live for r in rows):
                return True
        key = seller_key(item)
        if not key:
            return False
        rows = self.db.conn.execute(
            "SELECT uid FROM sub_seen WHERE sub_id=? AND seller_key=? AND price=? AND uid<>? AND sent=1",
            (sub["id"], key, item.price or 0, item.uid)).fetchall()
        return any(r["uid"] not in live for r in rows)

    def mark(self, sub_id: int, item: Listing, sent: bool) -> None:
        self.db.execute(
            "INSERT INTO sub_seen (sub_id, uid, price, sent, seller_key, cur) VALUES (?,?,?,?,?,?)"
            " ON CONFLICT(sub_id, uid) DO UPDATE SET price=excluded.price, cur=excluded.cur,"
            " sent=MAX(sent, excluded.sent)",
            (sub_id, item.uid, item.price or 0, int(sent), seller_key(item), item.currency))

    def seller_text(self, chat: str, title: str, source: str = "", price: str = "", ask: str = "", city: str = "") -> str:
        abroad = self.cfg.lang == "en" or source in world.SITES
        tpl = self.db.get_meta(f"bot_text:{chat}") or (DEFAULT_TEXT_EN if abroad else DEFAULT_TEXT)
        text = tpl
        for name, value in (("{price}", ask), ("{city}", city), ("{title}", cut(title, 80))):
            text = text.replace(name, value)
        tail = "" if not price else f" Would you take {price}?" if abroad else f" Отдадите за {price}?"  # охота: сразу предлагаем свою цену
        return " ".join(text.split(" "))[:COPY_LIMIT - len(tail)] + tail

    def swap_text(self, give: str, item: Listing) -> str:
        title = cut(item.title, 80)
        form = swap.letter(REGISTRY[item.source].country) or (swap.LETTERS["EN"] if self.cfg.lang == "en" else ())
        if form:  # на языке страны продавца
            return f"{form[0].format(theirs=title, mine=give)} {form[4]}"[:COPY_LIMIT]
        return f"Здравствуйте! Интересует обмен: мой {give} на ваш {title}. Пришлю фото, всё расскажу."[:COPY_LIMIT]

    def swap_deal(self, give: str, item: Listing) -> list[str]:
        """Сколько вещь стоит обычно и кто кому доплатит: то же, что на странице."""
        deal = swap.quote(self.db, self.fx, item, give)
        out = [f"📊 обычно стоит около {self.cash(deal['value_rub'])}"] if deal["known"] else []
        if deal["kind"] == "unknown":
            return out
        about = "" if deal["named"] else "около "
        return [*out, "⚖️ выходит поровну" if deal["kind"] == "even" else
                f"⚖️ {'доплатишь' if deal['kind'] == 'pay' else 'тебе доплатят'} {about}{self.cash(abs(deal['pay_rub']))}"]

    def pace(self, chat: str) -> None:
        """Карточки из параллельных обходов идут в чат по одной в секунду, без ответа 429."""
        with self._send_lock:
            now = time.monotonic()
            slot = max(now, self._send_at.get(chat, 0.0))
            self._send_at[chat] = slot + self.send_gap
        if slot > now:
            time.sleep(slot - now)

    def flip_text(self, sub: Any, item: Listing, rub: float | None, items: list[Listing]) -> str:
        """Сколько останется, если продать здесь же. Цены берём из этого же обхода."""
        if not rub or REGISTRY[item.source].retail:  # в сетевой магазин свою вещь не продать
            return ""
        stop = [w.strip() for w in (sub["stop"] or "").split(",") if w.strip()]
        market = [(x, price) for x in items
                  if (price := self.fx.to_rub(x.price, x.currency)) and compare.relevant(x.title, sub["query"], stop)]
        exact = ((lambda t: match.variant(t) == match.variant(sub["query"]))
                 if match.generation(sub["query"]) else None)
        market = consoles.only(market, sub["query"])
        pool = flip.sound(market if match.generation(sub["query"]) else flip.same_model(market, item.title))
        deal = flip.estimate(item, rub, compare.drop_outliers(pool, exact), self.cfg.econ or {})
        if not deal or deal["profit_rub"] <= 0 or deal["margin"] < flip.MIN_MARGIN:
            return ""
        # при фильтре по цене рынок виден частично: цифра остаётся, но помечена как прикидка
        return ("≈ " if sub["price_min"] or sub["price_max"] else "") + flip_line(deal, self.cash)

    def send_listing(self, sub: Any, item: Listing, old_price: float | None,
                     items: list[Listing] | None = None, deal: dict[str, Any] | None = None) -> bool:
        chat = sub["chat_id"]
        rub = self.fx.to_rub(item.price, item.currency)
        self.db.upsert_listing(item.to_row(), norm_text(item.title), rub)
        got_at = (item.raw or {}).get("_at")
        if isinstance(got_at, (int, float)):
            # секунды от выдачи площадки до пуша: главная метрика скорости
            self.db.set_meta(f"latency:{item.source}", f"{max(0.0, time.time() - got_at):.1f}")
        give = swap_of(sub)
        price = money(item.price, item.currency)
        if item.currency != self.home_cur() and rub:
            price += f" (≈ {self.cash(rub)})"
        lines = [f"{'📉 Цена снижена' if old_price else '🎯 Охота' if deal else '🔁 Обмен' if give else '🆕'} · {REGISTRY[item.source].title} · "
                 f"{html.escape(cut(sub['query'], 60))}",
                 f"<b>{html.escape(cut(item.title, 120))}</b>", f"<b>{html.escape(price)}</b>"]
        if old_price:
            lines.append(f"было {html.escape(money(old_price, item.currency))}")
        kind = "магазин" if item.is_business else ""
        meta = [item.city, CONDITIONS.get(item.condition, item.condition) if item.condition else "",
                item.seller, kind]
        lines.append(html.escape(cut(" · ".join(m for m in meta if m), 150)))
        # охота уже посчитала прибыль на этой площадке, вторая оценка рядом только путает
        found = None if deal or give else best_deal(self.cfg, self.db, self.fx, item.title, item.price, item.currency, item.source)
        if found:
            pair, sell = found
            way = f", {html.escape(pair.route)}" if pair.route else ""
            lines.append(f"маржа {pair.margin * 100:.0f}%, профит {self.cash(pair.profit_rub)}"
                         f" (продажа {self.cash(pair.sell_rub)}, {REGISTRY[sell['source']].title}{way})"
                         if pair.profit_rub > 0 else "по похожим объявлениям прибыли нет")
        lines += [html.escape(f"{'⛔️' if f['level'] == 'bad' else '⚠️'} {f['label']}: {cut(f['quote'], 90)}")
                  for f in flags.public(item.title, item.description)]
        lines += [html.escape(x) for x in [*swap_lines(item), *self.swap_deal(give, item)]] if give else []
        local = flip_line(deal, self.cash) if deal else "" if give else self.flip_text(sub, item, rub, items or [])
        if deal and not deal["doubtful"]:
            local += f"\n{TRUST[deal['trust']]}, похожих: {deal['like']}"
        if deal and deal.get("pace"):
            local += "\n" + pace_line(deal["pace"])
        start = self.fx.to_rub(1, item.currency) if deal and deal.get("start_rub") else None
        start_price = nice(deal["start_rub"] / start) if deal and start else None
        if start_price:
            local += f"\n🤝 торг: начни с {money(start_price, item.currency)}"
        if local:
            lines.append(html.escape(local))
        lines += [f"📞 {p}" for p in phones(item.description)]
        lines += [f"✈️ @{h}" for h in handles(item.description)]
        if item.description:
            lines += ["", f"<i>{html.escape(cut(plain(item.description), 250))}</i>"]
        url = item.url.split("?")[0]
        rows = [[{"text": "🔗 Открыть", "url": url},
                 {"text": "📋 Текст", "copy_text": {"text": self.swap_text(give, item) if give else self.seller_text(chat, item.title, item.source, money(start_price, item.currency) if start_price else "", money(item.price, item.currency), item.city)}}],
                [button("✅ В работу", f"work:{item.uid}"), button("🙈 Скрыть", f"hide:{item.uid}")]]
        if seller_key(item):
            rows.append([button("🚫 Скрыть продавца", f"hs:{item.uid}")])
        keyboard = {"inline_keyboard": rows}
        text = "\n".join(line for i, line in enumerate(lines) if line or i > 3)
        self.pace(chat)
        res: dict[str, Any] = {}
        if item.images:
            res = self.call("sendPhoto", {"chat_id": chat, "photo": item.images[0], "caption": text,
                                             "parse_mode": "HTML", "reply_markup": keyboard})
        # фото не взялось: шлём текстом. Но без связи (0) или в чате, где бота заблокировали (403),
        # текст тоже не дойдёт, второй запрос только удвоит ожидание
        if not res.get("ok") and res.get("error_code") not in (0, 403):
            res = self.say(chat, text, keyboard)
        if not res.get("ok"):
            self.last_error["telegram"] = str(res.get("description"))[:200]
        # 400 повтором не лечится: помечаем отправленным, чтобы не зациклиться
        return bool(res.get("ok")) or res.get("error_code") == 400

    # --- команды --------------------------------------------------------
    def handle(self, upd: dict[str, Any]) -> None:
        if "callback_query" in upd:
            cq = upd["callback_query"]
            msg = cq.get("message") or {}
            chat = str((msg.get("chat") or {}).get("id") or "")
            note = self.on_button(chat, msg.get("message_id"), cq.get("data") or "") \
                if chat in self.chats else "нет доступа"
            self.call("answerCallbackQuery", {"callback_query_id": cq.get("id"), "text": note or ""})
            return
        msg = upd.get("message") or {}
        text = (msg.get("text") or "").strip()
        chat = str((msg.get("chat") or {}).get("id") or "")
        if not text or not chat:
            return
        if chat not in self.chats:
            if text.startswith("/start"):
                self.say(chat, f"Доступ закрыт. chat_id этого чата: <code>{chat}</code>\n"
                               "Владельцу: запусти lohvizor setup или добавь его в bot.chat_ids.")
            return
        if text.startswith("/"):
            self.pending.pop(chat, None)
            cmd, arg = (*text.split(maxsplit=1), "")[:2]  # запрос бывает и на следующей строке
            name, _, bot = cmd[1:].partition("@")
            if bot and (me := self.username()) and bot.lower() != me:
                return  # «/status@SomeOtherBot»: команда другому боту в группе
            self.on_command(chat, name.lower(), arg.strip())
        elif chat in self.pending:
            self.on_answer(chat, text)
        else:
            if _SWAP_ASK.match(text):  # «обмен iPhone 13» словами, без команды
                self.create_swap(chat, text)
            else:
                self.say(chat, HELP)

    def username(self) -> str:
        """Своё имя, один раз спросив Telegram. Нет связи: пусто, тогда команду не отбрасываем."""
        if not self.me:
            self.me = str((self.call("getMe", {}).get("result") or {}).get("username") or "").lower()
        return self.me

    def on_command(self, chat: str, cmd: str, arg: str) -> None:
        if cmd == "new":
            if arg:
                self.create(chat, arg)
            else:
                self.ask(chat, "new", "", PROMPTS["query"])
        elif cmd == "hunt":
            if arg:
                self.create(chat, arg, hunting=True)
            else:
                self.ask(chat, "hunt", "", PROMPTS["query"])
        elif cmd == "swap":
            if arg:
                self.create_swap(chat, arg)
            else:
                self.ask(chat, "swap", "", PROMPTS["swap"])
        elif cmd == "compare":
            if arg:
                self.start_compare(chat, arg)
            else:
                self.ask(chat, "compare", "", PROMPTS["query"])
        elif cmd == "list":
            subs = self.db.conn.execute("SELECT * FROM subs WHERE chat_id=? ORDER BY id", (chat,)).fetchall()
            if len(subs) > LIST_AT_ONCE:  # залп из десятков сообщений Telegram отбивает: шлём по одному в секунду, не держа команды
                threading.Thread(target=self.show_subs, args=(chat, subs, True), daemon=True).start()
            else:
                self.show_subs(chat, subs)
            if not subs:
                self.say(chat, "Подписок нет. Создай: /new iphone 13 128")
        elif cmd == "deals":
            self.show_deals(chat)
        elif cmd == "digest":
            if arg.strip().lower() in ("off", "on"):
                digest.turn(self.db, arg.strip().lower() == "on")
                self.say(chat, "Сводка будет приходить каждое утро." if digest.enabled(self.db) else "Утреннюю сводку выключил. Вернуть: /digest on")
            else:
                self.say(chat, digest.build(self.db, self.cfg, self.cash) or "За сутки ничего нового.")
        elif cmd == "text":
            now = self.db.get_meta(f"bot_text:{chat}") or (DEFAULT_TEXT_EN if self.cfg.lang == "en" else DEFAULT_TEXT)
            self.ask(chat, "text", "", f"Сейчас: {html.escape(now)}\n\nПришли новый текст, до 180 знаков. "
                                       "{title} заменится названием, {price} ценой, {city} городом.")
        elif cmd == "status":
            self.say(chat, self.status_text())
        else:
            self.say(chat, HELP)

    def show_subs(self, chat: str, subs: list[Any], slow: bool = False) -> None:
        for sub in subs:
            if slow:
                self.pace(chat)
            if not self.say(chat, sub_text(sub), sub_keyboard(sub)).get("ok"):
                return

    def status_text(self) -> str:
        lines = []
        used = {k for s in self.db.conn.execute("SELECT source FROM subs WHERE active=1")
                for k in sub_sources(s)}
        for src in [k for k in REGISTRY if k in used]:
            ok = self.last_ok.get(src)
            when = f"ответила {ago(time.time() - ok)} назад" if ok else "ещё не отвечала"
            err = self.last_error.get(src)
            lat = self.db.get_meta(f"latency:{src}")
            speed = f", от выдачи до пуша {lat} с" if lat else ""
            lines.append(f"{REGISTRY[src].title}: {when}, обход раз в {self.intervals[src]:.0f} с{speed}"
                         + (f"\nошибка: {html.escape(err)}" if err else ""))
        if self.last_error.get("telegram"):
            lines.append(f"Telegram: {html.escape(self.last_error['telegram'])}")
        return "\n".join(lines) or "Активных подписок нет."

    def start_compare(self, chat: str, query: str) -> None:
        if len(norm_text(query)) < 2:
            self.say(chat, "Нужны слова для поиска, например: /compare iphone 13 128")
            return
        if nothing_asked(query):
            self.say(chat, NOTHING)
            return
        if self.comparing.locked():
            self.say(chat, "Прошлое сравнение ещё идёт, подожди немного.")
            return
        keys = [k for k in self.cfg.sources if k in REGISTRY]
        self.say(chat, f"Сравниваю: {html.escape(titles(keys))}…" if len(keys) <= 5
                 else f"Сравниваю цены, площадок: {len(keys)}. Это займёт до минуты…")  # 52 названия подряд не читают
        threading.Thread(target=self.compare, args=(chat, query[:100]), daemon=True).start()

    def compare(self, chat: str, query: str) -> None:
        with self.comparing:
            try:
                keys = [k for k in self.cfg.sources if k in REGISTRY]
                # «/compare iphone 13 до 5 млн сум»: цены в названиях нет, ищем без неё
                query, stop = asking.split_minus(query)
                query, price, condition, city = split_filters(query, self.default_cur(keys))
                data = compare.run(self.cfg, self.db, self.fx, self.fetcher, self.relay, query, keys, stop, city=city)
                text = compare_text(data, self.cash)
                if left := price_left(query):
                    text += f"\n<i>Не понял цену «{html.escape(left)}» и искал её как слова. Напиши так: до 5 млн сум</i>"
                if price:
                    text += "\n<i>Цену из запроса не учитывал: здесь обычная цена на площадках</i>"
                if condition:
                    text += "\n<i>Новое и б/у здесь вместе: состояние из запроса не учитывал</i>"
                self.say(chat, text)
            except Exception as exc:
                self.say(chat, f"Сравнить не вышло: {html.escape(str(exc)[:200])}")

    def create(self, chat: str, query: str, hunting: bool = False) -> None:
        if not norm_text(query):
            self.say(chat, "Нужны слова для поиска, например: /new iphone 13 128")
            return
        if nothing_asked(query):
            self.say(chat, NOTHING)
            return
        keys = ",".join(k for k in self.cfg.sources if k in REGISTRY) or "both"
        default = self.default_cur(sub_sources({"source": keys}))
        query, gain = split_gain(query, default) if hunting else (query, "")
        query, minus = asking.split_minus(query)
        query, price, condition, city = split_filters(query, default)
        lo, hi, cur_code = price or (None, None, "RUB")
        short, stop = whole_words(query), asking.add_stops("", minus)
        if short != " ".join(query.split()):
            self.say(chat, TOO_LONG)
        if not hunting and (old := self.same_sub(chat, short, keys, (lo, hi, cur_code if price else None), condition, city, stop)):
            self.say(chat, "Уже слежу за этим.\n\n" + sub_text(old), sub_keyboard(old))
            return
        cur = self.db.execute("INSERT INTO subs (chat_id, query, source, price_min, price_max, price_cur, condition,"
                              " city, stop) VALUES (?,?,?,?,?,?,?,?,?)",
                              (chat, short, keys, lo, hi, cur_code, condition, city[:100], stop))
        sub = self.sub(chat, str(cur.lastrowid))
        if hunting and gain:  # «/hunt iphone 13 прибыль 500 тыс»: сумма уже названа
            self.set_gain(chat, sub, gain)
            if self.pending.get(chat):
                return
            sub = self.sub(chat, str(cur.lastrowid))
        elif hunting:
            self.ask(chat, "gain", str(cur.lastrowid), PROMPTS["gain"])
            return
        self.say(chat, sub_text(sub) + "\n\nНастрой фильтры и нажми «Запустить».", sub_keyboard(sub))

    def create_swap(self, chat: str, text: str) -> None:
        """«/swap iphone 13 128 на iphone 15 ташкент»: слежение за обменом."""
        keys = [k for k in self.cfg.sources if k in REGISTRY and not REGISTRY[k].retail]
        give, wish = swap.split_ask(asking.clean(text))
        mine, _, _, city = split_filters(give, self.default_cur(keys))
        want, _, _, place = split_filters(wish, self.default_cur(keys)) if wish else ("", None, "", "")
        city = place or city
        if len(norm_text(mine)) < 2 or not re.search(r"[^\W\d_]", mine) or nothing_asked(mine):
            self.say(chat, PROMPTS["swap"])
            return
        if not keys:
            self.say(chat, "В магазинах не меняются: добавь доску объявлений в настройках программы.")
            return
        mine = whole_words(mine)
        for query in swap.wanted(want) or [f"{swap.words_of(keys[0])[0]} {mine}"]:
            row = (chat, whole_words(query), ",".join(keys), mine, city[:100])
            old = self.db.conn.execute("SELECT * FROM subs WHERE chat_id=? AND query=? AND source=? AND swap=? AND city=?", row).fetchone()
            if old:
                self.say(chat, "Уже слежу за этим.\n\n" + sub_text(old), sub_keyboard(old))
                continue
            cur = self.db.execute("INSERT INTO subs (chat_id, query, source, swap, city) VALUES (?,?,?,?,?)", row)
            sub = self.sub(chat, str(cur.lastrowid))
            self.say(chat, sub_text(sub) + "\n\nНастрой фильтры и нажми «Запустить».", sub_keyboard(sub))

    def same_sub(self, chat: str, query: str, keys: str, price: tuple[float | None, float | None, str | None], condition: str,
                 city: str, stop: str) -> sqlite3.Row | None:
        """Точно такая же подписка: второй раз её не заводим. Регистр букв не важен."""
        for sub in self.db.conn.execute("SELECT * FROM subs WHERE chat_id=? AND source=? AND gain IS NULL", (chat, keys)).fetchall():
            old = (sub["price_min"], sub["price_max"], sub["price_cur"] if sub["price_min"] or sub["price_max"] else None)
            if (norm_text(sub["query"]) == norm_text(query) and not swap_of(sub) and old == price and sub["condition"] == condition
                    and sub["city"].casefold() == city.casefold() and sub["stop"] == stop):
                return sub
        return None

    def digest_tick(self, now: float | None = None) -> bool:
        """Утренняя сводка, раз в день. Нечего сказать: молчим."""
        if not self.chats:
            return False
        fresh, left = digest.due(self.db, now), digest.owed(self.db, now)
        if not fresh and not left:
            return False
        text = digest.build(self.db, self.cfg, self.cash) if fresh else left["text"]
        chats = sorted(self.chats if fresh else self.chats & set(left["chats"])) if text else []
        got = {chat: self.say(chat, text) or {"ok": True} for chat in chats}
        failed = [chat for chat, res in got.items() if not res.get("ok") and res.get("error_code") not in (400, 403)]  # заблокировали бота: повтор не поможет
        if fresh and got and len(failed) == len(got):
            return False  # нет связи с Telegram: попробуем ещё раз, а не пропустим день
        if fresh:
            digest.done(self.db, now)
        digest.owe(self.db, text, failed, 0 if fresh else left["tries"] + 1, now)  # одному не дошло: дошлём только ему
        return len(failed) < len(got)

    def digest_loop(self, stop: threading.Event) -> None:
        while not stop.wait(DIGEST_TICK):
            try:
                self.digest_tick()
            except Exception as exc:  # сводка не должна мешать слежению
                echo(f"сводка не собралась: {type(exc).__name__}: {exc}")

    def show_deals(self, chat: str) -> None:
        rows = [r for r in stock.rows(self.db, self.cfg.match.get("max_age_days")) if r["status"] != "dropped"]
        for r in rows[:DEALS_SHOWN]:
            title = html.escape(cut(r["title"] or r["uid"], 100))
            link = f'<a href="{html.escape((r["url"] or "").split("?")[0])}">{title}</a>'
            lines = [link, DEAL_NAMES[r["status"]]]
            if r["buy_rub"]:
                lines.append(f"куплено за {self.cash(r['buy_rub'])}")
            if r["extra_rub"]:
                lines.append(f"вложено {self.cash(r['extra_rub'])}")
            if r["status"] == "sold" and r["buy_rub"] and r["sell_rub"]:
                lines.append(f"продано за {self.cash(r['sell_rub'])}, разница "
                             f"{self.diff(r['profit_rub'])}")
            self.say(chat, "\n".join(lines), deal_keyboard(r["uid"], r["status"]))
        if len(rows) > DEALS_SHOWN:
            self.say(chat, f"Показал {DEALS_SHOWN} из {len(rows)}. Остальные на странице, вкладка «Мой склад».")
        done = [r["profit_rub"] for r in rows if r["profit_rub"] is not None]
        mine = stock.summary(rows)
        if mine["count"]:
            self.say(chat, f"На складе: {mine['count']}, вложено {self.cash(mine['invested_rub'])}")
        if done:
            self.say(chat, f"Продано сделок: {len(done)}, общая разница {self.diff(sum(done))}")
        elif not rows:
            self.say(chat, "Сделок нет. Нажми «В работу» под объявлением.")

    def update_sub(self, sub_id: int, reset: bool = False, **fields: Any) -> None:
        """reset: сменилась выдача, первый проход снова молча запоминает текущие объявления."""
        if reset:
            fields.update(primed="", started=int(time.time()))
        names = ", ".join(f"{k}=?" for k in fields)
        self.db.execute(f"UPDATE subs SET {names} WHERE id=?", (*fields.values(), sub_id))

    def on_answer(self, chat: str, text: str) -> None:
        field, target = self.pending.pop(chat)
        clear = text.lower() in ("0", "-", "нет", "no", "none", "any")
        if field in ("new", "hunt"):
            self.create(chat, text, hunting=field == "hunt")
            return
        if field == "swap":
            self.create_swap(chat, text)
            return
        if field == "compare":
            self.start_compare(chat, text)
            return
        if field == "text":
            if len(text) > MAX_TEMPLATE:
                self.ask(chat, "text", "", f"Получилось знаков: {len(text)}, а можно до {MAX_TEMPLATE}. Сократи и пришли ещё раз.")
                return
            self.db.set_meta(f"bot_text:{chat}", text)
            self.say(chat, "Сохранил. В новых карточках будет этот текст.")
            return
        if field in ("buy", "sell", "extra"):
            self.close_deal(chat, field, target, text)
            return
        sub = self.sub(chat, target)
        if not sub:
            self.say(chat, "Этой подписки уже нет.")
            return
        if field == "price":
            default = self.sub_cur(sub)
            try:
                lo, hi, cur = (None, None, default) if clear else parse_price(text, default)
            except ValueError:
                self.ask(chat, field, target, "Не понял цену. " + PROMPTS["price"])
                return
            gain = price_to(sub["gain"], sub["price_cur"], cur, self.fx) if sub["gain"] else None
            self.update_sub(sub["id"], reset=True, price_min=lo, price_max=hi, price_cur=cur, gain=gain)
        elif field == "gain":
            self.set_gain(chat, sub, "" if clear else text)
            if self.pending.get(chat):  # сумму не поняли и спросили ещё раз
                return
        elif field == "query":
            if not norm_text(text):
                self.ask(chat, field, target, PROMPTS["query"])
                return
            if nothing_asked(text):
                self.say(chat, NOTHING)
                self.ask(chat, field, target, PROMPTS["query"])
                return
            # как в /new: названные цена, состояние и город меняют фильтр, неназванные остаются прежними
            text, minus = asking.split_minus(text)
            query, price, condition, city = split_filters(text, self.sub_cur(sub))
            new: dict[str, Any] = {"query": whole_words(query)}
            if minus:
                new["stop"] = asking.add_stops(sub["stop"], minus)
            if new["query"] != " ".join(query.split()):
                self.say(chat, TOO_LONG)
            if price:
                gain = price_to(sub["gain"], sub["price_cur"], price[2], self.fx) if sub["gain"] else None
                new |= {"price_min": price[0], "price_max": price[1], "price_cur": price[2], "gain": gain}
            if condition:
                new["condition"] = condition
            if city:
                new["city"] = city[:100]
            self.update_sub(sub["id"], reset=True, **new)
        elif field == "city":
            self.update_sub(sub["id"], reset=True, city="" if clear else self.pick_city(chat, text))
        elif field == "stop":
            self.update_sub(sub["id"], stop="" if clear else whole_words(", ".join(split_words(text)), 300).rstrip(" ,"))
        sub = self.sub(chat, target)
        self.say(chat, sub_text(sub), sub_keyboard(sub))

    def pick_city(self, chat: str, text: str) -> str:
        """Районы заменяем городом, о незнакомых названиях предупреждаем."""
        out: list[str] = []
        for name in split_words(text):
            if town := district(name):
                self.say(chat, f"«{html.escape(name)}» это район, а площадки знают только город целиком: ищу по всему городу {town.capitalize()}.")
            elif not known(name):
                self.say(chat, f"Город «{html.escape(name)}» мне не знаком. Проверь, нет ли опечатки: искать буду ровно так.")
            if (place := town or name) not in out:
                out.append(place)
        return whole_words(", ".join(out)).rstrip(" ,")

    def set_gain(self, chat: str, sub: Any, text: str) -> None:
        """Прибыль храним в валюте цены. Пустой текст выключает охоту."""
        if text and all(REGISTRY[k].retail for k in sub_sources(sub)):
            self.say(chat, hunt.NO_HUNT)
            return
        priced = sub["price_min"] or sub["price_max"]
        cur = self.sub_cur(sub)
        gain = None
        if text:
            try:
                lo, hi, own = parse_price(text, cur)
                gain = hi or lo or 0
                if gain <= 0:
                    raise ValueError("нулевая прибыль")
            except ValueError:
                self.ask(chat, "gain", str(sub["id"]), "Не понял сумму. " + PROMPTS["gain"])
                return
            if priced:
                gain = price_to(gain, own, cur, self.fx)
            else:
                cur = own
        # уже отправленное не повторяем, остальное охота оценит заново
        self.db.execute("DELETE FROM sub_seen WHERE sub_id=? AND sent=0", (sub["id"],))
        self.update_sub(sub["id"], reset=True, gain=gain, price_cur=cur)

    def close_deal(self, chat: str, field: str, uid: str, text: str) -> None:
        try:
            lo, hi, cur = parse_price(text, self.home_cur())
            price = price_to(hi or lo or 0, cur, "RUB", self.fx)
            if price <= 0:
                raise ValueError("нулевая цена")
        except ValueError:
            self.ask(chat, field, uid, "Не понял сумму. Например: 25000 или 3,5 млн сум")
            return
        if field == "extra":
            row = self.db.conn.execute("SELECT status, extra_rub FROM deals WHERE uid=?", (uid,)).fetchone()
            total = (row["extra_rub"] or 0) + price if row else price
            self.db.set_deal(uid, row["status"] if row else "bought", extra_rub=total)
            self.say(chat, f"Записал: вложено {self.cash(total)}. Все сделки: /deals")
            return
        if field == "buy":
            self.db.set_deal(uid, "bought", buy_rub=price)
        else:
            self.db.set_deal(uid, "sold", sell_rub=price)
        self.say(chat, f"Записал: {DEAL_NAMES['bought' if field == 'buy' else 'sold']}, {self.cash(price)}. "
                       "Все сделки: /deals")

    # --- кнопки ---------------------------------------------------------
    def on_button(self, chat: str, message_id: int | None, data: str) -> str:
        action, _, arg = data.partition(":")
        if action == "s":
            sub_id, _, what = arg.partition(":")
            return self.on_sub_button(chat, message_id, sub_id, what)
        if action in ("take", "skip") and arg.isdigit():  # кнопки пар из watch
            self.db.set_pair_status(int(arg), "taken" if action == "take" else "skipped")
            return "отмечено"
        if not self.db.get_listing(arg) and not self.db.has_deal(arg):
            return "объявление не найдено"
        if action == "work":
            self.db.set_deal(arg, "work")
            return "В работе. Список: /deals"
        if action == "drop":
            self.db.set_deal(arg, "dropped")
            self.delete(chat, message_id)
            return "отказ"
        if action in ("buy", "sell"):
            self.ask(chat, action, arg, "За сколько купил?" if action == "buy" else "За сколько продал?")
            return ""
        if action == "extra":
            self.ask(chat, action, arg, "Сколько вложил сверху? Ремонт, доставка, реклама.")
            return ""
        if action == "hide":
            self.hide(chat, f"uid:{arg}")
            self.delete(chat, message_id)
            return "скрыто"
        if action == "hs":
            row = self.db.conn.execute("SELECT seller_key FROM sub_seen WHERE uid=? AND seller_key<>''",
                                       (arg,)).fetchone()
            if not row:
                return "продавец неизвестен"
            self.hide(chat, row["seller_key"])
            self.delete(chat, message_id)
            return "продавец скрыт"
        return ""

    def hide(self, chat: str, key: str) -> None:
        self.db.execute("INSERT OR IGNORE INTO hidden (chat_id, key) VALUES (?,?)", (chat, key))

    def delete(self, chat: str, message_id: int | None) -> None:
        self.call("deleteMessage", {"chat_id": chat, "message_id": message_id})

    def on_sub_button(self, chat: str, message_id: int | None, sub_id: str, what: str) -> str:
        sub = self.sub(chat, sub_id)
        if not sub:
            return "подписки уже нет"
        if what in PROMPTS:
            self.ask(chat, what, sub_id, PROMPTS[what])
            return ""
        note = ""
        if what == "del":
            self.db.execute("DELETE FROM sub_seen WHERE sub_id=?", (sub["id"],))
            self.db.execute("DELETE FROM subs WHERE id=?", (sub["id"],))
            self.delete(chat, message_id)
            return "удалено"
        if what == "on":
            self.update_sub(sub["id"], reset=True, active=1)
            note = "Запущено: пришлю всё, что подходит" if sub["gain"] else "Запущено: пришлю только новые"
        elif what == "off":
            self.update_sub(sub["id"], active=0)
            note = "на паузе"
        elif what == "private":
            self.update_sub(sub["id"], private_only=1 - sub["private_only"])
        elif what == "condition":
            order = list(CONDITIONS)
            self.update_sub(sub["id"], condition=order[(order.index(sub[what]) + 1) % len(order)])
        elif what.startswith("src."):
            key, chosen = what[4:], sub_sources(sub)
            if key not in REGISTRY:
                return ""
            if chosen == [key]:
                return "нужна хотя бы одна площадка"
            now = [k for k in REGISTRY if (k in chosen) != (k == key)]
            # уже запомненные площадки не сбрасываем, новая молча запомнит текущую выдачу
            primed = ",".join(k for k in sub["primed"].split(",") if k in now)
            self.update_sub(sub["id"], source=",".join(now), primed=primed + "," if primed else "")
        sub = self.sub(chat, sub_id)
        if what == "source" or what.startswith(("src.", "cc.")):
            country = what[3:] if what.startswith("cc.") else REGISTRY[what[4:]].country if what != "source" else ""
            self.call("editMessageReplyMarkup", {"chat_id": chat, "message_id": message_id,
                                                    "reply_markup": source_keyboard(sub, country)})
            return ""
        self.call("editMessageText", {"chat_id": chat, "message_id": message_id, "text": sub_text(sub),
                                         "parse_mode": "HTML", "reply_markup": sub_keyboard(sub)})
        return note

    # --- циклы ----------------------------------------------------------
    def scan_once(self, source: str) -> None:
        """Один обход площадки; ошибка не роняет цикл, а попадает в /status."""
        try:
            sent = self.tick(source)
            if sent:
                self.hot.add(source)  # товар пошёл: дочитываем ленту, не ждём полный интервал
                echo(f"{time.strftime('%H:%M:%S')} {source}: отправлено {sent}")
            else:
                self.hot.discard(source)
        except Exception as exc:  # обход не должен умирать молча
            self.hot.discard(source)
            self.last_error[source] = f"{type(exc).__name__}: {exc}"[:200]
            print(f"{time.strftime('%H:%M:%S')} {source}: {self.last_error[source]}")

    def hot_gap(self, source: str) -> float:
        """Пока идут новые, обходим чаще, но Avito за частые запросы блокирует: там не чаще раза в минуту."""
        return min(self.intervals[source], max(FRESH_GAP, HOT_FLOOR.get(source, 0.0)))

    def scan_loop(self, stop: threading.Event) -> None:
        """Площадки обходятся параллельно: медленный Avito через relay не задерживает OLX.

        Одну площадку одновременно обходит только один поток, следующий обход
        назначается от конца предыдущего.
        """
        due = dict.fromkeys(self.intervals, 0.0)
        running: dict[str, Future] = {}
        with ThreadPoolExecutor(max_workers=SCAN_WORKERS, thread_name_prefix="scan") as pool:
            while not stop.is_set():
                for source, job in list(running.items()):
                    if job.done():
                        del running[source]
                        gap = self.hot_gap(source) if source in self.hot else self.intervals[source]
                        due[source] = time.monotonic() + gap
                try:
                    self.reload_config()
                except Exception as exc:
                    echo(f"настройки не перечитаны: {type(exc).__name__}: {exc}")
                now = time.monotonic()
                wanted = self.wanted_sources()
                for source in self.intervals:
                    if source in running or now < due[source]:
                        continue
                    if source in wanted:
                        running[source] = pool.submit(self.scan_once, source)
                    else:  # подписок на площадку нет: проверим снова через интервал
                        due[source] = now + self.intervals[source]
                stop.wait(2)
            for job in running.values():
                job.cancel()

    def wanted_sources(self) -> set[str]:
        """Площадки, на которые есть активные подписки: пустые не ставим в очередь."""
        out: set[str] = set()
        for sub in self.db.conn.execute("SELECT * FROM subs WHERE active=1").fetchall():
            if sub["chat_id"] in self.chats:
                out.update(sub_sources(sub))
        return out

    def poll_loop(self) -> int:
        offset = 0
        while True:
            self.db.set_meta("bot_alive", str(int(time.time())))
            res = self.call("getUpdates", {"timeout": 25, "offset": offset,
                                              "allowed_updates": ["message", "callback_query"]}, timeout=35)
            if not res.get("ok"):
                if res.get("error_code") in (401, 404):
                    echo("Telegram не принял токен: проверь TG_TOKEN")
                    return 1
                if res.get("error_code") == 409:
                    echo("getUpdates занят: запущен второй бот с этим токеном")
                time.sleep(5)
                continue
            for upd in res["result"]:
                offset = upd["update_id"] + 1
                try:
                    self.handle(upd)
                except Exception as exc:
                    echo(f"команда не обработана: {type(exc).__name__}: {exc}")


def announcer(cfg: Config) -> Callable[[str], None]:
    """Сообщение владельцу. Бот может быть ещё не подключён: тогда новое видно только на странице."""
    def say(text: str) -> None:
        tg = cfg.tg()
        for chat in split_words(tg[1]) if tg else []:
            payload = {"chat_id": chat, "text": text}
            Telegram(tg[0]).call("sendMessage", english_payload(payload) if cfg.lang == "en" else payload)  # type: ignore[index]
    return say


def run(cfg: Config, db: Db, fetcher: Fetcher, fx: Fx) -> int:
    tg_cfg = (cfg.notify or {}).get("telegram") or {}
    token = os.environ.get(tg_cfg.get("token_env") or "TG_TOKEN", "")
    if not token:
        echo("нет TG_TOKEN: настрой бота командой lohvizor setup")
        return 2
    chats = {str(c).strip() for c in cfg.bot.get("chat_ids") or []}
    chats |= set(split_words(os.environ.get(tg_cfg.get("chat_id_env") or "TG_CHAT", "")))
    tg = Telegram(token)
    bot = Bot(cfg, db, fetcher, fx, tg, chats)
    bot.show_commands()
    echo(f"бот запущен, чатов с доступом: {len(chats)}"
          + ("" if chats else ". Привязать чат: lohvizor setup"))
    stop = threading.Event()
    threading.Thread(target=bot.scan_loop, args=(stop,), daemon=True).start()
    threading.Thread(target=bot.digest_loop, args=(stop,), daemon=True).start()
    threading.Thread(target=shops.watch, args=(db, fetcher, announcer(cfg), stop), daemon=True).start()
    threading.Thread(target=updates.watch, args=(db, announcer(cfg), stop), daemon=True).start()
    try:
        return bot.poll_loop()
    except KeyboardInterrupt:
        echo("стоп")
        return 0
    finally:
        stop.set()
