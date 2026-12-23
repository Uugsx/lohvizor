"""«Мой склад»: что куплено, сколько вложено, что заработано и что залежалось."""
from __future__ import annotations

import time
from typing import Any

from . import flip, sections
from .db import Db, fresh_since
from .models import Listing

DAY = 86400
STALE_DAYS = 21  # лежит дольше: пора снижать цену


def rows(db: Db, max_age_days: float | None) -> list[dict[str, Any]]:
    """Сделки с прибылью, сроком и нынешней ценой похожих."""
    now, markets = time.time(), {}
    out = []
    for r in db.deals(10_000):
        row = dict(r)
        spent = (r["buy_rub"] or 0) + (r["extra_rub"] or 0)
        row["profit_rub"] = r["sell_rub"] - spent if r["status"] == "sold" and r["buy_rub"] and r["sell_rub"] else None
        row["days"] = row["now_rub"] = None
        row["stale"] = False
        if r["status"] in ("bought", "sold"):
            since = r["bought_at"] or r["created"]
            until = (r["sold_at"] or r["updated"]) if r["status"] == "sold" else now
            row["days"] = max(0, int((until - since) / DAY))
        if r["status"] == "bought":
            row["stale"] = row["days"] >= STALE_DAYS
            if r["source"]:
                if r["source"] not in markets:
                    markets[r["source"]] = flip.sound(sections.known(db, r["source"], fresh_since(max_age_days)))
                item = Listing(source=r["source"], ext_id=r["uid"].partition(":")[2], title=r["title"] or "", url="", city=r["city"] or "")
                near = flip.same_model(markets[r["source"]], item.title)
                deal = flip.estimate(item, spent or 1, near, {}) if near else None
                row["now_rub"] = deal["sell_rub"] if deal else None
        out.append(row)
    return out


def summary(deals: list[dict[str, Any]]) -> dict[str, Any]:
    month = time.time() - 30 * DAY
    mine = [d for d in deals if d["status"] == "bought"]
    sold = [d for d in deals if d["profit_rub"] is not None]
    spent = sum((d["buy_rub"] or 0) + (d["extra_rub"] or 0) for d in sold)
    earned = sum(d["profit_rub"] for d in sold)
    return {"count": len(mine), "invested_rub": sum((d["buy_rub"] or 0) + (d["extra_rub"] or 0) for d in mine),
            "stale": sum(d["stale"] for d in mine), "sold": len(sold), "earned_rub": earned,
            "month_rub": sum(d["profit_rub"] for d in sold if (d["sold_at"] or d["updated"]) >= month),
            "margin": earned / spent if spent else None,
            "days": round(sum(d["days"] for d in sold) / len(sold)) if sold else None}
