"""Раздел площадки целиком: свежие объявления и то, что в них выгодно перепродать на месте."""
from __future__ import annotations

import itertools
import json
import sqlite3
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator
from typing import Any

from . import cities, compare, flags, flip, goods, hidden, life, match, sites, sources
from .analysis import fresh_since, listing_dict, median
from .config import Config
from .db import Db
from .fx import Fx
from .http_client import Fetcher
from .models import Listing
from .normalize import norm_text, published_ts
from .relay import Relay
from .sources import olx

DEEP_MODELS = 15  # столько моделей за раз проверяем отдельным поиском
DEEP_ELSEWHERE = 8  # остальные площадки отвечают медленнее, спрашиваем меньше
DEEP_LOTS = 100  # столько объявлений на модель: среди 40 свежих такой же модели бывает всего три
DEEP_SECONDS = 45  # и не дольше этого: между запросами к площадке есть пауза
_asked: dict[tuple[str, goods.Key], float] = {}  # эти модели уже спрашивали сегодня
CHEAP = 300      # дешевле, в рублях: на перепродаже не заработать, запрос не тратим
ODD = 0.2        # дешевле 20% обычной цены той же модели: показываем последними и просим проверить
SMALL = 8  # при такой малой выборке пара завышенных цен не должна выбросить нормальные
FRESH = 24  # сколько свежих объявлений показать под находками
FRESH_DAYS = 7  # старше этого свежим не называем


def load(conn: sqlite3.Connection, key: str) -> dict[str, Any]:
    """Сохранённый список разделов площадки: {"at": время, "rows": [...]}."""
    row = conn.execute("SELECT value FROM meta WHERE key=?", (f"sections:{key}",)).fetchone()
    return json.loads(row["value"]) if row else {"at": 0, "rows": []}


def store(conn: sqlite3.Connection, key: str, rows: list[dict[str, Any]]) -> int:
    old, title = len(load(conn, key)["rows"]), sources.REGISTRY[key].title
    if not rows or len(rows) < old / 2:  # блок или урезанный ответ: прежний список лучше
        raise ValueError(f"{title} отдал разделов: {len(rows)} из {old}, оставил прежний список" if old
                         else f"{title} не отдал список разделов, попробуй позже")
    with conn:
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                     (f"sections:{key}", json.dumps({"at": int(time.time()), "rows": rows}, ensure_ascii=False)))
    return len(rows)


def tree(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    nodes = [{"id": r["id"], "name": r["name"], "slug": r["slug"], "parent": r["parent"], "children": []} for r in rows]
    tops = {n["slug"]: n for n in nodes if not n["parent"]}
    for node in nodes:
        if node["parent"] in tops:
            tops[node["parent"]]["children"].append(node)
    return list(tops.values())


def known(db: Db, key: str, since: int) -> flip.Items:
    """Свежие объявления площадки, собранные раньше: по ним рыночная цена точнее."""
    gone = hidden.gone_keys(db)
    return [(Listing(source=key, ext_id=r["ext_id"], title=r["title"], url=r["url"], city=r["city"] or "", seller=r["seller"] or "",
                     condition=r["condition"] or "", description=r["description"] or "", is_business=bool(r["is_business"]), raw={"user_id": r["seller_id"] or "", "mark": r["mark"] or ""}), r["price_rub"])
            for r in db.candidates(key, None, (0, 0), 5000, since) if r["price_rub"] and not hidden.row_blocked(r, gone) and not compare.junk(r["title"] or "")]


def finds(items: flip.Items, market: flip.Items, econ: dict[str, Any] | None = None) -> list[tuple[Listing, dict[str, Any]]]:
    """Сравниваем только одинаковые модели: общая цена раздела «Телефоны» ни о чём не говорит."""
    groups: dict[Any, flip.Items] = defaultdict(list)
    for item, rub in market:
        model = goods.key(item.title)
        if model:
            groups[model].append((item, rub))
    fresh = {item.uid: item for item, _ in items}
    out = []
    for group in groups.values():
        pool = compare.drop_outliers(group)
        out += flip.find([(fresh[x.uid], rub) for x, rub in pool if x.uid in fresh], econ or {}, pool)
    out.sort(key=lambda x: (x[1]["trust"] == "low", -x[1]["profit_rub"]))
    return out[:flip.SHOW]


def repairs(market: flip.Items, econ: dict[str, Any] | None = None, town: Callable[[Listing], bool] = lambda _: True) -> list[tuple[Listing, dict[str, Any]]]:
    """Сломанное под ремонт, каждая модель против своих исправных."""
    groups: dict[Any, flip.Items] = defaultdict(list)
    for item, rub in market:
        if goods.key(item.title):
            groups[goods.key(item.title)].append((item, rub))
    out = [x for g in groups.values() for x in flip.repairs([p for p in g if town(p[0])], compare.drop_outliers(flip.sound(g)), econ)]
    return sorted(out, key=lambda x: -x[1]["profit_rub"])[:flip.SHOW]


def local(cfg: Config, db: Db, key: str, q: str = "", city: str = "") -> dict[str, Any]:
    """Перепродажа внутри площадки по уже собранным объявлениям. Город ограничивает покупку, цены берём по всей стране."""
    def town(item: Listing) -> bool:
        return cities.fits(city, item, asked=False)

    pool = known(db, key, fresh_since(cfg.match.get("max_age_days")))
    if q:  # товар назван: сравниваем всё подходящее между собой, даже если модели в названии нет
        near = [x for x in pool if compare.relevant(x[0].title, q, [])]
        pool = compare.drop_outliers(near)
        found, broken = ((flip.find([p for p in pool if town(p[0])], {}, pool), flip.repairs([p for p in near if town(p[0])], compare.drop_outliers(flip.sound(near))))  # расходы вычтет страница
                         if match.generation(q) else scan_finds([p for p in near if town(p[0])], near))
    else:
        found, broken = finds([p for p in pool if town(p[0])], pool), repairs(pool, town=town)
    if sources.REGISTRY[key].retail:  # в сетевой магазин свою вещь не продать
        found, broken = [], []
    speed, bias = life.Pace(db, key, q), life.bias(db)

    def pack(rows: list[tuple[Listing, dict[str, Any]]]) -> list[dict[str, Any]]:
        return [{"lot": listing_dict(db.get_listing(x.uid)), "deal": {**deal, "pace": speed.of(x.title)}} for x, deal in rows]
    found = [(x, deal) for x, d in found if life.worth(deal := life.honest(d, speed.of(x.title), bias))]
    return {"source": key, "count": sum(town(x) for x, _ in pool), "flips": pack(found), "repairs": pack(broken)}


def deepen(db: Db, fx: Fx, fetcher: Fetcher, key: str, items: flip.Items, market: flip.Items,
           note: Callable[[str], None], relay: Relay | None = None, channel: str = "auto",
           least: float = CHEAP) -> tuple[flip.Items, int]:
    """Добрать цены на модели из раздела, которых мало для сравнения. Возвращает рынок и число запросов."""
    flat = {x.uid: goods.squash(x.title) for x, _ in market}
    wanted: dict[goods.Key, str] = {}
    day_ago = time.time() - 86400
    # собранное за сутки тоже идёт в расчёт: без него повторный поиск теряет находки первого
    models = {goods.key(x.title) for x, rub in items if rub >= least} - {()}
    market = list(market)
    for item, rub in known(db, key, int(day_ago)) if models else []:
        text = goods.squash(item.title)
        if item.uid not in flat and any(goods.same(item.title, text, m) for m in models):
            flat[item.uid] = text
            market.append((item, rub))
    healthy = flip.sound(market)  # копии и сломанные цену не подскажут, значит и за похожие не считаются
    for item, rub in items:
        model = goods.key(item.title)
        if not model or rub < least or model in wanted or _asked.get((key, model), 0) > day_ago:
            continue
        if {kind for kind, _ in flags.find(f"{item.title}\n{item.description}")} & (flags.BAD - {flags.BROKEN}):
            continue  # копию или чужое не предложим, запрос на неё не тратим; сломанное ещё можно починить
        if sum(goods.same(x.title, flat[x.uid], model) for x, _ in healthy) <= flip.MIN_LIKE:
            wanted[model] = goods.words(item.title)
    # артикул надёжнее слов: «RTX 3060» найдётся точнее, чем «игровая мышь bloody». Частые модели важнее редких
    often = Counter(goods.key(x.title) for x, _ in items)
    queue = sorted(wanted.items(), key=lambda x: (not any(ch.isdigit() for ch in x[1]), -often[x[0]]))[:DEEP_MODELS if key in olx.SITES else DEEP_ELSEWHERE]
    out = {x.uid: (x, rub) for x, rub in market}
    stop_at = time.monotonic() + DEEP_SECONDS
    done = 0
    for model, text in queue:
        if time.monotonic() > stop_at:
            break
        done += 1
        note(f"узнаю цены на модели: {done} из {len(queue)}")
        try:
            found = list(itertools.islice(sources.fetch(key, fetcher, sources.simple_search(key, text, DEEP_LOTS),
                                                       relay=relay, channel=channel), DEEP_LOTS))
        except Exception:  # одна модель не нашлась: остальные важнее
            continue
        _asked[key, model] = time.time()
        for item in hidden.clean(db, found):
            price = fx.to_rub(item.price, item.currency)
            if price and item.uid not in out and not compare.junk(item.title):
                db.upsert_listing(item.to_row(), norm_text(item.title), price)
                out[item.uid] = (item, price)
    return list(out.values()), done


def named(title: str, q: str) -> bool:
    """Слово из уточнения есть в названии, по-русски или латиницей: «клавиатура», «Klaviatura»."""
    low, flat = title.lower(), cities.latin(title).lower()
    return all(stem in low or cities.latin(stem).lower() in flat
               for w in q.lower().split() for stem in [w[:max(4, len(w) - 2)]])


def by_model(items: flip.Items, market: flip.Items) -> Iterator[tuple[flip.Items, flip.Items, flip.Items]]:
    """Объявления одной модели, рынок этой же модели для расчёта и он же до отсева чужих цен."""
    flat = {x.uid: goods.squash(x.title) for x, _ in market}
    groups: dict[goods.Key, flip.Items] = defaultdict(list)
    for item, rub in items:
        if goods.key(item.title):
            groups[goods.key(item.title)].append((item, rub))
    for model, own in groups.items():
        near = flip.sound([p for p in market if goods.same(p[0].title, flat[p[0].uid], model)])
        if len(near) < SMALL:
            middle = median([rub for _, rub in near]) or 0
            pool = [p for p in near if middle * compare.OUTLIER <= p[1] <= middle * compare.CEILING]
        else:
            pool = compare.drop_outliers(near)
        yield own, pool, near


def reasons(items: flip.Items, market: flip.Items) -> dict[str, dict[str, Any]]:
    """По каждому объявлению: почему оно в находках или нет. Условия те же, что в scan_finds."""
    out = {x.uid: {"why": "flag" if flags.bad(x.title, x.description) else "model"} for x, _ in items}
    for own, pool, near in by_model(items, market):
        out.update({x.uid: flip.verdict(x, rub, pool, near) for x, rub in own})
    return out


def scan_finds(items: flip.Items, market: flip.Items, econ: dict[str, Any] | None = None) -> tuple[list[tuple[Listing, dict[str, Any]]], list[tuple[Listing, dict[str, Any]]]]:
    """Выгодное и сломанное под ремонт среди items. Каждая модель сравнивается только сама с собой."""
    good, broken = [], []
    for own, pool, _ in by_model(items, market):
        # очень дешёвое может оказаться и удачей: не прячем, а помечаем
        found = [p for p in flip.find(own, econ or {}, pool) if p[1]["buy_rub"] >= p[1]["sell_rub"] * flip.STUB]
        floor = (median([rub for _, rub in pool]) or 0) * ODD
        good += [(x, {**deal, "odd": deal["buy_rub"] < floor}) for x, deal in found]
        broken += flip.repairs(own, pool, econ)
    good.sort(key=lambda x: (x[1]["odd"], x[1]["trust"] == "low", -x[1]["profit_rub"]))
    broken.sort(key=lambda x: -x[1]["profit_rub"])
    return good[:flip.SHOW], broken[:flip.SHOW]


def newest(items: flip.Items, now: float) -> tuple[flip.Items, bool]:
    """Новые сверху: площадка первыми ставит платные и поднятые, а им бывает и полгода. False: свежих нет, есть только старые."""
    dated = sorted(((published_ts(p[0].published_at) or 0, p) for p in items), key=lambda x: -x[0])
    # без даты остаётся: площадка её не сообщает, и порядок у неё свой
    fresh = [p for ts, p in dated if not ts or ts >= now - FRESH_DAYS * 86400]
    return (fresh or [p for _, p in dated])[:FRESH], bool(fresh)


def run(cfg: Config, db: Db, fx: Fx, fetcher: Fetcher, key: str, category_id: int | None, city: str, limit: int,
        step: Callable[[int], None] = lambda n: None, q: str = "", note: Callable[[str], None] = lambda text: None,
        relay: Relay | None = None) -> dict[str, Any]:
    """Раздел площадки, товар по слову («клавиатура») или то и другое сразу."""
    search = sources.simple_search(key, q, limit, city_id=cities.city_id(city, key), city=cities.latin(city))
    if category_id:
        search.sources[key].category_id = category_id
    items: list[tuple[Listing, float]] = []
    total, error = 0, ""
    seen: set[str] = set()
    gone = hidden.gone_keys(db)
    try:
        for item in sources.fetch(key, fetcher, search, relay=relay, channel=cfg.avito_channel):
            total += 1
            step(total)
            rub = fx.to_rub(item.price, item.currency)
            if not rub or item.uid in seen or hidden.blocked(item, gone) or not cities.fits(city, item) or compare.junk(item.title, q):
                continue
            seen.add(item.uid)
            db.upsert_listing(item.to_row(), norm_text(item.title), rub)
            items.append((item, rub))
    except Exception as exc:
        sites.note(db, key, len(items), "" if items else str(exc) or type(exc).__name__)
        if not items:
            raise
        error = str(exc)[:200]  # часть страниц есть: показываем её
    if not error:
        sites.note(db, key, total)
    # площадка ищет и в описаниях: по «клавиатура» приходят ноутбуки. Если своих хватает, чужое убираем
    own = [p for p in items if named(p[0].title, q)] if q else items
    items = own if len(own) >= flip.MIN_LIKE else items

    since = fresh_since(cfg.match.get("max_age_days"))
    market = list({x.uid: (x, rub) for x, rub in [*known(db, key, since), *items]}.values())
    market, asked = deepen(db, fx, fetcher, key, items, market, note, relay, cfg.avito_channel)
    good, broken = scan_finds(items, market)
    speed, bias = life.Pace(db, key), life.bias(db)

    def lot(item: Listing) -> dict[str, Any]:
        return listing_dict(db.get_listing(item.uid))

    def pack(rows: list[tuple[Listing, dict[str, Any]]]) -> list[dict[str, Any]]:
        return [{"lot": lot(x), "deal": {**deal, "pace": speed.of(x.title)}} for x, deal in rows]
    good = [(x, deal) for x, d in good if life.worth(deal := life.honest(d, speed.of(x.title), bias))]
    recent, fresh = newest(items, time.time())
    return {"source": key, "total": total, "count": len(items), "error": error, "asked": asked,
            "models": sum(bool(goods.key(x.title)) for x, _ in items),
            "flips": pack(good), "repairs": pack(broken), "fresh": fresh, "items": [lot(x) for x, _ in recent]}
