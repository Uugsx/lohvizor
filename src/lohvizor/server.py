"""Веб-приложение радара: разделы, поиск, анализ сделок, настройки."""
from __future__ import annotations

import contextlib
import csv
import errno
import io
import ipaddress
import itertools
import json
import math
import os
import re
import secrets
import shutil
import socket
import sqlite3
import sys
import threading
import time
import uuid
import webbrowser
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from . import (
    __version__,
    advert,
    analysis,
    asking,
    backup,
    catalog,
    compare,
    demand,
    digest,
    engine,
    hidden,
    hunt,
    life,
    match,
    photos,
    pocket,
    report,
    sections,
    shops,
    sites,
    sources,
    stock,
    swap,
    updates,
    upgrade,
    zone,
)
from . import setup as setup_mod
from .bot import Telegram, announcer, nothing_asked, price_left, split_filters, sub_sources
from .bot import run as run_bot
from .cities import CITIES
from .config import Config, Search, SourceQuery, load
from .db import DEAL_STATUSES, MAX_AGE, Db
from .fx import Fx
from .http_client import Fetcher
from .i18n import tr
from .normalize import HIDDEN, norm_text
from .relay import Relay
from .sources import REGISTRY, avito, of_country, olx, parse_direction, simple_search
from .sources.avito_places import PLACES

WEB = Path(__file__).resolve().parent / "web"
DEFAULT_CITY = 4  # Ташкент
MAX_JOBS = 50  # сколько завершённых заданий помнить
DRAFTS = 5     # сколько непосланных сообщений о проблеме помнить
SAY_MIN = 3    # знаков в рассказе о проблеме


def _direction(value: str) -> str:
    parse_direction(value)
    return value


def _place(value: str) -> str:
    if value != "*" and value not in REGISTRY and value not in {s.country for s in REGISTRY.values()}:
        raise ValueError("нужен ключ площадки, код страны или *")
    return value


def _keys(value: list[str]) -> list[str]:
    if not value or any(k not in REGISTRY for k in value):
        raise ValueError("неизвестная площадка")
    return list(dict.fromkeys(value))


Direction = Annotated[str, AfterValidator(_direction)]
Place = Annotated[str, AfterValidator(_place)]
Keys = Annotated[list[str], AfterValidator(_keys)]
MAX_WEIGHT = 1000  # кг: тяжелее по почте не ходит ничего, это опечатка
Amount = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Currency = Annotated[str, Field(pattern="^[A-Z]{3}$")]


DEFAULT_SOURCES = (["olx", "avito"], ["olx", "avito", "olx_kz", "lalafo", "somon"])  # без настройки и из примера


def _home(value: str) -> str:
    if value not in {s.country for s in REGISTRY.values()}:
        raise ValueError("нет площадок этой страны")
    return value


Home = Annotated[str, AfterValidator(_home)]
CURRENCIES = {s.currency for s in REGISTRY.values()} | {"USD", "TRY"}


def _cur(value: str) -> str:
    if value and value not in CURRENCIES:
        raise ValueError("такой валюты нет")
    return value


Cur = Annotated[str, AfterValidator(_cur)]


class RouteIn(BaseModel):
    """Маршрут доставки со своими ценами, подробно в docs/ROUTES.md."""

    model_config = ConfigDict(populate_by_name=True)
    name: str = Field(min_length=1, max_length=60)
    source: Place = Field(alias="from")
    target: Place = Field(alias="to")
    currency: Currency = "RUB"
    fixed: Amount = 0
    per_kg: Amount = 0
    percent: Annotated[float, Field(ge=0, le=5)] = 0
    min: Amount = 0
    weight_kg: Amount = 0
    days: Annotated[int, Field(ge=0, le=365)] = 0
    duty_limit: Amount = 0
    duty_currency: Currency = "EUR"
    duty_rate: Annotated[float, Field(ge=0, le=5)] = 0
    enabled: bool = True


def query_size(text: str) -> str:
    """Ответ по-русски: его видит человек."""
    if len(text) < 2:
        raise ValueError("напиши хотя бы две буквы")
    if len(text) > 100:
        raise ValueError("запрос длиннее 100 знаков, сократи его")
    return text


class CompareIn(BaseModel):
    query: Annotated[str, AfterValidator(query_size)]
    sources: Keys
    stop: list[str] = []
    weight: Annotated[float, Field(ge=0, le=MAX_WEIGHT, allow_inf_nan=False)] | None = None
    accessories: bool = False
    deep: bool = False  # ищут, что перепродать: добрать цены на найденные модели
    budget_rub: Amount | None = None  # покупка не дороже
    city: str = Field(default="", max_length=100)
    towns: dict[Annotated[str, Field(max_length=2)], Annotated[str, Field(max_length=100)]] = {}  # город для каждой страны


FIELDS = {"name": "Название", "buy_rub": "Цена покупки", "extra_rub": "Вложено", "price_rub": "Цена", "price_min": "Цена от", "price_max": "Цена до",
          "target": "Цена", "max_rub": "Цена до", "url": "Ссылка", "words": "Товар", "query": "Запрос", "q": "Запрос", "mine": "Что отдаю", "want": "Что хочу", "mine_rub": "Своя оценка", "city": "Город", "stop": "Стоп-слова", "text": "Текст", "contact": "Контакт",
          "pages": "Страниц", "fixed": "За посылку", "per_kg": "За кг", "percent": "% от цены", "min": "Минимум", "weight_kg": "Вес по умолчанию, кг",
          "weight": "Вес", "days": "Дней в пути", "duty_limit": "Без пошлины до", "duty_rate": "Пошлина, %", "gain": "Прибыль", "budget_rub": "Бюджет"}


def explain(err: dict[str, Any]) -> str:
    """Ошибку проверки полей видит человек: по-русски и с названием поля."""
    kind, ctx = str(err.get("type") or ""), err.get("ctx") or {}
    if kind == "value_error":
        return str(err.get("msg") or "").removeprefix("Value error, ")
    name = next((FIELDS[x] for x in reversed(err.get("loc") or ()) if x in FIELDS), "")
    times = 100 if (err.get("loc") or ("",))[-1] in ("percent", "duty_rate") else 1  # на странице это проценты

    def limit(key: str) -> str:
        return f"{ctx.get(key, 0) * times:g}"
    if kind == "string_too_short":
        text = f"нужно хотя бы знаков: {ctx.get('min_length')}"
    elif kind == "string_too_long":
        text = f"слишком длинно, можно знаков: {ctx.get('max_length')}"
    elif kind == "greater_than":
        text = f"число должно быть больше {limit('gt')}"
    elif kind == "greater_than_equal":
        text = f"число не должно быть меньше {limit('ge')}"
    elif kind == "less_than_equal":
        text = f"число не должно быть больше {limit('le')}"
    elif kind.startswith(("int", "float", "finite")):
        text = "нужно число"
    elif kind == "missing":
        text = "нужно заполнить"
    else:
        text = "так не подходит"
    return f"{name}: {text}" if name else text


def check_routes(rows: list[RouteIn]) -> None:
    """Опечатки, с которыми доставка посчитается неверно."""
    names: set[str] = set()
    for r in rows:
        key = " ".join(r.name.lower().split())
        if key in names:
            raise HTTPException(422, f"маршрут «{r.name}» уже есть, назови второй иначе")
        names.add(key)
        if r.source == r.target != "*":
            raise HTTPException(422, f"в маршруте «{r.name}» откуда и куда совпадают")
        if r.percent > 1:
            raise HTTPException(422, f"в маршруте «{r.name}» процент от цены больше 100")


def merged(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Рекурсивное слияние: ключи, которых нет в форме настроек, не теряются."""
    out = dict(base)
    for key, val in patch.items():
        old = out.get(key)
        out[key] = merged(old, val) if isinstance(old, dict) and isinstance(val, dict) else val
    return out


PARTS = {"fees_pct", "reserve_pct", "min_margin_pct", "rate", "min_score"}  # доли: не больше единицы
AMOUNTS = {"shipping_rub", "min_profit_rub", "free_limit_eur", "free_limit_usd", "max_age_days", "max_pairs_per_listing"}


ECON = {"shipping_rub", "fees_pct", "reserve_pct", "min_margin_pct", "min_profit_rub", "duty", "duty_pct", "count", "auto"}


def check_numbers(data: dict[str, Any]) -> None:
    """Отрицательный сбор или слово вместо числа сломали бы все расчёты, поэтому такое не сохраняем."""
    def number(val: Any) -> bool:
        return isinstance(val, int | float) and not isinstance(val, bool) and math.isfinite(val) and val >= 0

    for key, val in data.items():
        if key in PARTS | AMOUNTS and not number(val):
            raise HTTPException(422, "в настройках нужны числа не меньше нуля")
        if key == "max_age_days" and val > MAX_AGE:
            raise HTTPException(422, f"срок объявлений: не больше {MAX_AGE} дней, 0 снимает предел")
        if key == "min_score" and not 0 < val <= 1:
            raise HTTPException(422, "порог схожести: число больше 0 и не больше 1, например 0.55")
        if key in PARTS and val > 1:
            raise HTTPException(422, "процент не бывает больше 100")
        if key == "price_window" and not (isinstance(val, list) and len(val) == 2 and all(map(number, val)) and val[0] < val[1]):
            raise HTTPException(422, "в допуске цен первое число должно быть меньше второго")
        if key in ("count", "auto") and not (isinstance(val, list) and all(isinstance(x, str) for x in val)):
            raise HTTPException(422, "неверный список расходов")
        if key in ("duty", "rf", "uz") and not isinstance(val, dict):
            raise HTTPException(422, "в настройках нужны числа не меньше нуля")
        if isinstance(val, dict):
            check_numbers(val)


def store_categories(conn: Any, rows: list[dict[str, Any]]) -> int:
    """Сохранить список разделов OLX.

    Если OLX отдал пустой или вдвое урезанный список (блок, проверка «вы не робот»,
    ошибки на половине страниц), прежний список лучше: его не стираем.
    """
    old = conn.execute("SELECT COUNT(*) c FROM categories").fetchone()["c"]
    if not rows or len(rows) < old / 2:
        raise ValueError(f"OLX отдал разделов: {len(rows)} из {old}, оставил прежний список" if old
                         else "OLX не отдал список разделов, попробуй позже")
    with conn:
        conn.execute("DELETE FROM categories")
        conn.executemany("INSERT OR REPLACE INTO categories (id, name, slug, parent) VALUES (?,?,?,?)",
                         [(r["id"], r["name"], r["slug"], r["parent"]) for r in rows])
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('categories_at', ?)",
                     (str(int(time.time())),))
    return len(rows)


def csv_safe(value: Any) -> Any:
    """Чужой текст не должен исполняться как формула в Excel."""
    return "'" + value if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


class ScanIn(BaseModel):
    category_id: int | None = None
    slug: str | None = None
    query: str = ""
    city_id: int = DEFAULT_CITY
    pages: int = Field(default=3, ge=1, le=10)  # больше сайты всё равно не отдают, а отказывать начинают
    with_avito: bool = True
    whole: bool = False  # вся страна, без города OLX.uz
    sources: Keys | None = None  # свои площадки; без них прежний сбор OLX.uz и Avito


class SectionIn(BaseModel):
    source: str
    category_id: int | None = None
    q: str = Field(default="", max_length=100)  # «клавиатура»: уточнить раздел или искать без него
    city: str = Field(default="", max_length=100)
    pages: int = Field(default=3, ge=1, le=10)


class StatusIn(BaseModel):
    status: str
    price_rub: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = None
    extra_rub: Amount | None = None  # вложено сверх покупки: ремонт, доставка


class ShopIn(BaseModel):
    url: str = Field(min_length=8, max_length=1000)
    target: Amount | None = None


class ShopWordsIn(BaseModel):
    words: str = Field(min_length=2, max_length=100)
    max_rub: Amount | None = None


class HideIn(BaseModel):
    uid: str = Field(max_length=300)
    whole_seller: bool = False


class RestoreIn(BaseModel):
    key: str = Field(max_length=320)


class OwnIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    buy_rub: Annotated[float, Field(gt=0, allow_inf_nan=False)]
    extra_rub: Amount | None = None


class SitesIn(BaseModel):
    sources: Keys


class DemandIn(BaseModel):
    source: str = Field(max_length=40)
    on: bool = False


class AutostartIn(BaseModel):
    on: bool


class UpdateIn(BaseModel):
    on: bool | None = None
    skip: Annotated[str, Field(max_length=20)] | None = None
    check: bool = False


def _said(value: str) -> str:
    """Пробелы и невидимые символы это ещё не рассказ о проблеме."""
    if len(HIDDEN.sub("", value).strip()) < SAY_MIN:
        raise ValueError("Напиши, что случилось, хотя бы парой слов")
    return value


class ReportIn(BaseModel):
    text: Annotated[str, Field(max_length=2500), AfterValidator(_said)]
    contact: str = Field(default="", max_length=120)
    error: str = Field(default="", max_length=2000)
    hide: Annotated[list[Annotated[str, Field(max_length=300)]], Field(max_length=20)] = []  # запросы со страницы: их вырезаем, дальше не шлём
    lang: Literal["ru", "en"] = "ru"
    details: bool = True


class ReportSend(BaseModel):
    draft: str = Field(max_length=40)
    shot: str = Field(default="", max_length=2_800_000)


def _token(value: str) -> str:
    if len(value) > 100 or not re.fullmatch(r"\d+:[A-Za-z0-9_-]{20,}", value):
        raise ValueError("Это не похоже на токен. Нужен вид 123456:ABC…")
    return value


class TokenIn(BaseModel):
    token: Annotated[str, AfterValidator(_token)]


class WatchIn(BaseModel):
    query: Annotated[str, AfterValidator(query_size)]
    sources: Keys
    stop: str = Field(default="", max_length=300)
    city: str = Field(default="", max_length=100)
    price_min: Amount | None = None
    price_max: Amount | None = None
    price_cur: str = Field(default="RUB", pattern=r"^[A-Z]{3}$")
    condition: Literal["", "new", "used"] = ""
    private_only: bool = False
    gain: Amount | None = None  # охота: только выгодное, прибыль не меньше этой
    swap: str = Field(default="", max_length=100)  # обмен: что отдаю взамен


MAX_WORTH = 1e11  # дороже ничего на досках не меняют: это лишние нули


class SwapIn(BaseModel):
    """Обмен: что отдаю, что хочу (можно пусто) и своя оценка вещи."""

    mine: Annotated[str, AfterValidator(query_size)]
    want: str = Field(default="", max_length=200)
    sources: Keys
    mine_rub: Annotated[float, Field(ge=0, le=MAX_WORTH, allow_inf_nan=False)] | None = None
    city: str = Field(default="", max_length=100)


class SwapRow(BaseModel):
    ask_rub: Amount = 0
    value_rub: Amount = 0
    side: Literal["", "you", "them", "both", "even"] = ""
    amount_rub: Amount = 0


class RecountIn(BaseModel):
    mine_rub: Annotated[float, Field(ge=1, le=MAX_WORTH, allow_inf_nan=False)]
    rows: list[SwapRow] = Field(max_length=500)


MAX_UPLOAD = 1_000_000_000
BYE = 3.0  # сек до закрытия перед обновлением


class PhotosIn(BaseModel):
    uids: list[Annotated[str, Field(max_length=200)]] = Field(max_length=60)


class SettingsIn(BaseModel):
    econ: dict[str, Any] | None = None
    proxies: list[str] | None = None
    match: dict[str, Any] | None = None
    routes: list[RouteIn] | None = None
    sources: Keys | None = None
    home: Home | None = None
    cur: Cur | None = None
    lang: Literal["ru", "en"] | None = None


def disk_full(exc: BaseException) -> bool:
    return getattr(exc, "errno", None) == errno.ENOSPC or "disk is full" in str(exc)


def plain_error(exc: BaseException) -> str:
    """Причина по-русски там, где система отвечает по-английски."""
    if disk_full(exc):
        return "На диске кончилось место. Освободи немного и повтори"
    if isinstance(exc, sqlite3.OperationalError) and "locked" in str(exc):
        return "База сейчас занята, повтори через минуту"
    return str(exc) or type(exc).__name__


class Stopped(BaseException):
    """Человек нажал «Остановить». Не Exception: иначе приняли бы за сбой площадки и искали дальше."""


class Job:
    def __init__(self, kind: str) -> None:
        self.kind = kind
        self.state = "running"
        self.step = 0
        self.total = 0
        self.log: list[str] = []
        self.result: dict[str, Any] = {}
        self.error = ""
        self.halt = False

    def add(self, text: str) -> None:
        if self.halt:
            raise Stopped
        self.log.append(text)
        del self.log[:-200]

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "state": self.state, "step": self.step,
                "total": self.total, "log": self.log[-40:], "result": self.result,
                "error": self.error}


class App:
    def __init__(self, cfg_path: str) -> None:
        self.cfg_path = Path(cfg_path)
        self.cfg: Config = load(self.cfg_path)
        self.db = Db(self.cfg.db)
        self.fetcher = Fetcher(self.cfg)
        self.relay = Relay(self.cfg)
        self.fx = Fx(self.db, self.fetcher, self.cfg.fx)
        self.jobs: dict[str, Job] = {}
        self.lock = threading.Lock()
        self.save_lock = threading.Lock()  # config.yaml пишет только один поток за раз
        self.avito_ok: bool | None = None
        self.avito_note = ""
        self.link: dict[str, str] = {}  # ход подключения бота со страницы
        self.stop: Callable[[], None] | None = None  # задаёт serve()

    # --- конфиг -------------------------------------------------------
    def reload(self) -> None:
        self.cfg = load(self.cfg_path)
        self.fetcher = Fetcher(self.cfg)
        self.relay = Relay(self.cfg)
        self.fx = Fx(self.db, self.fetcher, self.cfg.fx)

    def save_yaml(self, data: dict[str, Any]) -> None:
        """Записать настройки. Два сохранения подряд со страницы не должны испортить файл:
        под замком читаем и пишем по очереди, а пишем во временный файл и подменяем целиком."""
        import yaml

        with self.save_lock:
            raw = yaml.safe_load(self.cfg_path.read_text(encoding="utf-8")) or {}
            for key, val in data.items():
                raw[key] = val
            tmp = self.cfg_path.with_name(f".{self.cfg_path.name}.{os.getpid()}.tmp")
            # в файле бывают пароли прокси: права остаются прежними, а временный файл виден только владельцу
            try:
                with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                    f.write(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False))
                shutil.copymode(self.cfg_path, tmp)
            except OSError:  # кончилось место: пустой обрывок рядом с настройками не оставляем
                tmp.unlink(missing_ok=True)
                raise
            for attempt in range(5):  # Windows не даёт подменить файл, пока его читает бот: ждём миг
                try:
                    os.replace(tmp, self.cfg_path)
                    break
                except PermissionError:
                    if attempt == 4:
                        tmp.unlink(missing_ok=True)
                        raise
                    time.sleep(0.1)
            self.reload()

    # --- разделы ------------------------------------------------------
    def ensure_categories(self, force: bool = False) -> int:
        n = self.db.conn.execute("SELECT COUNT(*) c FROM categories").fetchone()["c"]
        if n and not force:
            return n
        rows = catalog.crawl(self.fetcher, pause=0.2)
        try:
            return store_categories(self.db.conn, rows)
        except ValueError:  # сбор по разделу работает и без списка разделов
            return n

    def category_tree(self) -> list[dict[str, Any]]:
        rows = self.db.conn.execute("SELECT * FROM categories ORDER BY parent IS NOT NULL, name")
        tree: list[dict[str, Any]] = []
        by_parent: dict[str, list] = {}
        for r in rows:
            node = {"id": r["id"], "name": r["name"], "slug": r["slug"], "children": []}
            if r["parent"]:
                by_parent.setdefault(r["parent"], []).append(node)
            else:
                tree.append(node)
        for node in tree:
            node["children"] = by_parent.get(node["slug"], [])
        return [n for n in tree if n["children"] or n["name"]]

    # --- сканирование --------------------------------------------------
    def scan(self, category_id: int | None, slug: str | None, query: str,
             city_id: int, pages: int, job: Job, with_avito: bool = True) -> dict[str, Any]:
        if category_id:
            self.ensure_categories()
            row = self.db.conn.execute(
                "SELECT * FROM categories WHERE id=?", (category_id,)).fetchone()
            slug = row["slug"] if row else slug
        cat_name = row["name"] if category_id and row else ""
        avito_q = {"query": cat_name} if cat_name and not query else {}
        search = Search(
            name=f"ui:{category_id or slug or query}",
            query=query or "",
            direction="both",
            must_keywords=[w.lower() for w in query.split()] if query else [],
            olx=SourceQuery(city_id=city_id, category_id=category_id),
            avito=SourceQuery(location_id=self.cfg.avito.get("location_id", avito.RUSSIA_ID),
                              category_id=self.cfg.avito.get("category_id"), extra=avito_q),
            limit=max(20, min(pages, 10) * 40),
        )
        stored = 0
        job.total = search.limit
        job.add(f"OLX · {row['name'] if category_id and row else query or slug} · "
                f"город {city_id} · до {search.limit} объявл.")
        try:
            for item in olx.fetch(self.fetcher, search):
                price_rub = self.fx.to_rub(item.price, item.currency)
                if self.db.upsert_listing(item.to_row(), norm_text(item.title), price_rub):
                    stored += 1
                job.step += 1
                if job.step % 10 == 0:
                    job.add(f"собрано {job.step}")
        except Exception as exc:
            job.add(f"OLX: ошибка: {exc}")
        job.add(f"OLX готово: новых {stored}")
        avito_stats = self.pull_avito(search, job) if with_avito else {}
        return {"stored": stored, "avito": avito_stats}

    def collect(self, keys: list[str], query: str, city_id: int | None, pages: int, job: Job) -> dict[str, Any]:
        """Собрать объявления по запросу с любых выбранных площадок."""
        limit = max(20, min(pages, 10) * 40)
        out: dict[str, Any] = {}
        for key in keys:
            title, stored, found = REGISTRY[key].title, 0, 0
            search = simple_search(key, query, limit, city_id=city_id if key == "olx" else None)
            job.add(f"{title}: собираю")
            error = ""
            try:
                for item in sources.fetch(key, self.fetcher, search, relay=self.relay, channel=self.cfg.avito_channel):
                    found += 1
                    job.step += 1
                    price_rub = self.fx.to_rub(item.price, item.currency)
                    stored += bool(self.db.upsert_listing(item.to_row(), norm_text(item.title), price_rub))
            except Exception as exc:
                error = str(exc)[:200]
            sites.note(self.db, key, found, "" if found else error)
            if key == "avito":
                self.avito_ok, self.avito_note = not error, error
            job.add(f"{title}: не ответила" if error and not found else f"{title}: найдено {found}, новых {stored}")
            out[key] = {"found": found, "stored": stored, "error": error}
        if out and all(row["error"] and not row["found"] for row in out.values()):
            raise RuntimeError("ни одна площадка не ответила, попробуй позже")
        return {"sources": out}

    def pull_avito(self, search: Search, job: Job) -> dict[str, Any]:
        before = self.db.conn.execute("SELECT COUNT(*) c FROM listings WHERE source='avito'").fetchone()["c"]
        got = 0
        queries = engine.avito_queries(self.db) or [search.avito.as_params().get("query")]
        job.add(f"Avito: целевых запросов {len([q for q in queries if q])}")
        errors: list[str] = []
        ok_any = False
        for q in queries or [None]:
            try:
                for item in avito.fetch(self.fetcher, engine.with_query(search, q),
                                        relay=self.relay, channel=self.cfg.avito_channel):
                    price_rub = self.fx.to_rub(item.price, item.currency)
                    if self.db.upsert_listing(item.to_row(), norm_text(item.title), price_rub):
                        got += 1
                ok_any = True
            except Exception as exc:
                errors.append(f"{q or search.query or 'все'}: {str(exc)[:90]}")
                job.add(f"Avito «{q}»: {str(exc)[:90]}")
        if ok_any:
            self.avito_ok = True
            self.avito_note = (f"канал {self.cfg.avito_channel} · relay ok={self.relay.stats['ok']} "
                               f"fail={self.relay.stats['fail']}")
        else:
            self.avito_ok = False
            self.avito_note = "; ".join(errors)[:200] or "нет ответа"
            job.add(f"Avito: {self.avito_note}, цена РФ по рыночной надбавке")
        after = self.db.conn.execute("SELECT COUNT(*) c FROM listings WHERE source='avito'").fetchone()["c"]
        return {"got": got, "total": after, "grew": after > before}

    # --- действия ------------------------------------------------------
    def run_async(self, kind: str, fn) -> str:
        job = Job(kind)
        jid = uuid.uuid4().hex
        with self.lock:
            finished = [k for k, j in self.jobs.items() if j.state != "running"]
            for key in finished[:-MAX_JOBS]:
                del self.jobs[key]
            self.jobs[jid] = job

        def runner() -> None:
            try:
                job.result = fn(job) or {}
                job.state = "done"
            except Stopped:
                job.state = "stopped"
            except Exception as exc:
                job.error = plain_error(exc)
                job.state = "error"

        threading.Thread(target=runner, daemon=True).start()
        return jid


def create_app(cfg_path: str, wait_rates: bool = True) -> FastAPI:
    """wait_rates=False: страница открывается сразу, курсы догрузятся сами."""
    app = App(cfg_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        def rates() -> None:
            with contextlib.suppress(Exception):
                app.fx.rates()
        if wait_rates:
            rates()
        else:
            threading.Thread(target=rates, daemon=True).start()
        yield
        app.db.close()

    api = FastAPI(title="lohvizor", lifespan=lifespan)

    @api.middleware("http")
    async def only_own_page(request: Request, call_next):
        """Чужой сайт в том же браузере не должен дёргать кнопки программы.

        Простую форму или fetch без заголовков браузер шлёт кросс-доменом без
        спроса. Страница программы всегда шлёт JSON, а JSON с чужого сайта
        браузер пропустит только после CORS-проверки, которой у нас нет.
        """
        if request.method == "POST" and not request.headers.get("x-lohvizor"):
            kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
            if kind != "application/json":
                return JSONResponse({"detail": "только со страницы программы"}, status_code=403)
        answer = await call_next(request)
        if request.url.path == "/" or request.url.path.startswith("/static/"):
            answer.headers["Cache-Control"] = "no-cache"  # хранить можно, но спрашивать, не изменилось ли: иначе после обновления страница ещё часами старая
        return answer

    @api.exception_handler(RequestValidationError)
    async def wrong_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        # само значение назад не отдаём: NaN и Infinity в JSON не записать, и ответ падал бы сам
        rows = [{"type": e.get("type"), "loc": e.get("loc"), "msg": explain(e)} for e in exc.errors()]
        return JSONResponse({"detail": rows}, status_code=422)

    @api.exception_handler(sqlite3.Error)
    @api.exception_handler(OSError)
    async def no_luck(request: Request, exc: Exception) -> JSONResponse:
        """Кончилось место или заперта база: человеку нужна причина, а не «Internal Server Error»."""
        return JSONResponse({"detail": plain_error(exc)}, status_code=507 if disk_full(exc) else 500)

    def db() -> Db:
        return app.db

    # ---------- статика ----------
    @api.get("/")
    def index() -> HTMLResponse:
        # номер версии в адресах: копии, которые браузер запомнил у прежней версии, больше не подойдут
        page = (WEB / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(re.sub(r'(/static/[\w.-]+\.(?:js|css))"', rf'\1?v={__version__}"', page))

    api.mount("/static", StaticFiles(directory=str(WEB)), name="static")

    # ---------- состояние ----------
    @api.get("/api/state")
    def state(request: Request) -> dict[str, Any]:
        rates = app.fx.rates()
        heard = next(s for s in sites.state(db()) if s["source"] == "avito")["state"]  # итог последнего обращения, даже до перезапуска
        meta = {r["key"]: r["value"] for r in db().conn.execute("SELECT * FROM meta")}
        return {
            "home": app.cfg.home,
            "cur": app.cfg.cur,
            "lang": app.cfg.lang,
            "rub_per": {c: app.fx.to_rub(1, c) for c in sorted(CURRENCIES)},
            "bot": {"ready": pocket.on() or bool(app.cfg.tg()),  # на телефоне вместо бота следит само приложение
                    "running": pocket.on() or time.time() - float(meta.get("bot_alive") or 0) < 120},
            "db": str(app.cfg.db),
            "version": __version__,
            "fx": {"rub_uzs": rates["uzs_per_rub"], "usd_uzs": rates["uzs_per_usd"],
                   "eur_uzs": rates["uzs_per_eur"]},
            "counts": db().counts(),
            "avito": {"ok": {"ok": True, "empty": True, "bad": False}.get(heard, app.avito_ok), "note": app.avito_note,
                      "channel": app.cfg.avito_channel,
                      "relay": {"enabled": app.relay.enabled,
                                "available": app.relay.available(),
                                **app.relay.stats}},
            "proxies": [] if neighbour(request.client.host if request.client else "") else app.cfg.proxies,
            "econ": app.cfg.econ,
            "telegram": bool(app.cfg.tg()),
            "categories_ready": bool(meta.get("categories_at")),
            "categories_at": int(meta["categories_at"]) if meta.get("categories_at") else 0,
            "dirs": [str(p) for p in sorted(Path(".").glob("*"))][:0],
        }

    @api.post("/api/fx")
    def refresh_fx() -> dict[str, Any]:
        rates = app.fx.rates(force=True)
        return {"rub_uzs": rates["uzs_per_rub"]}

    # ---------- разделы ----------
    def olx_site(key: str) -> olx.Site:
        if key not in olx.SITES:
            raise HTTPException(422, "у этой площадки разделов нет")
        return olx.SITES[key]

    @api.get("/api/sections")
    def section_list(source: str) -> dict[str, Any]:
        olx_site(source)
        data = sections.load(db().conn, source)
        return {"at": data["at"], "tree": sections.tree(data["rows"])}

    @api.post("/api/sections/refresh")
    def refresh_sections(source: str) -> dict[str, Any]:
        site = olx_site(source)
        return {"job": app.run_async("sections", lambda job: {
            "sections": sections.store(db().conn, source, catalog.read(app.fetcher, site))})}

    @api.post("/api/section")
    def section(payload: SectionIn) -> dict[str, Any]:
        if payload.source not in REGISTRY:
            raise HTTPException(422, "неизвестная площадка")
        if payload.category_id:
            olx_site(payload.source)
        elif not norm_text(payload.q):
            raise HTTPException(422, "выбери раздел или напиши, что искать")

        def fn(job: Job) -> dict[str, Any]:
            def step(n: int) -> None:
                job.step = n
                if job.halt:
                    raise Stopped
                if n % 20 == 0:
                    job.add(f"собрано {n}")
            return sections.run(app.cfg, db(), app.fx, app.fetcher, payload.source, payload.category_id,
                                payload.city.strip(), payload.pages * 40, step, payload.q.strip(), job.add, app.relay)
        return {"job": app.run_async("section", fn)}

    @api.get("/api/categories")
    def categories() -> list[dict[str, Any]]:
        if not app.db.conn.execute("SELECT COUNT(*) c FROM categories").fetchone()["c"]:
            return []
        return app.category_tree()

    @api.post("/api/categories/refresh")
    def refresh_categories() -> dict[str, Any]:
        def fn(job: Job) -> dict[str, Any]:
            rows = catalog.crawl(app.fetcher, pause=0.2,
                                 on_step=lambda name: job.add(name))
            return {"categories": store_categories(db().conn, rows)}
        return {"job": app.run_async("categories", fn)}

    # ---------- площадки и сравнение ----------
    def key_ready(src: Any) -> bool:
        """Ключ не нужен, или он есть, или площадка работает и без него открытой выдачей."""
        need = getattr(src, "needs_key", "")
        return not need or getattr(src, "key_optional", False) or bool(os.environ.get(need, "").strip())

    @api.get("/api/sources")
    def source_list() -> list[dict[str, Any]]:
        counts = {r["source"]: r["c"] for r in db().conn.execute(
            "SELECT source, COUNT(*) c FROM listings GROUP BY source")}
        return [{"key": s.key, "title": s.title, "country": s.country, "currency": s.currency,
                 "count": counts.get(s.key, 0), "enabled": s.key in app.cfg.sources,
                 "shop": bool(s.shop), "retail": s.retail, "keyless": not key_ready(s)}
                for s in REGISTRY.values()]

    @api.get("/api/cities")
    def city_list(sources: str = "") -> list[str]:
        """Подсказки для поля «Город»: как города называются на выбранных площадках."""
        keys = [k for k in sources.split(",") if k in REGISTRY and REGISTRY[k].city]
        names = [c.title() for k in keys if k != "avito" for c in CITIES.get(k, {})]
        marks = ",".join("?" * len(keys))
        rows = db().conn.execute(f"SELECT city FROM listings WHERE source IN ({marks}) AND city != '' "
                                 "GROUP BY city ORDER BY COUNT(*) DESC LIMIT 200", keys)
        out: dict[str, str] = {}  # «Ташкент» и «ташкент» с разных площадок это один город
        # сначала те, где объявления уже встречались, потом весь справочник Avito
        for name in [*names, *(r["city"] for r in rows), *(PLACES if "avito" in keys else ())]:
            out.setdefault(" ".join(name.split()).casefold().replace("ё", "е"), name)
        return list(out.values())

    def home_of() -> str:
        """Страна: выбранная или по часам, как у страницы и бота. Иначе «до 5 млн» считались бы рублями."""
        return app.cfg.home or zone.country()

    @api.post("/api/compare")
    def compare_prices(payload: CompareIn) -> dict[str, Any]:
        if not norm_text(payload.query):
            raise HTTPException(422, "нужны слова для поиска")

        if nothing_asked(payload.query, city=not payload.city.strip()):
            raise HTTPException(422, "это условия, а что искать, не сказано. Добавь название, например: iphone 13 до 5 млн сум")

        # «iphone 13 до 5 млн сум»: цену в названиях не пишут, ищем без неё, а её отдаём странице
        home = of_country(home_of()) if home_of() else []
        # валюту показа выбрали сами: «до 30000» пишут в ней же
        shown = app.cfg.cur if app.cfg.cur and app.fx.to_rub(1, app.cfg.cur) else "RUB"  # нет курса: страница показывает рубли
        default = (shown if app.cfg.cur else REGISTRY[payload.sources[0]].currency if len(payload.sources) == 1
                   else REGISTRY[home[0]].currency if home else "RUB")
        own_city = payload.city.strip()  # заполненное поле важнее города из запроса
        asked, minus = asking.split_minus(payload.query)
        query, price, condition, city = split_filters(asked, default)
        city = own_city or city
        stop = [*payload.stop, *(w for w in minus if w not in payload.stop)]
        budget = payload.budget_rub or None
        if payload.deep and not budget and price and price[1]:  # «наушники akg до 1000»
            budget = app.fx.to_rub(price[1], price[2])

        def fn(job: Job) -> dict[str, Any]:
            out = compare.run(app.cfg, db(), app.fx, app.fetcher, app.relay, query,
                              payload.sources, stop, payload.weight, payload.accessories, job.add,
                              city, {c: t.strip() for c, t in payload.towns.items() if t.strip()}, payload.deep, budget)
            if price:
                out["price"] = {"min": price[0], "max": price[1], "cur": price[2]}
                if not app.fx.to_rub(1, price[2]):
                    out["price_unknown"] = price[2]
            if minus:
                out["minus"] = minus
            if condition:
                out["condition"] = condition
            if left := price_left(query):
                out["price_left"] = left
            return out
        return {"job": app.run_async("compare", fn)}

    # ---------- обмен ----------
    @api.post("/api/swap")
    def find_swaps(payload: SwapIn) -> dict[str, Any]:
        mine, want = payload.mine.strip(), swap.wanted(payload.want)
        if not norm_text(mine) or nothing_asked(mine):
            raise HTTPException(422, "напиши, что отдаёшь, например: iPhone 13 128")
        if not re.search(r"[^\W\d_]", mine):
            raise HTTPException(422, "одних цифр мало, добавь название: iPhone 13 128")
        if payload.mine_rub and payload.mine_rub < 1:
            raise HTTPException(422, "своя оценка слишком маленькая, проверь число")
        if payload.want.strip() and not want:
            raise HTTPException(422, "напиши, что хочешь взамен, или оставь поле пустым")
        keys = [k for k in payload.sources if not REGISTRY[k].retail]
        if not keys:
            raise HTTPException(422, "в магазинах не меняются, выбери доску объявлений")
        if len({REGISTRY[k].country for k in keys}) > 1:
            raise HTTPException(422, "обмен ищем в одной стране: выбери площадки одной страны")
        extra = swap.wishes(payload.want)[swap.MAX_WANTED:]
        return {"job": app.run_async("swap", lambda job: {**swap.run(app.cfg, db(), app.fx, app.fetcher, app.relay, mine, want, keys, payload.mine_rub or None,
                                                                    payload.city.strip(), job.add, lambda: job.halt), "skipped": extra})}

    @api.post("/api/swap/recount")
    def recount_swaps(payload: RecountIn) -> list[dict[str, Any]]:
        """Своя вещь оценена иначе: пересчитать доплаты без нового поиска."""
        return swap.recount([r.model_dump() for r in payload.rows], payload.mine_rub)

    # ---------- скан ----------
    @api.post("/api/scan")
    def scan(payload: ScanIn) -> dict[str, Any]:
        if payload.sources and not norm_text(payload.query):
            raise HTTPException(422, "нужны слова для поиска")

        def fn(job: Job) -> dict[str, Any]:
            if payload.sources:
                return app.collect(payload.sources, payload.query, None if payload.whole else payload.city_id,
                                   payload.pages, job)
            return app.scan(payload.category_id, payload.slug, payload.query,
                            payload.city_id, payload.pages, job, payload.with_avito)
        return {"job": app.run_async("scan", fn)}

    @api.get("/api/job/{jid}")
    def job(jid: str) -> dict[str, Any]:
        j = app.jobs.get(jid)
        if not j:
            raise HTTPException(404, "нет такого задания")
        return j.as_dict()

    @api.post("/api/job/{jid}/stop")
    def stop_job(jid: str) -> dict[str, Any]:
        """Остановить поиск: начатая страница дочитается, новых запросов не будет."""
        j = app.jobs.get(jid)
        if not j:
            raise HTTPException(404, "нет такого задания")
        if j.kind not in ("compare", "swap", "section", "demand"):  # обновление и список разделов обрывать на середине нельзя
            raise HTTPException(409, "это задание не остановить")
        j.halt = True
        return {"ok": True}

    # ---------- выдача ----------
    @api.get("/api/analysis")
    def analysis_view(direction: Direction = "olx2avito", category: int | None = None,
                      q: str = "", min_margin: float = 0.3, min_profit: int = 4000,
                      limit: int = 60) -> dict[str, Any]:
        cat = str(category) if category else None
        data = analysis.build_analysis(app.cfg, db(), app.fx, direction, cat,
                                       q or None, max(0, min_margin), max(0, min_profit), max(1, limit))
        statuses = {r["uid"]: r["status"] for r in db().conn.execute("SELECT uid, status FROM deals")}
        for it in data["items"]:
            it["buy"]["status"] = statuses.get(it["buy"]["uid"])
        return data

    @api.get("/api/flips")
    def flips(source: str, q: str = "", city: str = "") -> dict[str, Any]:
        """Что перепродать внутри одной площадки: «Сделки», где купить и продать на одной и той же."""
        if source not in REGISTRY:
            raise HTTPException(422, "неизвестная площадка")
        return sections.local(app.cfg, db(), source, q.strip(), city.strip())

    def open_market(source: str) -> str:
        if source not in REGISTRY or REGISTRY[source].retail:
            raise HTTPException(422, "неизвестная площадка")
        return source

    @api.get("/api/demand")
    def demand_board(source: str) -> dict[str, Any]:
        """Что быстро уходит и на чём можно заработать, по собранным объявлениям."""
        return demand.board(app.cfg, db(), open_market(source))

    @api.post("/api/demand")
    def demand_gather(payload: DemandIn) -> dict[str, Any]:
        key = open_market(payload.source)
        return {"job": app.run_async("demand", lambda job: demand.gather(app.cfg, db(), app.fx, app.fetcher, key, job.add, app.relay))}

    @api.post("/api/demand/auto")
    def demand_auto(payload: DemandIn) -> dict[str, bool]:
        demand.turn(db(), open_market(payload.source), payload.on)
        return {"on": payload.on}

    @api.get("/api/cheap")
    def cheap(category: int | None = None, q: str = "", limit: int = 40) -> dict[str, Any]:
        return analysis.cheap_local(db(), app.fx, str(category) if category else None,
                                    q or None, max(1, limit), app.cfg.match.get("max_age_days"))

    @api.get("/api/listings")
    def listings(q: str = "", category: int | None = None, sort: str = "price_asc",
                 limit: int = 40, source: str = "") -> list[dict[str, Any]]:
        order = {"price_asc": "price_rub ASC", "price_desc": "price_rub DESC",
                 "fresh": "last_seen DESC"}.get(sort, "price_rub ASC")
        sql = "SELECT * FROM listings WHERE price_rub IS NOT NULL"
        args: list[Any] = []
        cur = app.cfg.cur if app.cfg.cur and app.fx.to_rub(1, app.cfg.cur) else REGISTRY[of_country(home_of())[0]].currency if of_country(home_of()) else "RUB"
        words, price, _, _ = split_filters(q, cur, city=False) if q.strip() else ("", None, "", "")
        if price and (rate := app.fx.to_rub(1, price[2])):
            for sign, edge in ((">=", price[0]), ("<=", price[1])):
                if edge:
                    sql += f" AND price_rub {sign} ?"
                    args.append(edge * rate)
        else:
            words = q.strip()
        if source:
            keys = source.split(",")
            sql += f" AND source IN ({','.join('?' * len(keys))})"
            args += keys
        if category:
            sql += " AND category=?"
            args.append(str(category))
        sql += (" AND NOT EXISTS (SELECT 1 FROM hidden h WHERE h.key='uid:' || listings.uid OR"
                " (listings.seller_id<>'' AND h.key='seller:' || listings.source || ':' || listings.seller_id))")
        sql += f" ORDER BY {order}"
        # слова запроса сверяем сами: LIKE находил «iPhone 130» и «13 Pro Max», а «%» понимал как «что угодно»
        fit = (r for r in db().conn.execute(sql, args) if not words or compare.same_model(r["title"] or "", words))
        return [analysis.listing_dict(r) for r in itertools.islice(fit, max(1, min(limit, 200)))]

    def seller_facts(row: sqlite3.Row) -> dict[str, Any] | None:
        """Сколько всего продаёт этот человек: перекупщика видно по десяткам городов и перезаливам.
        Номер профиля точнее имени: «Дмитрий» на площадке не один. Магазины сети не считаем, там вместо продавца бренд."""
        if not row["seller"] or REGISTRY[row["source"]].retail:
            return None
        who, args = ("seller_id=?", [row["seller_id"]]) if row["seller_id"] else ("seller=?", [row["seller"]])
        agg = db().conn.execute("SELECT COUNT(*) n, COUNT(DISTINCT city) towns, COUNT(DISTINCT source) sites, MIN(first_seen) since"
                                " FROM listings WHERE source=? AND " + who + " AND uid<>?", (row["source"], *args, row["uid"])).fetchone()
        same = db().conn.execute("SELECT COUNT(*) n FROM listings WHERE photo=? AND uid<>? AND photo<>''",
                                 (row["photo"] or "", row["uid"])).fetchone()["n"] if row["photo"] else 0
        n = agg["n"]
        return {"count": n, "towns": agg["towns"], "sites": agg["sites"], "since": agg["since"], "same_photo": same,
                "dealer": n >= 20 or agg["towns"] >= 5, "business": bool(row["is_business"])}

    @api.get("/api/listing/{uid:path}")
    def listing(uid: str) -> dict[str, Any]:
        row = db().get_listing(uid)
        if not row:
            raise HTTPException(404, "не найдено")
        data = analysis.listing_dict(row)
        window = tuple(app.cfg.match.get("price_window") or (0.4, 3.5))
        others = [r["source"] for r in db().conn.execute(
            "SELECT DISTINCT source FROM listings WHERE source<>?", (row["source"],))]
        cands = [c for src in others for c in db().candidates(src, row["price_rub"], window, since=1)
                 if not compare.junk(c["title"] or "")]  # «Куплю» и чехлы в «Похожие» не нужны
        data["history"] = db().price_history(uid)
        data["seller_facts"] = seller_facts(row)
        scored = [(match.score(row["title"], c["title"]), c) for c in cands]
        scored.sort(key=lambda x: x[0], reverse=True)
        data["comparables"] = [{**analysis.listing_dict(c), "score": s} for s, c in scored if s >= 0.5][:8]
        return data

    @api.post("/api/listing/{uid:path}/seen")
    def seen(uid: str) -> dict[str, Any]:
        db().conn.execute("UPDATE listings SET last_seen=? WHERE uid=?", (int(time.time()), uid))
        db().conn.commit()
        return {"ok": True}

    @api.post("/api/listing/{uid:path}/status")
    def set_status(uid: str, payload: StatusIn) -> dict[str, Any]:
        if payload.status not in DEAL_STATUSES:
            raise HTTPException(422, "неизвестный статус")
        if not db().get_listing(uid) and not db().has_deal(uid):
            raise HTTPException(404, "не найдено")
        db().set_deal(uid, payload.status, extra_rub=payload.extra_rub,
                      buy_rub=payload.price_rub if payload.status == "bought" else None,
                      sell_rub=payload.price_rub if payload.status == "sold" else None)
        if payload.status == "bought":
            stock.plan(db(), uid, app.cfg.match.get("max_age_days"))
        return {"ok": True, "status": payload.status}

    @api.post("/api/photos")
    def same_photos(payload: PhotosIn) -> dict[str, Any]:
        """Нет ли тех же снимков у чужих объявлений."""
        photos.scan(db(), payload.uids)
        return photos.twins(db(), payload.uids)

    # ---------- копия данных ----------
    @api.post("/api/backup")
    def make_backup() -> dict[str, str]:
        return {"path": str(backup.save(db(), app.cfg))}

    @api.post("/api/restore")
    async def restore_backup(request: Request, check: bool = False) -> dict[str, Any]:
        """check: только посмотреть, копия ли это, ничего не меняя."""
        parts, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_UPLOAD:
                raise HTTPException(413, "Копия слишком большая")
            parts.append(chunk)

        def apply() -> dict[str, Any]:
            if check:
                backup.check(b"".join(parts))
                return {"ok": True}
            old = backup.restore(db(), b"".join(parts))
            for name, value in old.items():
                with contextlib.suppress(ValueError, HTTPException):  # настройка из другой версии не подошла: остальные нужны
                    store_settings(SettingsIn(**{name: value}))
            return {"count": db().counts()["listings"]}
        try:
            return await run_in_threadpool(apply)
        except backup.BackupError as exc:
            raise HTTPException(422, str(exc)) from None

    # ---------- цены в магазинах ----------
    @api.get("/api/shops")
    def shop_state() -> dict[str, Any]:
        return shops.state(db())

    @api.post("/api/shops")
    def shop_add(payload: ShopIn) -> dict[str, Any]:
        try:
            return {"id": shops.add(db(), app.fetcher, payload.url, payload.target or None)}
        except shops.ShopError as exc:
            raise HTTPException(422, str(exc)) from None

    @api.post("/api/shops/check")
    def shop_check() -> dict[str, Any]:
        return {"job": app.run_async("shops", lambda job: {"checked": shops.check(db(), app.fetcher, announcer(app.cfg), every=0)})}

    @api.delete("/api/shops/{item}")
    def shop_remove(item: int) -> dict[str, bool]:
        shops.remove(db(), item)
        return {"ok": True}

    @api.post("/api/shops/words")
    def shop_words(payload: ShopWordsIn) -> dict[str, Any]:
        try:
            word = shops.add_words(db(), payload.words, payload.max_rub or None)
        except shops.ShopError as exc:
            raise HTTPException(422, str(exc)) from None
        with contextlib.suppress(RuntimeError):  # лента не ответила: фоновый обход повторит
            shops.collect(db(), app.fetcher, lambda text: None)  # найденное человек сейчас увидит на странице
        return {"id": word}

    @api.delete("/api/shops/words/{word}")
    def shop_words_remove(word: int) -> dict[str, bool]:
        db().execute("DELETE FROM shop_words WHERE id=?", (word,))
        return {"ok": True}

    @api.get("/api/hidden")
    def hidden_list() -> list[dict[str, Any]]:
        return hidden.listed(db())

    @api.post("/api/hidden")
    def hide(payload: HideIn) -> dict[str, Any]:
        key = hidden.add(db(), payload.uid, payload.whole_seller)
        if not key:
            raise HTTPException(404, "продавец неизвестен" if payload.whole_seller else "не найдено")
        return {"ok": True, "key": key}

    @api.post("/api/hidden/restore")
    def restore(payload: RestoreIn) -> dict[str, Any]:
        hidden.restore(db(), payload.key)
        return {"ok": True}

    @api.get("/api/deals")
    def deals() -> list[dict[str, Any]]:
        out = []
        for r in db().deals():
            row = {**dict(r), "images": analysis._images(r)[:1]}
            prices = [h["price"] for h in db().price_history(r["uid"]) if h["price"]]
            row["first_price"] = prices[0] if len(prices) > 1 else None  # было при первом показе: видно, подешевело ли
            out.append(row)
        return out

    # ---------- склад ----------
    @api.get("/api/stock")
    def my_stock() -> dict[str, Any]:
        rows = stock.rows(db(), app.cfg.match.get("max_age_days"))
        shown = [{**r, "images": analysis._images(r)[:1]} for r in rows if r["status"] in ("bought", "sold")]
        return {"summary": stock.summary(rows), "items": shown}

    @api.post("/api/stock")
    def add_own(payload: OwnIn) -> dict[str, Any]:
        """Своя вещь, купленная не через программу."""
        uid = f"own:{uuid.uuid4().hex[:12]}"
        db().set_deal(uid, "bought", buy_rub=payload.buy_rub, extra_rub=payload.extra_rub, name=payload.name.strip())
        return {"uid": uid}

    @api.get("/api/stock/{uid:path}/advert")
    def stock_advert(uid: str) -> dict[str, Any]:
        data = advert.draft(db(), uid, home_of(), app.cfg.match.get("max_age_days"))
        if not data:
            raise HTTPException(404, "не найдено")
        return data

    # ---------- площадки ----------
    @api.get("/api/sites")
    def all_sites() -> list[dict[str, Any]]:
        return sites.state(db())

    @api.post("/api/sites/check")
    def check_sites(payload: SitesIn) -> dict[str, Any]:
        return {"job": app.run_async("sites", lambda job: sites.check(
            db(), app.fetcher, app.relay, app.cfg.avito_channel, payload.sources, job.add))}

    # ---------- слежение через бота ----------
    def bot_chat() -> str:
        if pocket.on():
            return pocket.CHAT
        tg = app.cfg.tg()
        if not tg:
            raise HTTPException(409, "Telegram-бот не подключён")
        return tg[1]

    @api.get("/api/watch")
    def watches() -> list[dict[str, Any]]:
        if not pocket.on() and not app.cfg.tg():
            return []
        rows = db().conn.execute("SELECT * FROM subs WHERE chat_id=? ORDER BY id DESC", (bot_chat(),))
        return [{"id": r["id"], "query": r["query"], "city": r["city"], "stop": r["stop"], "active": bool(r["active"]),
                 "sources": sub_sources(r), "price_min": r["price_min"], "price_max": r["price_max"],
                 "price_cur": r["price_cur"], "condition": r["condition"], "private_only": bool(r["private_only"]),
                 "gain": r["gain"], "swap": r["swap"] or ""}
                for r in rows]

    @api.post("/api/watch")
    def watch(payload: WatchIn) -> dict[str, Any]:
        chat = bot_chat()
        if not norm_text(payload.query):
            raise HTTPException(422, "нужны слова для поиска")
        if payload.gain and all(REGISTRY[k].retail for k in payload.sources):
            raise HTTPException(422, hunt.NO_HUNT)
        keys = ",".join(payload.sources)
        def face(query: str, stop: str, city: str) -> tuple[str, str, str]:
            return norm_text(query), stop.casefold(), city.strip().casefold()  # «IPHONE 13» и «iphone 13» это одно слежение
        near = db().conn.execute("SELECT id, query, stop, city FROM subs WHERE chat_id=? AND source=?"
                                 " AND (gain IS NOT NULL)=? AND COALESCE(swap, '')=? ORDER BY id",  # охота, обмен и обычное слежение живут рядом
                                 (chat, keys, int(bool(payload.gain)), payload.swap.strip())).fetchall()
        old = next((r for r in near if face(r["query"], r["stop"], r["city"]) == face(payload.query, payload.stop, payload.city)), None)
        lo, hi = payload.price_min or None, payload.price_max or None
        if lo and hi and lo > hi:  # «от 500 до 100» значит «от 100 до 500», так же понимает бот
            lo, hi = hi, lo
        if (lo or hi or payload.gain) and not app.fx.to_rub(1, payload.price_cur):
            raise HTTPException(422, f"не знаю валюту {payload.price_cur}")
        terms = (lo, hi, payload.price_cur, payload.condition, int(payload.private_only), payload.gain or None)
        if old:
            db().execute("UPDATE subs SET active=1, started=?, primed='' WHERE id=? AND active=0",
                         (int(time.time()), old["id"]))
            db().execute("UPDATE subs SET price_min=?, price_max=?, price_cur=?, condition=?, private_only=?,"
                         " gain=? WHERE id=?",
                         (*terms, old["id"]))  # фильтры со страницы новее прежних
            return {"id": old["id"], "existed": True}
        cur = db().execute("INSERT INTO subs (chat_id, query, source, stop, city, price_min, price_max, price_cur, condition,"
                           " private_only, gain, swap, active, started) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?)",
                           (chat, payload.query, keys, payload.stop, payload.city.strip(), *terms, payload.swap.strip() or None, int(time.time())))
        return {"id": cur.lastrowid, "existed": False}

    @api.delete("/api/watch/{sub_id}")
    def unwatch(sub_id: int) -> dict[str, Any]:
        gone = db().execute("DELETE FROM subs WHERE id=? AND chat_id=?", (sub_id, bot_chat())).rowcount
        if not gone:
            raise HTTPException(404, "не найдено")
        db().execute("DELETE FROM sub_seen WHERE sub_id=?", (sub_id,))
        return {"ok": True}

    @api.post("/api/bot/connect")
    def connect_bot(payload: TokenIn) -> dict[str, str]:
        if app.cfg.tg():
            raise HTTPException(409, "бот уже подключён, сменить его: lohvizor setup")
        if app.link.get("state") == "wait":
            raise HTTPException(409, "уже жду нажатия «Старт», открой ссылку")
        tg = Telegram(payload.token)
        me = tg.call("getMe")
        if not me.get("ok"):
            raise HTTPException(400, "нет связи с Telegram, проверь интернет или VPN" if not me.get("error_code")
                                else "Telegram не принял токен, скопируй его ещё раз целиком")
        code = secrets.token_hex(8)
        link = app.link = {"state": "wait", "url": f"https://t.me/{me['result']['username']}?start={code}"}
        names = app.cfg.notify.get("telegram") or {}

        def wait() -> None:
            try:
                chat = setup_mod.wait_chat(tg, code)
                if not chat:
                    app.link = {"state": "timeout"}
                    return
                setup_mod.save_env(setup_mod.env_path(app.cfg_path), {
                    names.get("token_env") or "TG_TOKEN": payload.token, names.get("chat_id_env") or "TG_CHAT": chat})
                app.link = {"state": "done"}
                tg.call("sendMessage", {"chat_id": chat, "text": "Готово, бот подключён. Теперь на странице "
                                        "можно нажимать «Следить», или напиши мне: /new iphone 13 128"})
            except Exception as exc:
                app.link = {"state": "error", "error": type(exc).__name__}
                return
            run_bot(app.cfg, Db(app.cfg.db), app.fetcher, app.fx)
        threading.Thread(target=wait, daemon=True).start()
        return link  # поток мог уже сменить app.link, а странице нужна ссылка

    @api.get("/api/bot/connect")
    def connect_state() -> dict[str, str]:
        return app.link

    @api.get("/api/autostart")
    def autostart_state() -> dict[str, bool]:
        return {"on": setup_mod.autostart_file().exists()}

    @api.post("/api/autostart")
    def set_autostart(payload: AutostartIn) -> dict[str, bool]:
        try:
            code = setup_mod.autostart(str(app.cfg_path), payload.on, now=False)
        except OSError as exc:
            raise HTTPException(500, f"система не разрешила: {exc.strerror}") from exc
        if code:
            raise HTTPException(500, "система не приняла автозапуск")
        return {"on": payload.on}

    @api.get("/api/update")
    def update_state() -> dict[str, Any]:
        return updates.state(db())

    @api.post("/api/update")
    def set_update(payload: UpdateIn) -> dict[str, Any]:
        """on: сообщать ли о новых версиях. skip: об этой версии больше не напоминать. check: спросить GitHub сейчас."""
        if payload.on is not None:
            db().set_meta("update_off", "" if payload.on else "1")
        if payload.skip is not None:
            db().set_meta("update_skip", payload.skip)
        if payload.check:
            db().set_meta("update_skip", "")  # спросил сам: покажем и пропущенную
            return updates.state(db(), by_hand=True)
        return updates.state(db(), ask=bool(payload.on))

    drafts: dict[str, dict[str, str]] = {}

    @api.post("/api/report/preview")
    def preview_report(payload: ReportIn) -> dict[str, Any]:
        """Показать, что уйдёт автору. Здесь ничего не отправляется."""
        body = report.build(payload.text, payload.contact, payload.error, payload.hide, payload.lang,
                            app.db.path.parent / "lohvizor.log", payload.details)
        key = uuid.uuid4().hex
        drafts[key] = body
        for old in list(drafts)[:-DRAFTS]:  # форма бывает открыта в двух вкладках
            del drafts[old]
        return {"draft": key, "body": body, "ready": bool(report.RECEIVER), "issue": report.issue(body)}

    @api.post("/api/report/send")
    def send_report(payload: ReportSend) -> dict[str, Any]:
        """Отправить показанное, слово в слово."""
        body = drafts.get(payload.draft)
        if body is None:
            raise HTTPException(409, "Открой форму ещё раз")
        try:
            shot = report.picture(payload.shot)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        got = report.send(body, shot)
        if got["ok"]:
            drafts.pop(payload.draft, None)
        return got

    @api.post("/api/update/install")
    def install_update() -> dict[str, Any]:
        """Скачать новую версию, закрыться и открыться уже ею."""
        now = updates.state(db())
        if not now["can"] or app.stop is None:
            raise HTTPException(409, "Эту копию обнови вручную: скачай файл и поставь поверх")
        sha = json.loads(db().get_meta("update") or "{}").get("sha", "")

        def work(job: Job) -> dict[str, Any]:
            finish = upgrade.prepare(now["file"], sha, now["version"], app.db.path.parent, job.add)
            finish()
            if app.stop and sys.platform != "android":  # на телефоне программу закроет система, когда человек согласится
                threading.Timer(BYE, app.stop).start()  # страница успеет прочитать, что происходит
            return {"version": now["version"]}
        with app.lock:
            if any(j.kind == "update" and j.state == "running" for j in app.jobs.values()):
                raise HTTPException(409, "Уже обновляю")
        return {"job": app.run_async("update", work)}

    @api.get("/api/digest")
    def digest_state() -> dict[str, bool]:
        return {"on": digest.enabled(db())}

    @api.post("/api/digest")
    def set_digest(payload: AutostartIn) -> dict[str, bool]:
        digest.turn(db(), payload.on)
        return {"on": payload.on}

    @api.post("/api/shutdown")
    def shutdown(x_lohvizor: Annotated[str | None, Header()] = None) -> dict[str, Any]:
        if not x_lohvizor:  # свой заголовок чужой сайт прислать не может: CORS закрыт
            raise HTTPException(403, "только со страницы программы")
        if app.stop is None:
            raise HTTPException(409, "эту копию останавливают там, где запустили")
        app.stop()
        return {"ok": True}

    # ---------- настройки ----------
    @api.get("/api/settings")
    def settings() -> dict[str, Any]:
        return {"econ": app.cfg.econ, "proxies": app.cfg.proxies,
                "match": app.cfg.match, "http": app.cfg.http, "routes": app.cfg.routes,
                "telegram": bool(app.cfg.tg())}

    @api.post("/api/settings")
    def set_settings(payload: SettingsIn) -> dict[str, Any]:
        check_routes(payload.routes or [])  # из копии прежних настроек маршруты берём как были
        if odd := sorted(set(payload.econ or {}) - ECON - set(app.cfg.econ)):
            raise HTTPException(422, f"неизвестная настройка: {', '.join(odd)[:100]}")
        return store_settings(payload)

    def store_settings(payload: SettingsIn) -> dict[str, Any]:
        data: dict[str, Any] = {}
        check_numbers({**(payload.econ or {}), **(payload.match or {})})
        if any(re.search(r"\s", p.strip()) for p in payload.proxies or []):
            raise HTTPException(422, "прокси пиши по одному в строке, без пробелов")
        if payload.econ is not None:
            data["econ"] = merged(app.cfg.econ, payload.econ)
        if payload.match is not None:
            data["match"] = merged(app.cfg.match, payload.match)
        if payload.routes is not None:
            data["routes"] = [r.model_dump(by_alias=True) for r in payload.routes]
        if payload.sources is not None:
            data["sources"] = payload.sources
        if payload.home is not None:
            data["home"] = payload.home
            # выбранные руками площадки не трогаем, меняем только набор по умолчанию
            if payload.sources is None and app.cfg.sources in (*DEFAULT_SOURCES, of_country(app.cfg.home)):
                data["sources"] = of_country(payload.home)
        if payload.cur is not None:
            data["cur"] = payload.cur
        if payload.lang is not None:
            data["lang"] = payload.lang
        if payload.proxies is not None:
            http = dict(app.cfg.http)
            http["proxies"] = [p for p in payload.proxies if p.strip()]
            data["http"] = http
        app.save_yaml(data)
        return {"ok": True, "proxies": app.cfg.proxies}

    @api.post("/api/probe/avito")
    def probe_avito() -> dict[str, Any]:
        try:
            items = list(avito.fetch(app.fetcher, Search(name="probe", query="iPhone", limit=3),
                                     relay=app.relay, channel=app.cfg.avito_channel))
            app.avito_ok = True
            app.avito_note = f"живой Avito: {len(items)} объявл. · канал {app.cfg.avito_channel}"
            return {"ok": True, "items": [analysis.listing_dict(i.to_row()) for i in items][:3]}
        except Exception as exc:
            app.avito_ok = False
            app.avito_note = str(exc)[:200]
            return {"ok": False, "error": str(exc)[:300]}

    # ---------- экспорт ----------
    @api.get("/api/export.csv")
    def export(direction: Direction = "olx2avito", category: int | None = None,
               q: str = "", min_margin: float = 0.3, min_profit: int = 4000) -> Response:
        data = analysis.build_analysis(app.cfg, db(), app.fx, direction,
                                       str(category) if category else None, q or None,
                                       max(0, min_margin), max(0, min_profit), 500)
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(["закупка", "цена_вход", "цена_выход", "маржа", "профит",
                    "дешевле_рынка", "город", "ссылка_закупки", "ссылка_продажи", "цена_продажи"])
        for it in data["items"]:
            w.writerow([csv_safe(it["buy"]["title"]), it["buy"]["price_rub"],
                        it["sell"].get("price_rub"), f"{it['margin'] * 100:.0f}%",
                        it["profit_rub"], f"{it['below_local'] * 100:.0f}%",
                        csv_safe(it["buy"].get("city")), it["buy"].get("url"),
                        it["sell"].get("url"),
                        csv_safe(f"{it['sell'].get('price') or ''} {it['sell'].get('currency') or ''}".strip())])
        return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="lohvizor.csv"'})

    api.lohvizor = app  # type: ignore[attr-defined]  # для тестов: подмена fx/источников

    # ---------- служебное ----------
    @api.get("/api/regions")
    def regions() -> list[dict[str, Any]]:
        return getattr(analysis, "REGIONS", [])

    return api


OPEN_WARNING = ("Внимание: страница открыта для всех в этой сети, пароля нет. Соседи увидят поиск и склад. "
                "Менять слежения, склад и настройки, выгружать таблицу и обновлять можно только с этого компьютера.")
# то, что нельзя отдавать соседям по Wi-Fi: пароли прокси, вся база, подмена программы
OWNER_ONLY = ("/api/settings", "/api/backup", "/api/restore", "/api/update/install", "/api/shutdown", "/api/autostart",
              "/api/bot", "/api/report", "/api/export.csv")
# смотреть с телефона можно, а менять слежения, склад и списки, запускать сбор и проверки только с этого компьютера
OWNER_WRITE = ("/api/watch", "/api/stock", "/api/hidden", "/api/shops", "/api/listing", "/api/scan", "/api/section", "/api/categories", "/api/demand",
               "/api/sites", "/api/update", "/api/digest", "/api/probe", "/api/fx")


def _address(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        found = ipaddress.ip_address(text)
    except ValueError:
        return None
    return getattr(found, "ipv4_mapped", None) or found


def neighbour(host: str) -> bool:
    """Запрос пришёл с другого устройства, а не с этого компьютера."""
    place = _address(host)
    return bool(place) and not place.is_loopback


class NetworkGuard:
    """Страница открыта в сеть (`--host 0.0.0.0`): опасное разрешаем только с этого компьютера, чужие имена хоста не пускаем."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            name = dict(scope["headers"]).get(b"host", b"").decode("latin-1")
            name = name[1:].split("]")[0] if name.startswith("[") else name.rsplit(":", 1)[0]
            own = {"localhost", socket.gethostname().lower(), socket.gethostname().lower().removesuffix(".local") + ".local"}
            client = (scope.get("client") or ("",))[0]
            why = ""
            if not _address(name) and name.lower() not in own:
                why = "незнакомое имя сервера, открой страницу по адресу"
            elif neighbour(client) and (scope["path"].startswith(OWNER_ONLY) or (scope["method"] not in ("GET", "HEAD") and scope["path"].startswith(OWNER_WRITE))):
                why = "это можно только на компьютере, где запущена программа"
            if why:
                await JSONResponse({"detail": why}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


KEY_COOKIE = "lohvizor-key"


class KeyGuard:
    """Телефон: к 127.0.0.1 может обратиться любое приложение, поэтому отвечаем только своему окну, у него есть ключ."""

    def __init__(self, app: Any, key: str) -> None:
        self.app, self.key = app, key.encode()

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] in ("http", "websocket"):
            sent = b"; ".join(v for k, v in scope["headers"] if k == b"cookie").split(b";")
            values = [value for name, _, value in (part.strip().partition(b"=") for part in sent) if name == KEY_COOKIE.encode()]
            if scope["type"] != "http" or not any(secrets.compare_digest(value, self.key) for value in values):
                await JSONResponse({"detail": "только из приложения"}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def serve(cfg_path: str, host: str = "127.0.0.1", port: int = 8765,
          open_browser: bool = True, key: str = "", sock: socket.socket | None = None) -> None:
    """key: отвечать только тому, кто знает ключ. sock: уже занятый порт, тогда port нужен лишь для адреса."""
    import uvicorn

    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://{host}:{port}/")).start()
    api = create_app(cfg_path, wait_rates=False) if key else create_app(cfg_path)  # мобильная сеть бывает медленной
    if host in ("127.0.0.1", "localhost"):  # чужой домен, направленный на 127.0.0.1, не пройдёт
        api.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    else:
        api.add_middleware(NetworkGuard)
        print(tr(OPEN_WARNING), flush=True)
    if key:
        api.add_middleware(KeyGuard, key=key)
    api.lohvizor.db.set_meta("page_url", f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}")  # type: ignore[attr-defined]  # вторая копия на той же базе найдёт первую
    server = uvicorn.Server(uvicorn.Config(api, host=host, port=port, log_level="warning",
                                           timeout_graceful_shutdown=3))

    def stop() -> None:
        server.should_exit = True
    api.lohvizor.stop = stop  # type: ignore[attr-defined]
    done = threading.Event()
    threading.Thread(target=life.watch, args=(api.lohvizor.db, api.lohvizor.fetcher, done), daemon=True).start()  # type: ignore[attr-defined]
    threading.Thread(target=photos.watch, args=(api.lohvizor.db, done), daemon=True).start()  # type: ignore[attr-defined]
    lot = api.lohvizor  # type: ignore[attr-defined]
    if not pocket.on():  # на телефоне цены смотрит фоновый обход, он же шлёт уведомления: иначе новое пропало бы молча
        threading.Thread(target=shops.watch, args=(lot.db, lot.fetcher, announcer(lot.cfg), done), daemon=True).start()
    threading.Thread(target=demand.watch, args=(lot, done), daemon=True).start()
    server.run(sockets=[sock] if sock else None)
    done.set()
    if not server.started:
        raise SystemExit(1)
