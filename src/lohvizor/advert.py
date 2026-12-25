"""Объявление для своей вещи: название, цены по похожим и о чём в таких объявлениях пишут."""
from __future__ import annotations

import re
from typing import Any

from . import compare, flip, life, sections
from .db import Db, fresh_since
from .normalize import norm_text
from .sources import REGISTRY, of_country

START = 1.05       # запас на торг
MIN_TEXTS = 5      # меньше описаний: советовать, о чём писать, не по чему
COMMON = 0.25      # об этом пишет хотя бы каждый четвёртый
MAX_TITLE = 50     # длиннее Avito обрежет
TOPICS = (("состояние аккумулятора", r"акб|аккумулятор|батаре|battery"), ("есть ли коробка", r"короб|\bbox\b"), ("есть ли чек", r"\bчек|receipt"),
          ("гарантия", r"гаранти|warranty"), ("что в комплекте", r"комплект|в подарок"), ("был ли ремонт", r"вскрыв|ремонт|repair"),
          ("царапины и сколы", r"царапин|скол|потерт|потёрт|scratch"), ("размеры", r"размер|см\b|size"))
_NOISE = re.compile(r"(?i)\b(обмен\w*\s+не\s+(?:интерес\w+|предлаг\w+|нуж\w+)|не\s+обмен\w*|(?:без\s+)?торг\w*(?:\s+(?:уместен|возможен|есть|у\s+капота|при\s+осмотре))?|срочно|обмен|недорого|дёшево|дешево"
                    r"|продам|продаю|идеал\w*|отличн\w+ состояни\w*|urgent)\b")
_KEEP = re.compile(r"[^\w\s.,/+()\"'%№×°″′*:&-]")  # «АКБ 100%», «2×1.5 м», «№5», «13″»: без знака теряется смысл


def title(text: str) -> str:
    """Название без криков чужого продавца."""
    clean = " ".join(_KEEP.sub(" ", _NOISE.sub(" ", text)).split()).strip(" ,.-/")
    return clean if len(clean) <= MAX_TITLE else clean[:MAX_TITLE].rsplit(" ", 1)[0].strip(" ,.-/")


def draft(db: Db, uid: str, home: str, max_age_days: float | None = None) -> dict[str, Any] | None:
    """None, если такой вещи на складе нет."""
    row = next((r for r in db.deals(10_000) if r["uid"] == uid), None)
    if not row:
        return None
    boards = [k for k in of_country(home) if not REGISTRY[k].retail]
    source = row["source"] if row["source"] and not REGISTRY[row["source"]].retail else boards[0] if boards else "avito"
    name = title(row["title"] or "") or (row["title"] or "")[:MAX_TITLE]
    pool = flip.sound(sections.known(db, source, fresh_since(max_age_days)))
    pool = [p for p in pool if p[0].uid != uid]
    near = flip.same_model(pool, name) or [p for p in pool if name and compare.relevant(p[0].title, name, [])]
    size = flip.memory(name)
    same = [p for p in near if flip.memory(p[0].title) == size] if size else []
    near = compare.drop_outliers(same if len(same) >= flip.MIN_LIKE else near)
    out: dict[str, Any] = {"title": name, "source": source, "city": row["city"] or "", "count": len(near), "topics": [],
                           "quick_rub": None, "fair_rub": None, "start_rub": None}
    prices = flip.market_prices(near)
    if len(prices) >= flip.MIN_LIKE:
        gone = life.Pace(db, source).price(name) or float("inf")  # по сколько такие уже ушли
        fair = min(flip.market_sell(near) or 0, gone)
        out.update(fair_rub=round(fair), quick_rub=round(min(prices[len(prices) // 4], fair)), start_rub=round(fair * START))
    texts = [norm_text(x.description) for x, _ in near if x.description]
    if len(texts) >= MIN_TEXTS:
        out["topics"] = [name for name, rx in TOPICS if sum(bool(re.search(rx, t)) for t in texts) >= COMMON * len(texts)]
    return out
