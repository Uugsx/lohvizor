"""Обмен: кто готов меняться, подходит ли ему моя вещь, кто кому сколько доплачивает и выгодно ли это.

Ищем с двух сторон. «Хочу iPhone 15»: у кого он есть и кто не против обмена. «Отдаю PS5»: кто пишет, что ищет PS5.
Обе вещи оцениваем по обычной цене на той же площадке, поэтому доплата видна сразу, до переписки.
"""
from __future__ import annotations

import itertools
import json
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, TimeoutError, as_completed
from typing import Any

from . import barter, cities, compare, flags, flip, goods, hidden, match, sites, sources
from .analysis import listing_dict, median
from .config import Config
from .db import Db, fresh_since
from .fx import Fx
from .http_client import Fetcher
from .models import Listing
from .normalize import norm_text
from .relay import Relay

LIMIT = 60        # объявлений на один запрос: их до восьми на площадку
MAX_WANTED = 3    # столько желаний за один поиск
EVEN = 0.05       # разница до 5% это «ключ в ключ»: столько стоит один торг
MIN_PRICES = 3    # меньше похожих цен: обычную цену не называем
STUB = 0.15       # «1 ₽» и «1000» у объявления об обмене это не цена
CRUMB = 0.03      # вещь в тридцать раз дешевле моей: запчасть или насадка, а не обмен
FAR = 0.6         # доплата больше 60% дорогой вещи: на такое соглашаются редко
GREAT = 0.35      # выгода больше трети цены: чаще поломка или обман
OLD_DAYS = 7      # собранное раньше берём, если видели на этой неделе
SHOW, SHOW_SILENT, SHOW_SHOPS = 80, 30, 12
DEADLINE = 90

# каким словом ищут обмен в стране; в остальных хватает английского
WORDS = {**dict.fromkeys(("RU", "KZ", "KG", "TJ", "BY", "TM", "AZ", "AM", "GE", "MD"), ("обмен",)), "UZ": ("обмен", "obmen"), "UA": ("обмін", "обмен"),
         "PL": ("zamiana",), "RO": ("schimb",), "BG": ("бартер",), "PT": ("troca",), "BR": ("troca",), "DE": ("tausch",), "AT": ("tausch",), "CH": ("tausch",),
         "FR": ("échange",), "BE": ("échange",), "ES": ("cambio",), "MX": ("cambio",), "AR": ("permuto",), "CL": ("permuto",), "CO": ("cambio",), "IT": ("scambio",),
         "TR": ("takas",), "LT": ("keičiu",), "LV": ("maiņa",), "EE": ("vahetan",), "CZ": ("vyměním",), "SK": ("vymením",), "HR": ("zamjena",), "SI": ("menjam",), "RS": ("zamena",)}


def wanted(text: str) -> list[str]:
    """«iPhone 15, MacBook Air»: несколько желаний через запятую."""
    return list(dict.fromkeys(w for part in text.replace(";", ",").replace("\n", ",").split(",") if len(norm_text(w := part.strip())) > 1))[:MAX_WANTED]


def usual(items: flip.Items, title: str, loose: bool = True) -> dict[str, Any] | None:
    """Обычная цена вещи: та же модель и память, без сломанных, копий и чужих цен.
    loose: модель не распознана или таких мало, тогда подойдёт всё, что отвечает словам."""
    model, near = goods.key(title), []
    if model:
        near = [p for p in items if goods.same(p[0].title, goods.squash(p[0].title), model)]
    if len(near) < MIN_PRICES and loose:
        near = [p for p in items if compare.relevant(p[0].title, title, [])]
    near = compare.drop_outliers(flip.sound(near))
    size, exact = flip.memory(title), False
    if size and len(same := [p for p in near if flip.memory(p[0].title) == size]) >= MIN_PRICES:
        near, exact = same, True
    prices = flip.market_prices(near)
    if len(prices) < MIN_PRICES:
        return None
    return {"rub": round(median(prices) or 0), "count": len(prices), "exact": exact or not size}


def settle(mine: float, ask: float | None, value: float | None, pay: str = "", amount: float = 0.0) -> dict[str, Any]:
    """Расчёт обмена, всё в рублях. pay_rub больше нуля: доплачиваю я, меньше: доплачивают мне.

    Продавец считает по своей цене `ask`, поэтому доплату прикидываем от неё. А выгоду меряем обычной ценой `value`:
    если он продаёт дешевле рынка, эта разница остаётся у меня.
    """
    if ask and value and ask < value * STUB:
        ask = None
    theirs, worth = ask or value or 0, value or ask or 0
    if not theirs or not mine:
        return {"kind": "unknown", "pay_rub": 0, "gain_rub": 0, "ask_rub": round(ask or 0), "value_rub": round(worth), "named": False, "odd": False, "clash": False, "far": False}
    counted = theirs - mine
    named = bool(amount) and amount < 2 * max(theirs, mine)  # «доплата 55 тыс»: продавец назвал сам
    if named:
        paid = -amount if pay == barter.THEM or (pay != barter.YOU and counted < 0) else amount
    elif pay == barter.EVEN or abs(counted) <= EVEN * max(theirs, mine):
        paid = 0.0
    else:
        paid = counted
    gain = worth - mine - paid
    # «с моей доплатой», а его вещь и так дороже: он ждёт вещь подороже моей
    clash = not named and ((pay == barter.THEM and paid > 0) or (pay == barter.YOU and paid < 0))
    return {"kind": "even" if not paid else "pay" if paid > 0 else "get", "pay_rub": round(paid), "gain_rub": round(gain), "ask_rub": round(ask or 0),
            "value_rub": round(worth), "named": named, "odd": gain > GREAT * worth, "clash": clash, "far": abs(paid) > FAR * max(theirs, mine)}


def terms(item: Listing) -> barter.Offer:
    return barter.read(item.title, item.description, item.is_business, bool((item.raw or {}).get("swap")))


def amount_rub(offer: barter.Offer, item: Listing, fx: Fx) -> float:
    cur = offer.currency or item.currency or sources.REGISTRY[item.source].currency
    return fx.to_rub(offer.amount, cur) or 0.0 if offer.amount else 0.0


def suits(item: Listing, mine: str) -> bool:
    """Для слежения: продавец меняется, и моя вещь ему подходит или он открыт к вариантам."""
    offer = terms(item)
    return offer.stance == barter.YES and barter.fit(offer, mine, item.title) in (barter.EXACT, barter.FITS, barter.ANY)


def anyone(query: str, mine: str) -> bool:
    """Слежение без желания: «обмен iPhone 13» ищет всех, кому нужна моя вещь, название тут не важно."""
    word, _, rest = query.partition(" ")
    return rest == mine and any(word in words for words in (*WORDS.values(), ("trade",)))


def queries(country: str, mine: str, want: list[str]) -> list[str]:
    """Что спросить у площадки. Сначала сами обмены, потом цены: если время выйдет, останется главное."""
    swaps = [f"{word} {what}" for what in (*want, mine) for word in WORDS.get(country, ("trade",))]
    return list(dict.fromkeys([*swaps, *want, mine]))


def _remembered(db: Db, key: str, since: int) -> list[Listing]:
    """Объявления, собранные раньше: описания уже в базе, запрос не нужен."""
    return [Listing(source=key, ext_id=r["ext_id"], title=r["title"], url=r["url"], price=r["price"], currency=r["currency"] or "", city=r["city"] or "",
                    region=r["region"] or "", condition=r["condition"] or "", seller=r["seller"] or "", is_business=bool(r["is_business"]), description=r["description"] or "",
                    images=json.loads(r["images"] or "[]"), published_at=r["published_at"] or "", raw={"user_id": r["seller_id"] or "", "mark": r["mark"] or ""})
            for r in db.candidates(key, None, (0, 0), 5000, since)]


def _own(title: str, mine: str) -> bool:
    """Такая же вещь, как у меня: менять её на себя незачем."""
    model = goods.key(mine)
    return goods.same(title, goods.squash(title), model) if model else compare.relevant(title, mine, [])


def _asked(title: str, want: list[str]) -> tuple[str, bool]:
    """Какое желание отвечает объявлению и точно ли. Хотел 14, а меняют 14 Pro: тоже стоит показать."""
    if exact := next((w for w in want if compare.relevant(title, w, [])), ""):
        return exact, True
    if compare.junk(title):
        return "", False
    return next((w for w in want if (g := match.generation(w)) and g == match.generation(title) and match.variant(w) < match.variant(title)
                 and not compare.accessory(title.lower(), w)), ""), False


def judge(items: Iterable[Listing], market: flip.Items, mine: str, mine_rub: float, want: list[str], fx: Fx, city: str = "") -> dict[str, Any]:
    """Разложить объявления: готовы меняться, можно предложить, магазины. Каждому своя оценка."""
    out: dict[str, Any] = {"ready": [], "silent": [], "shops": [], "refused": 0, "elsewhere": 0}
    prices: dict[tuple[Any, str], dict[str, Any] | None] = {}
    seen: set[Any] = set()
    for item in items:
        again = (norm_text(item.title), item.price, item.seller, item.city)
        if item.uid in seen or again in seen or not compare.for_sale(item.title.lower()) or not cities.fits(city, item):
            continue
        seen |= {item.uid, again}
        asked, same = _asked(item.title, want)
        if (want and not asked) or (not want and (_own(item.title, mine) or compare.junk(item.title, mine))):
            continue
        if not want and barter.GAME.search(item.title) and not barter.GAME.search(mine):
            continue  # диск с игрой на приставку не меняют
        kinds = {kind for kind, _ in flags.find(f"{item.title}\n{item.description}")}
        if kinds & (flags.BAD - {flags.BROKEN}):
            continue  # чужое, копию и половину комплекта на свою вещь не меняют
        offer = terms(item)
        if offer.stance == barter.NO:
            out["refused"] += 1
            continue
        level = barter.fit(offer, mine, item.title)
        if not want and level not in (barter.EXACT, barter.FITS, barter.ANY):
            out["elsewhere"] += offer.stance == barter.YES
            continue
        ask = fx.to_rub(item.price, item.currency)
        key = flip.item_key(item)
        if key[0] and key not in prices:
            prices[key] = usual(market, item.title, loose=False)
        value = None if flags.BROKEN in kinds else prices.get(key)  # сломанное обычной цены не стоит
        surcharge = amount_rub(offer, item, fx)
        deal = settle(mine_rub, ask, value["rub"] if value else None, offer.pay, surcharge)
        if deal["kind"] != "unknown" and deal["value_rub"] < CRUMB * mine_rub:
            continue
        row = {"uid": item.uid, "asked": asked, "same": same or not want, "level": level, "wants": offer.wants, "strict": offer.strict, "side": offer.pay, "amount_rub": round(surcharge),
               "quote": offer.quote, "known": value["count"] if value else 0, "deal": deal}
        out["ready" if offer.stance == barter.YES else "shops" if offer.stance == barter.SHOP or item.is_business else "silent"].append(row)
    for rows, most in ((out["ready"], SHOW), (out["silent"], SHOW_SILENT), (out["shops"], SHOW_SHOPS)):
        rows.sort(key=lambda r: (not r["same"], barter.LEVELS.index(r["level"]) if r["level"] else 0, r["deal"]["kind"] == "unknown", r["deal"]["far"], r["deal"]["odd"], -r["deal"]["gain_rub"]))
        del rows[most:]
    return out


def run(cfg: Config, db: Db, fx: Fx, fetcher: Fetcher, relay: Relay | None, mine: str, want: list[str], keys: list[str],
        mine_rub: float | None = None, city: str = "", note: Callable[[str], None] = lambda text: None) -> dict[str, Any]:
    """Поиск обмена. mine_rub: своя оценка вещи, без неё берём обычную цену с площадок."""
    fx.rates()  # один запрос курсов до параллельных потоков
    got: dict[str, dict[str, Listing]] = {key: {} for key in keys}
    fails: dict[str, str] = {}
    quit_now, lock = threading.Event(), threading.Lock()
    channel = "relay" if cfg.avito_channel == "auto" and not cfg.proxies else cfg.avito_channel

    def pull(key: str) -> None:
        src = sources.REGISTRY[key]
        for text in queries(src.country, mine, want):
            if quit_now.is_set():
                return
            search = sources.simple_search(key, text, LIMIT, city_id=cities.city_id(city, key), city=cities.latin(city))
            search.swap = True
            try:
                for item in itertools.islice(sources.fetch(key, fetcher, search, relay=relay, channel=channel), LIMIT):
                    with lock:
                        got[key][item.uid] = item
            except Exception as exc:
                if "пустой ответ" in str(exc):  # по редким словам ничего нет, это не отказ
                    continue
                fails[key] = str(exc)[:200] or type(exc).__name__
                return  # площадка закрылась: остальными запросами её не мучаем

    pool = ThreadPoolExecutor(max_workers=6)
    jobs = {pool.submit(pull, key): key for key in keys}
    try:
        for job in as_completed(jobs, timeout=float((cfg.http or {}).get("compare_deadline") or DEADLINE)):
            key = jobs[job]
            job.result()
            note(f"{sources.REGISTRY[key].title}: {'не ответила' if key in fails and not got[key] else 'ответила'}")
    except TimeoutError:
        for job, key in jobs.items():
            if not job.done():
                fails.setdefault(key, "не успела ответить")
    finally:
        quit_now.set()
        pool.shutdown(wait=False, cancel_futures=True)

    items: list[Listing] = []
    market: flip.Items = []
    since = max(fresh_since(cfg.match.get("max_age_days")), int(time.time()) - OLD_DAYS * 86400)
    for key in keys:
        with lock:
            fresh = dict(got[key])
        if fresh or key not in fails:
            sites.note(db, key, len(fresh))
        else:
            sites.note(db, key, 0, fails[key])
        live = hidden.clean(db, fresh.values())
        for item in live:
            db.upsert_listing(item.to_row(), norm_text(item.title), fx.to_rub(item.price, item.currency))
        old = hidden.clean(db, (x for x in _remembered(db, key, since) if x.uid not in fresh))
        items += [*live, *old]
        market += [(x, rub) for x in (*live, *old) if (rub := fx.to_rub(x.price, x.currency)) and not compare.junk(x.title)]
    guess = usual(market, mine)
    price = mine_rub or (guess["rub"] if guess else 0)
    out = judge(items, market, mine, price, want, fx, city)
    for group in ("ready", "silent", "shops"):
        out[group] = [{**row, "lot": listing_dict(found)} for row in out[group] if (found := db.get_listing(row["uid"]))]
    return {**out, "mine": {"title": mine, "rub": round(price), "own": bool(mine_rub), "usual": guess}, "want": want, "city": city, "word": WORDS.get(sources.REGISTRY[keys[0]].country, ("trade",))[0],
            "sources": [{"source": key, "count": len(got[key]), "error": fails.get(key, "")} for key in keys]}


def recount(rows: list[dict[str, Any]], mine_rub: float) -> list[dict[str, Any]]:
    """Те же объявления с другой оценкой своей вещи, без нового поиска."""
    return [settle(mine_rub, r["ask_rub"] or None, r["value_rub"] or None, r["side"], r["amount_rub"]) for r in rows]

