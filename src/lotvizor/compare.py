"""Живое сравнение цен по площадкам: один запрос, все рынки, лучшие связки."""
from __future__ import annotations

import functools
import re
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, TimeoutError, as_completed
from typing import Any

from . import auto, cities, flip, match, routes, sources
from .analysis import listing_dict, median
from .config import Config
from .db import Db
from .fx import Fx
from .http_client import Fetcher
from .models import Listing
from .normalize import norm_text, title_has
from .relay import Relay
from .sources.olx import SITES as OLX_SITES

LIMIT = 50
CITY_LIMIT = 200   # город отбираем сами: берём больше, чтобы хоть что-то осталось
DEEP_LIMIT = 400   # OLX листаем дальше, пока подходящих мало: среди «iphone 16» почти все Pro
DEEP_SECONDS = 25  # но не дольше этого: площадку ждут остальные
SHOW = 40          # сколько дешёвых объявлений отдаём с площадки: страница фильтрует их сама
MIN_SAMPLE = 3     # меньше объявлений: связку не считаем, это не рынок
OUTLIER = 0.4      # дешевле 40% опорной цены: аксессуар, запчасть или приманка
MARKET_GAP = 0.25  # вчетверо дешевле других стран: это уже другой товар, а не выгода
CEILING = 3        # втрое дороже обычного: комплект, опечатка или другой товар
TOO_GOOD = 1.0     # маржа от 100% почти всегда значит, что сравнили разные товары
ACCESSORIES = ("чехол", "чехл", "стекло", "запчаст", "дисплей", "шлейф", "копия", "ремонт", "коробка от",
               "etui", "szkło", "hülle", "schutz", "case", "cover", "husa", "folie",
               "capa", "pelicula", "калъф", "протектор", "backcover", "defekt", "uszkodzon", "funda", "coque", "custodia", "hoesje", "skal", "deksel", "tok ", "maska", "obal", "baterija", "οθόνη",
               "bontott", "ケース", "フィルム", "케이스", "كفر", "جراب", "ốp lưng", "for parts", "i buy", "we buy",
               "cash for", "аккаунт", "подписк", "аренд", "прокат",
               # OLX.uz: узбекская латиница и русские слова латиницей
               "chexol", "g'ilof", "gʻilof", "g‘ilof", "steklo", "zapchast", "displey",
               # сломанный «на запчасти»: цена не про рабочий товар и тянет обычную цену вниз
               "донор", "не включается", "bastler", "kaputt", "na części", "na czesci", "pièces", "pieces",
               "ricambi", "onderdelen", "kapot", "broken", "rotto", "cassé", "za části", "за части",
               "na díly", "pentru piese", "alkatrész")
# латинского «display» в списке нет: на европейских площадках так пишут про сам товар («Retina Display»),
# а экран на замену там почти всегда «Display für iPhone 13», это ловит made_for
# не продажа: «куплю» и «ищу» (цена тут желание покупателя), муляж и подделка
NOT_FOR_SALE = ("wanted", "куплю", "скупка", "скупаю", "выкуп", "ищу ", "sotib olaman", "sotib olamiz", "kupię",
                "szukam", "suche ", "compro ", "achète", "hledám", "zoek ", "söker", "kjøper", "køber",
                "муляж", "реплика", "дубликат", "dummy", "fake", "replica",
                # Craigslist и Kijiji: «WTB»; узбекская кириллица и казахский: «куплю». «looking for» не берём: «looking for quick sale»
                "wtb ", "want to buy", "сотиб оламан", "сатып аламын", "сатып алам ")

DEADLINE = 60      # сек: дольше не ждём одну площадку, показываем то, что уже пришло


_ALPHABET = re.compile(r"[a-zа-яёα-ωà-ÿąćęłńśźżăâîșț]", re.I)


def _word_rx(word: str) -> str:
    body = re.escape(word.strip())
    if not _ALPHABET.match(word):
        return body  # японский, корейский, арабский: там слова пишут слитно
    return rf"(?<!\w){body}" + (r"(?!\w)" if word.endswith(" ") else "")


@functools.lru_cache(maxsize=256)
def _accessory_rx(query: str) -> re.Pattern[str] | None:
    """Слова аксессуаров с начала слова: «obal» не должен находиться в «Global version», «case» в «showcase»."""
    parts = [_word_rx(w) for w in ACCESSORIES if w not in query]  # ищут сам чехол: такие не отбрасываем
    return re.compile("|".join(parts), re.I) if parts else None


_NOT_FOR_SALE = re.compile("|".join(map(_word_rx, NOT_FOR_SALE)), re.I)


_FOR = {"для", "for", "под", "на", "für", "pour", "para", "per", "do", "voor"}


def made_for(title: str, query: str) -> bool:
    """«Насадка для Dyson Airwrap», «Ремешок для Apple Watch»: перед товаром из запроса стоит «для»."""
    first = norm_text(query).split()[:1]
    if not first:
        return False
    words = re.findall(r"\w+", title.lower().replace("ё", "е"))
    if not _FOR.intersection(words[1:]) and "uchun" not in words:
        return False  # нет ни «для», ни «for»: дальше не смотрим, это половина времени сравнения
    at = next((i for i, w in enumerate(words) if norm_text(w).split()[:1] == first), -1)
    if at >= 0 and "uchun" in words[at + 1:]:  # по-узбекски «для» стоит после: «Dyson uchun nasadka»
        return True
    return at > 1 and words[at - 1] in _FOR  # «для» в самом начале («Для iPhone 13 …») не считаем


# «iPhone 13 + чехол», «mit Hülle», «со стеклом и чехлом»: чехол в придачу к телефону;
# «без ремонта», «не ремонтировался»: про сам телефон. Такие слова аксессуаром не считаем
_BUNDLED = re.compile(r"(?:\+|&|(?<!\w)(?:и|с|со|без|не|mit|inkl|incl|with|and|und|ohne|kein\w*|no|plus|nicht|not|nie|pas|non|niet|в\s+комплекте))"
                      r"[\s.,:]*$")
_AFTER = re.compile(r"^\w*[\s,]*(?:в\s+подарок|подарок|бесплатно|в\s+комплекте|цел|без\s+цара|не\s+бит|не\s+разбит"
                    r"|ok(?!\w)|intakt|gratis|free|inclusive|included|dazu)")


def accessory(title: str, query: str) -> bool:
    """Чехол, стекло, запчасть к товару из запроса, если запрос не про них самих."""
    low = title.lower()
    rx = _accessory_rx(query.lower())
    for m in rx.finditer(low) if rx else ():
        if _BUNDLED.search(low[max(0, m.start() - 16):m.start()]) or _AFTER.match(low[m.end():m.end() + 30]):
            continue  # чехол в придачу или «без ремонта»: объявление про сам товар
        return True
    return made_for(title, query)


def for_sale(title: str) -> bool:
    """Объявление продаёт товар, а не ищет его и не продаёт муляж."""
    return not _NOT_FOR_SALE.search(title)


def junk(title: str, query: str = "") -> bool:
    """Не продажа самого товара: «куплю», муляж, чехол, «на запчасти». Для пар перепродажи."""
    return not for_sale(title.lower()) or accessory(title.lower(), (query or "").lower())


# «Скутер, обмен на iPhone 16»: продают скутер. «Обмен» в начале или после модели это сам товар
_SWAP = re.compile(r"(?<!\w)(?:обмен|обмін|меняю|[ao]bmen|almash)", re.I)


def swapped_for(title: str, query: str) -> bool:
    """Модель из запроса названа только как желаемый обмен."""
    swap = _SWAP.search(title)
    if not swap or len(norm_text(title[:swap.start()]).split()) < 2:
        return False
    before = norm_text(title[:swap.start()])
    return not any(word in before for word in norm_text(query).split() if word.isalpha())


def relevant(title: str, query: str, stop: list[str], accessories: bool = False) -> bool:
    if not title_has(title, query):
        return False
    if match.generation(query) and match.variant(title) != match.variant(query):
        return False  # «iphone 13» не должен мешаться с Pro Max
    if match.generation(query) and match.generation(title) not in ("", match.generation(query)):
        return False  # «iPhone 6 16gb» это не iPhone 16
    if swapped_for(title, query):
        return False
    low = title.lower()
    if any(w.lower() in low for w in stop if w) or not for_sale(low):
        return False
    return accessories or not accessory(low, query)


def quartile(prices: list[float]) -> float:
    vals = sorted(prices)
    return vals[len(vals) // 4]


Items = list[tuple[Listing, float]]


def drop_outliers(items: Items) -> Items:
    """Убрать чужое по цене. Опора на дорогую четверть: дешёвых игр к приставке бывает большинство."""
    if not items:
        return []
    vals = sorted(p for _, p in items)
    top = vals[(len(vals) - 1) * 3 // 4]  # при малой выборке не берём единственную заоблачную цену
    kept = [x for x in items if x[1] >= top * OUTLIER]
    med = median([p for _, p in kept]) or 0
    return [x for x in kept if x[1] <= med * CEILING]


def align(markets: dict[str, Items]) -> dict[str, Items]:
    """Рынок, где почти одни аксессуары, виден только рядом с остальными: сверяем с общей ценой."""
    meds = [median([p for _, p in items]) or 0 for items in markets.values() if len(items) >= MIN_SAMPLE]
    common = median(meds) if len(meds) > 2 else max(meds, default=0)
    return {key: [x for x in items if x[1] >= (common or 0) * MARKET_GAP] for key, items in markets.items()}


def summary(items: Items) -> dict[str, Any]:
    prices = sorted(p for _, p in items)
    if not prices:
        return {"count": 0}
    return {"count": len(prices), "min_rub": round(prices[0]), "low_rub": round(quartile(prices)),
            "median_rub": round(median(prices) or 0), "max_rub": round(prices[-1])}


def run(cfg: Config, db: Db, fx: Fx, fetcher: Fetcher, relay: Relay, query: str, keys: list[str],
        stop: list[str] | None = None, weight: float | None = None, accessories: bool = False,
        note: Callable[[str], None] = lambda text: None, city: str = "",
        towns: dict[str, str] | None = None) -> dict[str, Any]:
    fx.rates()  # один запрос курсов до параллельных потоков

    def town(key: str) -> str:
        """Город площадки: свой для её страны, если задан, иначе общий."""
        return (towns or {}).get(sources.REGISTRY[key].country, city)

    def pull(key: str) -> list[Listing]:
        city = town(key)
        native = cities.city_id(city, key)
        local = not native and cities.filters(city, key)
        deep = key in OLX_SITES
        first = CITY_LIMIT if local else LIMIT
        search = sources.simple_search(key, query, DEEP_LIMIT if deep else first, city_id=native,
                                       city=cities.latin(city))
        channel = cfg.avito_channel
        if channel == "auto" and not cfg.proxies:
            channel = "relay"
        offers = sources.fetch(key, fetcher, search, relay=relay, channel=channel)
        if not deep:
            return list(offers)
        found: list[Listing] = []
        good, stop_at = 0, time.monotonic() + DEEP_SECONDS
        try:
            for item in offers:
                found.append(item)
                good += relevant(item.title, query, stop or [], accessories) and cities.fits(city, item)
                if len(found) >= first and (good >= SHOW or time.monotonic() > stop_at):
                    break
        except Exception:
            if not found:
                raise  # следующая страница не открылась: показываем то, что уже есть
        return found

    markets: list[dict[str, Any]] = []
    rows: dict[str, dict[str, Any]] = {}
    pools: dict[str, Items] = {}
    seen: Counter[str] = Counter()
    for key in keys:
        src, place = sources.REGISTRY[key], town(key)
        rows[key] = {"source": key, "title": src.title, "country": src.country,
                     "currency": src.currency, "count": 0, "error": "", "items": [], "flips": [],
                     "city": not place or cities.filters(place, key), "town": place}
        markets.append(rows[key])

    def take(key: str, found: list[Listing]) -> None:
        good = []
        once: set[Any] = set()
        for item in found:
            # то же объявление дважды (поднятое платно или выложенное заново) не должно считаться за два
            again = {item.uid, (norm_text(item.title), item.price, item.city, item.seller)}
            if once & again:
                continue
            once |= again
            rub = fx.to_rub(item.price, item.currency)
            if not rub or not relevant(item.title, query, stop or [], accessories):
                continue
            if item.city:
                seen[item.city] += 1  # куда ещё посмотреть, если в городе пусто
            if cities.fits(town(key), item):
                good.append((item, rub))
        pools[key] = drop_outliers(good)

    def settle(key: str, job: Any) -> None:
        title = sources.REGISTRY[key].title
        try:
            found = job.result()
        except Exception as exc:
            rows[key]["error"] = str(exc)[:200]
            note(f"{title}: не ответила")
            return
        take(key, found)
        note(f"{title}: ответила")

    # ждём площадки по мере ответа; зависшую не ждём дольше дедлайна, она не держит остальные
    deadline = float((cfg.http or {}).get("compare_deadline") or DEADLINE)
    pool = ThreadPoolExecutor(max_workers=6)
    jobs = {pool.submit(pull, key): key for key in keys}
    handled: set[str] = set()
    try:
        for job in as_completed(jobs, timeout=deadline):
            settle(jobs[job], job)
            handled.add(jobs[job])
    except TimeoutError:
        for job, key in jobs.items():
            if key in handled:
                continue
            if job.done():
                settle(key, job)
            else:
                rows[key]["error"] = f"не ответила за {round(deadline)} с"
                note(f"{sources.REGISTRY[key].title}: не ответила вовремя")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    pools = align(pools)
    for row in markets:
        clean = sorted(pools.get(row["source"], []), key=lambda x: x[1])
        row.update(summary(clean))
        for item, rub in clean:
            db.upsert_listing(item.to_row(), norm_text(item.title), rub)
        row["items"] = [listing_dict(db.get_listing(item.uid)) for item, _ in clean[:SHOW]]
        row["flips"] = [{"lot": listing_dict(db.get_listing(item.uid)), "deal": deal}
                        for item, deal in flip.find(clean, {})]  # чистая разница, расходы вычтет страница

    ready = [m for m in markets if m["count"] >= MIN_SAMPLE]
    # странице нужны все расходы: какие вычитать, пользователь решает галочками уже после поиска
    econ = {k: v for k, v in (cfg.econ or {}).items() if k not in ("count", "auto", "duty_pct")}
    links = []
    for buy in ready:
        for sell in ready:
            if buy is sell or buy["source"][:6] == sell["source"][:6] == "vinted":
                continue  # Vinted показывает одни и те же вещи в разных странах
            deal = routes.best(buy["low_rub"], "RUB", sell["median_rub"], "RUB", buy["source"],
                               sell["source"], fx, econ, cfg.routes, weight)
            if deal:
                links.append({"buy": buy["source"], "sell": sell["source"], "deal": {**deal.as_dict(), "auto_shipping": auto.shipping(buy["country"], sell["country"], fx, weight),
                                       "auto_duty": auto.duty(buy["country"], sell["country"], deal.buy_rub, fx)},
                              "doubtful": deal.margin >= TOO_GOOD})
    links.sort(key=lambda x: (x["deal"]["profit_rub"] <= 0, x["doubtful"],
                              -x["deal"]["profit_rub"]))
    return {"query": query, "city": city, "cities": [c for c, _ in seen.most_common(8)], "markets": markets, "links": links[:60]}
