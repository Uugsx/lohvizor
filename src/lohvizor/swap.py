"""Обмен: кто готов меняться, подходит ли ему моя вещь, кто кому сколько доплачивает и выгодно ли это.

Ищем с двух сторон. «Хочу iPhone 15»: у кого он есть и кто не против обмена. «Отдаю PS5»: кто пишет, что ищет PS5.
Обе вещи оцениваем по обычной цене на той же площадке, поэтому доплата видна сразу, до переписки.
"""
from __future__ import annotations

import itertools
import json
import re
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from typing import Any

from . import barter, cities, compare, flags, flip, goods, hidden, match, sites, sources
from .analysis import listing_dict, median
from .config import Config
from .db import Db, fresh_since
from .fx import Fx
from .http_client import Fetcher
from .models import Listing
from .normalize import is_car, norm_text, published_ts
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
STALE_DAYS = 60   # выложено раньше: вещь чаще уже ушла, а объявление забыли
ODD_PRICE = 5     # своя оценка в столько раз дальше обычной цены: похоже на лишний или потерянный ноль
SHOW, SHOW_SILENT, SHOW_SHOPS = 80, 30, 12
GROUPS = {"ready": SHOW, "other": SHOW_SILENT, "silent": SHOW_SILENT, "shops": SHOW_SHOPS, "crumbs": SHOW}
DEADLINE = 90
TICK = 0.3  # сек: так часто смотрим, не нажали ли «Остановить»

# каким словом ищут обмен в стране; в остальных хватает английского
WORDS = {**dict.fromkeys(("RU", "KZ", "KG", "TJ", "BY", "TM", "AZ", "AM", "GE", "MD"), ("обмен",)), "UZ": ("обмен", "obmen"), "UA": ("обмін", "обмен"),
         "PL": ("zamiana",), "RO": ("schimb",), "BG": ("бартер",), "PT": ("troca",), "BR": ("troca",), "DE": ("tausch",), "AT": ("tausch",), "CH": ("tausch",),
         "FR": ("échange",), "BE": ("échange",), "ES": ("cambio",), "MX": ("cambio",), "AR": ("permuto",), "CL": ("permuto",), "CO": ("cambio",), "IT": ("scambio",),
         "TR": ("takas",), "LT": ("keičiu",), "LV": ("maiņa",), "EE": ("vahetan",), "CZ": ("vyměním",), "SK": ("vymením",), "HR": ("zamjena",), "SI": ("menjam",), "RS": ("zamena",)}


# письмо продавцу на языке его страны: вопрос, доплачу я, доплатят мне, поровну, фото
LETTERS = {
    "EN": ("Hi! Would you trade your {theirs} for my {mine}?", "I can add {sum}.", "With {sum} on top from you.", "Straight swap.", "I can send photos."),
    "DE": ("Hallo! Würden Sie Ihr Angebot „{theirs}“ gegen mein {mine} tauschen?", "Ich zahle {sum} dazu.", "Mit {sum} Aufpreis von Ihnen.", "Tausch ohne Aufpreis.", "Fotos schicke ich gern."),
    "PL": ("Dzień dobry! Czy zamieni Pan/Pani {theirs} na mój {mine}?", "Dopłacę {sum}.", "Z dopłatą {sum} z Pana/Pani strony.", "Zamiana bez dopłat.", "Mogę wysłać zdjęcia."),
    "FR": ("Bonjour ! Accepteriez-vous d'échanger votre {theirs} contre mon {mine} ?", "J'ajoute {sum}.", "Avec {sum} de votre part.", "Échange sans complément.", "Je peux envoyer des photos."),
    "ES": ("¡Hola! ¿Cambiaría su {theirs} por mi {mine}?", "Añado {sum}.", "Con {sum} por su parte.", "Cambio sin dinero de por medio.", "Puedo enviar fotos."),
    "IT": ("Salve! Scambierebbe il suo {theirs} con il mio {mine}?", "Aggiungo {sum}.", "Con {sum} da parte sua.", "Scambio alla pari.", "Posso inviare foto."),
    "PT": ("Olá! Trocaria o seu {theirs} pelo meu {mine}?", "Acrescento {sum}.", "Com {sum} da sua parte.", "Troca direta.", "Posso enviar fotos."),
    "RO": ("Bună ziua! Ați schimba {theirs} cu {mine}?", "Ofer diferență {sum}.", "Cu diferență {sum} din partea dvs.", "Schimb fără diferență.", "Pot trimite poze."),
    "UA": ("Вітаю! Цікавить обмін: мій {mine} на ваш {theirs}.", "Доплачу {sum}.", "З вашою доплатою {sum}.", "Пропоную без доплат.", "Надішлю фото."),
}
_TONGUE = {**dict.fromkeys(("AT", "CH"), "DE"), "BE": "FR", **dict.fromkeys(("MX", "AR", "CL", "CO"), "ES"), "BR": "PT", "MD": "RO"}
_RUSSIAN = ("RU", "KZ", "KG", "TJ", "BY", "TM", "AZ", "AM", "GE", "MD", "UZ")


def letter(country: str) -> tuple[str, ...]:
    """Заготовка письма для продавца этой страны. Пусто: пишем по-русски, этот текст у страницы и бота свой."""
    return () if country in _RUSSIAN else LETTERS.get(_TONGUE.get(country, country), LETTERS["EN"])


def wishes(text: str) -> list[str]:
    return list(dict.fromkeys(w for part in text.replace(";", ",").replace("\n", ",").split(",") if len(norm_text(w := part.strip())) > 1))


def wanted(text: str) -> list[str]:
    """«iPhone 15, MacBook Air»: несколько желаний через запятую."""
    return wishes(text)[:MAX_WANTED]


_ASK = re.compile(r"^(?P<mine>.+?)\s+(?:на|for|взамен\s+на|->|→|=>)\s+(?P<want>.+)$", re.I)


def split_ask(text: str) -> tuple[str, str]:
    """«iphone 13 128 на iphone 15» -> что отдаю и что хочу. Без «на»: готов на любое."""
    text = re.sub(r"^\s*(?:обмен\w*|обмін\w*|(?:об|по)?меняю|obmen\w*|swap|trade)\s*:?\s+", "", text, flags=re.I).strip()
    found = _ASK.match(text)
    return (found["mine"].strip(), found["want"].strip()) if found else (text, "")


def usual(items: flip.Items, title: str, loose: bool = True) -> dict[str, Any] | None:
    """Обычная цена вещи: та же модель и память, без сломанных, копий и чужих цен.
    loose: модель не распознана или таких мало, тогда подойдёт всё, что отвечает словам."""
    model, near = goods.key(title), []
    if model:
        near = [p for p in items if goods.same(p[0].title, goods.squash(p[0].title), model)]
    if len(near) < MIN_PRICES and loose:
        near = [p for p in items if compare.relevant(p[0].title, title, [])]
    if len(near) < MIN_PRICES and loose and is_car(title):  # год чаще в отдельном поле, соседний год почти в ту же цену
        name, year = compare.exact_year(title)
        near = [p for p in items if compare.relevant(p[0].title, name, []) and p[1] >= compare.CAR_FLOOR
                and (not year or any(abs(y - year) <= 1 for y in compare.title_years(p[0].title) or [compare.made(p[0])]))]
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
        return {"kind": "unknown", "pay_rub": 0, "gain_rub": 0, "ask_rub": round(ask or 0), "value_rub": round(worth), "named": False, "odd": False, "clash": False, "far": False, "guess": False}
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
            "value_rub": round(worth), "named": named, "odd": gain > GREAT * worth, "clash": clash, "far": abs(paid) > FAR * max(theirs, mine),
            "guess": not ask and not named}  # цены в объявлении нет: доплата прикинута по рынку


def terms(item: Listing) -> barter.Offer:
    return barter.read(item.title, item.description, item.is_business, bool((item.raw or {}).get("swap")))


def amount_rub(offer: barter.Offer, item: Listing, fx: Fx) -> float:
    cur = offer.currency or item.currency or sources.REGISTRY[item.source].currency
    return fx.to_rub(offer.amount, cur) or 0.0 if offer.amount else 0.0


def suits(item: Listing, mine: str) -> bool:
    """Для слежения: продавец меняется, и моя вещь ему подходит или он открыт к вариантам."""
    offer = terms(item)
    return offer.stance == barter.YES and barter.fit(offer, mine, item.title) in (barter.EXACT, barter.FITS, barter.ANY)


def words_of(key: str) -> tuple[str, ...]:
    """Какими словами ищут обмен на этой площадке."""
    return WORDS.get(sources.REGISTRY[key].country, ("trade",))


def watch_texts(query: str, mine: str, key: str) -> list[str]:
    """Что спросить у площадки по слежению. Без желания ищем всеми словами страны: «обмен iPhone 13» и «obmen iPhone 13»."""
    return [f"{word} {mine}" for word in words_of(key)] if anyone(query, mine) else [query]


def quote(db: Db, fx: Fx, item: Listing, mine: str) -> dict[str, Any]:
    """Расчёт для одного объявления по собранным ценам: столько же, сколько показала бы страница."""
    since = max(fresh_since(None), int(time.time()) - OLD_DAYS * 86400)
    market = [(x, rub) for x in _remembered(db, item.source, since) if (rub := fx.to_rub(x.price, x.currency)) and not compare.junk(x.title)]
    own, offer = usual(market, mine), terms(item)
    kinds = {kind for kind, _ in flags.find(f"{item.title}\n{item.description}")}
    value = usual(market, item.title, loose=False) if goods.key(item.title) and flags.BROKEN not in kinds else None
    return settle(own["rub"] if own else 0, fx.to_rub(item.price, item.currency), value["rub"] if value else None, offer.pay, amount_rub(offer, item, fx)) | {"known": bool(value)}


def anyone(query: str, mine: str) -> bool:
    """Слежение без желания: «обмен iPhone 13» ищет всех, кому нужна моя вещь, название тут не важно."""
    word, _, rest = query.partition(" ")
    return rest == mine and any(word in words for words in (*WORDS.values(), ("trade",)))


def queries(country: str, mine: str, want: list[str]) -> list[str]:
    """Что спросить у площадки. Сначала сами обмены, потом цены: если время выйдет, останется главное."""
    swaps = [f"{word} {what}" for what in (*want, mine) for word in WORDS.get(country, ("trade",))]
    return list(dict.fromkeys([*swaps, *want, mine]))


_MARKED = re.compile(r'"swap":\s*true')  # площадка поставила «Обмен» вместо цены


def _remembered(db: Db, key: str, since: int) -> list[Listing]:
    """Объявления, собранные раньше: описания уже в базе, запрос не нужен."""
    return [Listing(source=key, ext_id=r["ext_id"], title=r["title"], url=r["url"], price=r["price"], currency=r["currency"] or "", city=r["city"] or "",
                    region=r["region"] or "", condition=r["condition"] or "", seller=r["seller"] or "", is_business=bool(r["is_business"]), description=r["description"] or "",
                    images=json.loads(r["images"] or "[]"), published_at=r["published_at"] or "",
                    raw={"user_id": r["seller_id"] or "", "mark": r["mark"] or "", **({"swap": True} if _MARKED.search(r["raw"] or "") else {})})
            for r in db.candidates(key, None, (0, 0), 5000, since)]


_TRADE = re.compile(r"^\W*(?:обмен|меняю|обмін|obmen)\w*\s+(?P<own>.*\S)\s+(?:на|for)\s+\S.*$", re.I)


def offered(title: str) -> str:
    """Что отдают: «Обмен Nexia 3 на Cobalt» это Nexia 3."""
    found = _TRADE.match(title)
    return found["own"] if found else title


def stale(item: Listing) -> bool:
    """Выложено давно. Дату не сообщили: не придираемся."""
    at = published_ts(item.published_at)
    return bool(at) and time.time() - at > STALE_DAYS * 86400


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
    out: dict[str, Any] = {**{group: [] for group in GROUPS}, "refused": 0, "elsewhere": 0, "stale": 0}
    prices: dict[tuple[Any, str], dict[str, Any] | None] = {}
    seen: set[Any] = set()
    for item in items:
        again = (norm_text(item.title), item.price, item.seller, item.city)
        if item.uid in seen or again in seen or not compare.for_sale(item.title.lower()) or not cities.fits(city, item):
            continue
        seen |= {item.uid, again}
        asked, same = _asked(offered(item.title), want)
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
        if stale(item):
            out["stale"] += 1
            continue
        crumb = deal["kind"] != "unknown" and deal["value_rub"] < CRUMB * mine_rub
        group = ("other" if want and level == barter.OTHER else "ready") if offer.stance == barter.YES else "shops" if offer.stance == barter.SHOP or item.is_business else "silent"
        row = {"uid": item.uid, "asked": asked, "same": same or not want, "level": level, "wants": offer.wants, "strict": offer.strict, "side": offer.pay, "amount_rub": round(surcharge),
               "quote": offer.quote, "known": value["count"] if value else 0, "deal": deal, "group": group}
        out["crumbs" if crumb else group].append(row)  # другая оценка своей вещи вернёт их на место
    for rows, most in ((out[group], most) for group, most in GROUPS.items()):
        rows.sort(key=lambda r: (not r["same"], barter.LEVELS.index(r["level"]) if r["level"] else 0, r["deal"]["kind"] == "unknown", r["deal"]["far"], r["deal"]["odd"], -r["deal"]["gain_rub"]))
        del rows[most:]
    return out


def run(cfg: Config, db: Db, fx: Fx, fetcher: Fetcher, relay: Relay | None, mine: str, want: list[str], keys: list[str],
        mine_rub: float | None = None, city: str = "", note: Callable[[str], None] = lambda text: None,
        halted: Callable[[], bool] = lambda: False) -> dict[str, Any]:
    """Поиск обмена. mine_rub: своя оценка вещи, без неё берём обычную цену с площадок."""
    fx.rates()  # один запрос курсов до параллельных потоков
    got: dict[str, dict[str, Listing]] = {key: {} for key in keys}
    fails: dict[str, str] = {}
    quit_now, lock = threading.Event(), threading.Lock()
    channel = "relay" if cfg.avito_channel == "auto" and not cfg.proxies else cfg.avito_channel

    def pull(key: str) -> None:
        src = sources.REGISTRY[key]
        for text in queries(src.country, mine, want):
            if quit_now.is_set() or halted():
                return
            search = sources.simple_search(key, text, LIMIT, city_id=cities.city_id(city, key), city=cities.latin(city))
            search.swap = True
            try:
                for item in itertools.islice(sources.fetch(key, fetcher, search, relay=relay, channel=channel), LIMIT):
                    with lock:
                        got[key][item.uid] = item
                    if quit_now.is_set() or halted():
                        return
            except Exception as exc:
                if "пустой ответ" in str(exc):  # по редким словам ничего нет, это не отказ
                    continue
                fails[key] = str(exc)[:200] or type(exc).__name__
                return  # площадка закрылась: остальными запросами её не мучаем

    pool = ThreadPoolExecutor(max_workers=6)
    jobs = {pool.submit(pull, key): key for key in keys}
    try:
        left, until = set(jobs), time.monotonic() + float((cfg.http or {}).get("compare_deadline") or DEADLINE)
        while left and time.monotonic() < until:
            done, left = wait(left, timeout=min(TICK, max(0.0, until - time.monotonic())), return_when=FIRST_COMPLETED)
            if halted():  # «Остановить» не ждёт, пока площадка доделает все запросы
                note("остановлено")
                break
            for job in done:
                key = jobs[job]
                job.result()
                note(f"{sources.REGISTRY[key].title}: {'не ответила' if key in fails and not got[key] else 'ответила'}")
        for job in left:
            fails.setdefault(jobs[job], "не успела ответить")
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
    for group in GROUPS:
        out[group] = [{**row, "lot": listing_dict(found)} for row in out[group] if (found := db.get_listing(row["uid"]))]
    return {**out, "mine": {"title": mine, "rub": round(price), "own": bool(mine_rub), "usual": guess, "odd": bool(mine_rub and guess and not guess["rub"] / ODD_PRICE <= mine_rub <= guess["rub"] * ODD_PRICE)},
            "want": want, "city": city, "city_known": not city or cities.known(city), "word": words_of(keys[0])[0], "letter": letter(sources.REGISTRY[keys[0]].country),
            "sources": [{"source": key, "count": len(got[key]), "error": fails.get(key, "")} for key in keys]}


def recount(rows: list[dict[str, Any]], mine_rub: float) -> list[dict[str, Any]]:
    """Те же объявления с другой оценкой своей вещи, без нового поиска."""
    return [settle(mine_rub, r["ask_rub"] or None, r["value_rub"] or None, r["side"], r["amount_rub"]) for r in rows]

