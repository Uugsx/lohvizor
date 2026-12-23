"""Выход на площадки, закрытые для программ: маршрут через translate.goog.

Площадки РФ и часть зарубежных режут зарубежные IP по географии и требуют
настоящий браузер. Google Translate свободно забирает страницу со своего
адреса и отдаёт нам: блокировка по IP перестаёт работать, а нам не нужен
ни прокси, ни браузер. Отдаёт либо чистый JSON (иногда завёрнутый в HTML),
либо SSR-страницу, которую разбирает парсер площадки.

Хост перевода — тот же адрес с точками, заменёнными на дефисы, плюс
`.translate.goog`; путь и параметры сохраняются, добавляются `_x_tr_*`.
"""
from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from ..http_client import Fetcher

SUFFIX = ".translate.goog"
# разные _x_tr_tl бьют в разные ключи кэша Google: смена языка обходит 429 и 408
LANGS = ("en", "de", "tr", "es", "fr")
JSON_HEADERS = {"Accept": "application/json, text/plain, */*"}
HTML_HEADERS = {"Accept": "text/html,application/xhtml+xml"}


def translate_host(url: str) -> str:
    """www.ozon.ru/x -> www-ozon-ru.translate.goog/x"""
    parts = urlsplit(url)
    host = (parts.hostname or "").replace(".", "-")
    if not host:
        raise ValueError(f"нет хоста: {url}")
    return host + SUFFIX


def via_translate(url: str, lang: str = "en") -> str:
    """Тот же адрес через переводчик: география снята, адрес читается."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.startswith("_x_tr")]
    query += [("_x_tr_sl", "ru"), ("_x_tr_tl", lang), ("_x_tr_hl", "ru")]
    return urlunsplit((parts.scheme or "https", translate_host(url), parts.path,
                       urlencode(query), parts.fragment))


def unwrap(text: str) -> Any:
    """JSON из ответа, даже если он лежит внутри HTML-обёртки переводчика."""
    body = text.lstrip()
    cut = body.find('{"')
    if cut > 0 and not body.startswith("{"):
        body = body[cut:]
    try:
        obj, _ = json.JSONDecoder().raw_decode(body)
    except ValueError as exc:
        raise RuntimeError(f"не JSON: {text[:200]!r}") from exc
    if not isinstance(obj, (dict, list)):
        raise RuntimeError(f"ожидался объект: {text[:120]!r}")
    return obj


def get_json(fetcher: Fetcher, url: str, headers: dict[str, str] | None = None) -> Any:
    """JSON через обход: перебираем языки перевода, пока не ответят нормально."""
    last: Exception = RuntimeError("не прошел ни один язык перевода")
    for lang in LANGS:
        try:
            return unwrap(fetcher.get(via_translate(url, lang),
                                      headers={**JSON_HEADERS, **(headers or {})}).text)
        except RuntimeError as exc:  # 429/408/пусто — пробуем другой ключ кэша
            last = exc
    raise RuntimeError(f"{url}: {last}")


def get_text(fetcher: Fetcher, url: str, headers: dict[str, str] | None = None) -> str:
    """HTML через обход. Уже разобранную страницу отдаёт обычный парсер площадки."""
    last: Exception = RuntimeError("не прошел ни один язык перевода")
    for lang in LANGS:
        try:
            text = fetcher.get(via_translate(url, lang),
                               headers={**HTML_HEADERS, **(headers or {})}).text
        except RuntimeError as exc:
            last = exc
            continue
        if len(text) > 4000:  # капча и заглушки короче
            return text
        last = RuntimeError(f"короткая заглушка {len(text)} байт")
    raise RuntimeError(f"{url}: {last}")
