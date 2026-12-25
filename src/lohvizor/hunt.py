"""Охота: из свежих объявлений площадки оставить те, что можно перепродать там же с нужной прибылью."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from . import compare, consoles, flip, goods, hidden, life, match, sections
from .config import Config
from .db import Db, fresh_since
from .fx import Fx
from .models import Listing
from .normalize import norm_text
from .sources import REGISTRY

NO_HUNT = "В магазинах охотиться не за чем: свою вещь там не продать. Добавь доску объявлений, например Avito."


def fitting(cfg: Config, db: Db, fx: Fx, source: str, items: list[Listing], query: str, stop: list[str],
            gain_rub: float, wanted: Callable[[Listing], bool]) -> dict[str, dict[str, Any]]:
    """{uid: оценка}, самые выгодные первыми. Рынок: эта выдача и собранное раньше."""
    pool = {x.uid: (x, rub) for x, rub in sections.known(db, source, fresh_since(cfg.match.get("max_age_days")))
            if compare.relevant(x.title, query, stop)}
    items = hidden.clean(db, items)
    for item in items:
        rub = fx.to_rub(item.price, item.currency)
        if rub and compare.relevant(item.title, query, stop, year=compare.made(item)):
            db.upsert_listing(item.to_row(), norm_text(item.title), rub)  # рынок копится от обхода к обходу
            pool[item.uid] = (item, rub)
    if REGISTRY[source].retail:
        return {}  # в сетевой магазин свою вещь не продать
    market = flip.sound(consoles.only(list(pool.values()), query))
    # «iphone»: рынок из разных моделей. Объявлению без распознанной модели (XR, SE) сравниваться не с кем
    mixed = not match.generation(query)
    # «playstation 5»: Portal — другое устройство, его цена пула консолей не касается
    asked = goods.key(query.strip())
    family = asked[0].partition(":")[0] if asked else ""

    def same_family(title: str) -> bool:
        key = goods.key(title)
        return not key or not family or key[0].partition(":")[0] == family

    flat = {x.uid: goods.squash(x.title) for x, _ in market}
    groups: dict[Any, flip.Items] = {}

    def like(item: Listing) -> flip.Items:
        # по запросу «iphone» приходят разные модели, сравнивать их между собой нельзя
        key = goods.key(item.title) if mixed else ()
        if key not in groups:
            keep = [p for p in market if not key or goods.same(p[0].title, flat[p[0].uid], key)]
            groups[key] = compare.drop_outliers([p for p in keep if mixed or same_family(p[0].title)])
        return groups[key]

    speed, bias = life.Pace(db, source, query), life.bias(db)
    # цена продажи общая на товар: без этого одна модель советовала 75, 96 и 103 тысячи
    sells = flip.sell_map(((i, 0.0) for i in items), market)
    out = {}
    for item in items:
        if item.uid not in pool or not wanted(item) or (mixed and not goods.key(item.title)):
            continue
        near = like(item)
        if all(x.uid != item.uid for x, _ in near):
            continue  # сломан или цена совсем чужая: это другой товар или приманка
        deal = flip.estimate(item, pool[item.uid][1], near, cfg.econ or {}, sell=sells.get(flip.item_key(item)))
        deal = deal and life.honest(deal, speed.of(item.title), bias)
        # слабую оценку шлём, только если товар подозрительно дёшев: такое проверяют глазами
        if deal and not flip.stub(item, pool[item.uid][1], deal["sell_rub"]) and deal["profit_rub"] >= gain_rub and (deal["trust"] != "low" or deal["doubtful"]):
            out[item.uid] = {**deal, **flip.offer(deal["buy_rub"], deal["sell_rub"], deal["fees_rub"] + deal["reserve_rub"] + deal["shipping_rub"])}
    return dict(sorted(out.items(), key=lambda x: (x[1]["doubtful"], -x[1]["profit_rub"])))
