"""Доступ к площадке: прямой, зеркало перевода, читалка.

Часть площадок закрыта для программ не по своей воле, а по географии и защите от роботов:
avito.ru и магазины РФ отвечают отказом на зарубежный адрес, Vinted — всем, Njuškalo просит
подтвердить, что ты человек, eBay не пускает вне США. Все три сайта при этом публичные,
вход и ключи не нужны: их отдаёт либо сам сайт, либо чужой кэш.

Маршруты идут от самого честного к самому дальнему:

1. `direct` — обычный запрос. Если страница пришла целой, дальше не идём.
2. `mirror` — тот же адрес через переводчик (`*.translate.goog`). Google забирает страницу со
   своего адреса, география и проверка браузера перестают работать. Хост — адрес с дефисами
   вместо точек; путь и параметры сохраняются, добавляются только `_x_tr_*`, а разные языки
   перевода бьют в разные ключи кэша и обходят 429.
3. `reader` — `r.jina.ai` со своим адресом страницы: возвращает markdown или текст.

Порядок и включённость задаёт конфиг, раздел `access` (`direct`, `mirror`, `reader`).
По умолчанию включены все три: отключённый маршрут просто пропускается.
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SUFFIX = ".translate.goog"
LANGS = ("en", "de", "tr", "es", "fr")
JSON_HEADERS = {"Accept": "application/json, text/plain, */*"}
READER_HEADERS = {"Accept": "text/plain", "X-Return-Format": "markdown"}
HTML_HEADERS = {"Accept": "text/html,application/xhtml+xml"}
# отказ, а не пустая выдача: капча, «доступ ограничен», «отключите VPN», заглушка переводчика
GATE = re.compile(r"<title>[^<]*captcha[^<]*</title>|blocked 40[13]|доступ ограничен|access denied"
                  r"|отключите VPN|^Title: Error Page|returned error 4\d\d", re.I | re.M)
SHORT = 2000  # байт: короче — заглушка или каркас без товаров


def mirror_url(url: str, lang: str = "en") -> str:
    """www.ozon.ru/x -> www-ozon-ru.translate.goog/x: география снята, адрес читается."""
    parts = urlsplit(url)
    host = (parts.hostname or "").replace(".", "-")
    if not host:
        raise ValueError(f"нет хоста: {url}")
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if not k.startswith("_x_tr")]
    query += [("_x_tr_sl", "ru"), ("_x_tr_tl", lang), ("_x_tr_hl", "ru")]
    return urlunsplit((parts.scheme or "https", host + SUFFIX, parts.path, urlencode(query), parts.fragment))


def reader_url(host: str, url: str) -> str:
    return host.rstrip("/") + "/" + url


def gate(text: str, shortest: int = SHORT) -> str:
    """Почему страницу нельзя считать выдачей. Пустая строка — можно.

    Длина проверяется только у чужих маршрутов: короткий ответ самого сайта бывает законным (JSON API).
    """
    m = GATE.search(text[:2000])
    if m:
        return f"captcha или отказ: {m.group(0)[:100]}"
    if shortest and len(text) < shortest:
        return f"заглушка {len(text)} байт"
    return ""


def ask(fetcher: Any, url: str, headers: dict[str, str] | None = None, *,
        first: str = "direct", shortest: int = SHORT) -> tuple[str, str]:
    """Страница и имя маршрута, которым она пришла: direct, mirror или reader.

    first — с чего начать: сайт, который заведомо закрыт программам, сразу идёт через читалку.
    Маршрут без ответа — не беда: пробуем следующий. Все отключены или все отказали — исключение.
    """
    cfg = getattr(fetcher, "cfg", None)
    tried: list[str] = []
    order = (first, *(w for w in ("direct", "mirror", "reader") if w != first))
    for way in order:
        if cfg is not None and not cfg.access_on(way):
            continue
        if way == "direct":
            targets = [(url, HTML_HEADERS)]
        elif way == "mirror":
            targets = [(mirror_url(url, lang), HTML_HEADERS) for lang in LANGS]
        else:
            host = cfg.reader_host if cfg is not None else "https://r.jina.ai/"
            targets = [(reader_url(host, url), READER_HEADERS)]
        for target, extra in targets:
            try:
                text = fetcher.get(target, headers={**HTML_HEADERS, **(headers or {}), **extra}).text
            except Exception as exc:  # отказ, таймаут, чужой кэш — это и есть повод идти дальше
                tried.append(f"{way}: {str(exc)[:80] or type(exc).__name__}")
                continue
            why = gate(text, shortest if way != "direct" else 0)
            if why:
                tried.append(f"{way}: {why}")
                continue
            return text, way
    raise RuntimeError(f"{url}: {'; '.join(tried) or 'все маршруты доступа выключены'}")


def available(cfg: Any, way: str) -> bool:
    return cfg.access_on(way)
