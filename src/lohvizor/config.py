from __future__ import annotations

import math
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml

from .models import Listing

DEFAULT_HOST_RATE = 1.5


@dataclass
class SourceQuery:
    price_min: float | None = None
    price_max: float | None = None
    city_id: int | None = None
    region_id: int | None = None
    location_id: int | None = None
    category_id: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def as_params(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.price_min is not None:
            out["price_min"] = self.price_min
        if self.price_max is not None:
            out["price_max"] = self.price_max
        if self.city_id is not None:
            out["city_id"] = self.city_id
        if self.region_id is not None:
            out["region_id"] = self.region_id
        if self.location_id is not None:
            out["location_id"] = self.location_id
        if self.category_id is not None:
            out["category_id"] = self.category_id
        out.update(self.extra)
        return out


@dataclass
class Search:
    name: str
    query: str
    direction: str = "both"
    must_keywords: list[str] = field(default_factory=list)
    exclude_keywords: list[str] = field(default_factory=list)
    olx: SourceQuery = field(default_factory=SourceQuery)
    avito: SourceQuery = field(default_factory=SourceQuery)
    limit: int = 40
    city: str = ""  # латиницей, для площадок, которые ищут по городу сами
    sources: dict[str, SourceQuery] = field(default_factory=dict)  # параметры остальных площадок
    # свежесть: если выдача идёт по времени, обход рвётся, когда пошло сплошь знакомое
    known: Callable[[Listing], bool] | None = None
    stop_after: int = 0  # 0 — листать до limit
    pages: int = 1  # сколько страниц выдачи можно открыть, если на первой мало подходящих
    cars: bool = False  # ищут саму машину: площадка смотрит только в разделе машин, иначе всё забивают запчасти
    best: bool = False  # вперемешку с новыми брать и самые подходящие, если площадка умеет
    swap: bool = False  # ищут обмен: нужны и объявления без цены

    def source_query(self, key: str) -> SourceQuery:
        if key in ("olx", "avito"):
            return self.olx if key == "olx" else self.avito
        return self.sources.get(key) or SourceQuery()

    def directions(self) -> list[str]:
        """«both» это обе стороны olx и avito; иначе одно или несколько «откуда2куда»."""
        if self.direction == "both":
            return ["olx2avito", "avito2olx"]
        return [d.strip() for d in self.direction.split(",") if d.strip()]


def proxy_url(text: str) -> str:
    """Прокси в виде адреса. Продавцы прокси дают «host:port:user:pass» или «host:port» без схемы."""
    p = text.strip()
    if "://" in p:
        return p
    parts = p.split(":")
    if len(parts) == 4 and parts[1].isdigit():  # host:port:user:pass
        host, port, user, password = parts
        return f"http://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}"
    return f"http://{p}"


@dataclass
class Config:
    path: Path
    db: Path
    http: dict[str, Any]
    avito: dict[str, Any]
    notify: dict[str, Any]
    fx: dict[str, Any]
    econ: dict[str, Any]
    match: dict[str, Any]
    searches: list[Search]
    access: dict[str, Any] = field(default_factory=dict)
    bot: dict[str, Any] = field(default_factory=dict)
    lang: str = ""  # ru или en, пусто: как в браузере
    home: str = ""  # страна пользователя, пусто: определит браузер
    cur: str = ""  # в какой валюте показывать цены, пусто: валюта страны
    routes: list[dict[str, Any]] = field(default_factory=list)
    sources: list[str] = field(default_factory=lambda: ["olx", "avito"])

    def access_on(self, way: str) -> bool:
        """Включён ли способ доступа: прямой, зеркало перевода, читалка. По умолчанию все три."""
        value = (self.access or {}).get(way)
        return True if value is None else bool(value)

    @property
    def reader_host(self) -> str:
        return str((self.access or {}).get("reader_host") or "https://r.jina.ai/").rstrip("/") + "/"

    def host_rate(self, host: str) -> float:
        """Интервал для хоста; ключ `olx.uz` действует и на поддомены (`www.olx.uz`)."""
        rates = self.http.get("rate") or {}
        parts = host.split(".")
        for i in range(len(parts)):
            key = ".".join(parts[i:])
            if key in rates:
                return float(rates[key])
        return DEFAULT_HOST_RATE

    @property
    def avito_channel(self) -> str:
        ch = str((self.avito or {}).get("channel") or "auto").lower()
        return ch if ch in ("auto", "relay", "direct") else "auto"

    @property
    def proxies(self) -> list[str]:
        raw = self.http.get("proxies") or []
        if isinstance(raw, str):
            raw = [raw]
        return [proxy_url(str(p)) for p in raw if str(p).strip()]

    def tg(self) -> tuple[str, str] | None:
        tg = (self.notify or {}).get("telegram") or {}
        token = os.environ.get(tg.get("token_env") or "TG_TOKEN", "")
        chat = os.environ.get(tg.get("chat_id_env") or "TG_CHAT", "")
        if token and chat:
            return token, chat
        return None


def _sq(d: dict[str, Any] | None) -> SourceQuery:
    d = d or {}
    known = {k: d[k] for k in ("price_min", "price_max", "city_id", "region_id",
                               "location_id", "category_id") if k in d}
    extra = {k: v for k, v in d.items() if k not in known}
    return SourceQuery(**known, extra=extra)


class ConfigError(ValueError):
    """Файл настроек не читается. Текст показываем человеку как есть."""


def read_yaml(p: Path) -> dict[str, Any]:
    try:
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        mark = getattr(exc, "context_mark", None) or getattr(exc, "problem_mark", None)  # где открыли скобку, а не где кончился файл
        raise ConfigError(f"В {p.name} ошибка в строке {mark.line + 1}: проверь скобки, кавычки и отступы." if mark
                          else f"В {p.name} ошибка: проверь скобки, кавычки и отступы.") from exc
    except UnicodeDecodeError as exc:
        raise ConfigError(f"{p.name} сохранён не в UTF-8, сохрани его в этой кодировке.") from exc
    if not isinstance(raw, dict):
        raise ConfigError(f"В {p.name} нет настроек: нужны строки вида «имя: значение».")
    return raw


BLOCKS = ("http", "avito", "notify", "fx", "econ", "match", "access", "bot")
NUMBERS = (("http", ("timeout", "retries", "compare_deadline")), ("fx", ("cache_ttl", "fallback_rub_uzs", "fallback_usd_uzs", "fallback_eur_uzs")),
           ("econ", ("shipping_rub", "fees_pct", "reserve_pct", "min_margin_pct", "min_profit_rub")),
           ("match", ("max_age_days", "min_score", "max_pairs_per_listing")), ("bot", ("olx_interval", "other_interval", "avito_interval")))


def _number(name: str, value: Any) -> None:
    """Слово вместо числа ломало бы расчёты уже потом, непонятной ошибкой."""
    try:
        ok = value is None or math.isfinite(float(value))
    except (TypeError, ValueError):
        ok = False
    if not ok:
        raise ConfigError(f"В настройках «{name}» нужно число, а стоит «{str(value)[:40]}».")


def check_types(raw: dict[str, Any]) -> None:
    for name in BLOCKS:
        if raw.get(name) and not isinstance(raw[name], dict):
            raise ConfigError(f"В настройках «{name}» нужны строки вида «имя: значение», а стоит «{str(raw[name])[:40]}».")
    for name in ("searches", "routes", "sources"):
        if raw.get(name) and not isinstance(raw[name], list):
            raise ConfigError(f"В настройках «{name}» нужен список, а стоит «{str(raw[name])[:40]}».")
    for name in ("searches", "routes"):
        if any(not isinstance(x, dict) for x in raw.get(name) or []):
            raise ConfigError(f"В настройках «{name}» каждая строка списка начинается с «- name: …».")
    for block, keys in NUMBERS:
        for key in keys:
            _number(f"{block}: {key}", (raw.get(block) or {}).get(key))
    for host, pause in ((raw.get("http") or {}).get("rate") or {}).items():
        _number(f"http: rate: {host}", pause)
    for n, s in enumerate(raw.get("searches") or [], 1):
        _number(f"searches: {s.get('name') or n}: limit", s.get("limit"))


def load(path: str | Path, make: bool = True) -> Config:
    """make=False: только посмотреть, папку для базы не создаём."""
    p = Path(path).expanduser().resolve()
    raw = read_yaml(p)
    check_types(raw)
    base = p.parent
    db = Path(raw.get("db") or "data/lohvizor.sqlite3")
    if not db.is_absolute():
        db = base / db
    if not db.exists():  # база до переименований проекта
        db = next((old for name in ("lotvizor", "arbix") if (old := db.with_name(f"{name}.sqlite3")).exists()), db)
    searches: list[Search] = []
    for i, s in enumerate(raw.get("searches") or []):
        name = s.get("name") or f"search-{i}"
        searches.append(Search(
            name=name,
            query=s.get("query") or name,
            direction=",".join(d) if isinstance(d := s.get("direction") or "both", list) else str(d),
            must_keywords=[str(x).lower() for x in s.get("must_keywords") or []],
            exclude_keywords=[str(x).lower() for x in s.get("exclude_keywords") or []],
            olx=_sq(s.get("olx")),
            avito=_sq(s.get("avito")),
            limit=int(float(s.get("limit") or 40)),
            sources={k: _sq(v) for k, v in (s.get("sources") or {}).items()},
        ))
    cfg = Config(
        path=p,
        db=db,
        http=raw.get("http") or {},
        avito=raw.get("avito") or {},
        notify=raw.get("notify") or {},
        fx=raw.get("fx") or {},
        econ=raw.get("econ") or {},
        match=raw.get("match") or {},
        access=raw.get("access") or {},
        searches=searches,
        bot=raw.get("bot") or {},
        routes=raw.get("routes") or [],
        lang=str(raw.get("lang") or ""),
        home=str(raw.get("home") or ""),
        cur=str(raw.get("cur") or ""),
        sources=raw.get("sources") or ["olx", "avito"],
    )
    try:
        if make:
            cfg.db.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ConfigError(f"Не могу создать папку для базы {cfg.db.parent}. Разреши запись или укажи другой путь в строке «db».") from exc
    return cfg
