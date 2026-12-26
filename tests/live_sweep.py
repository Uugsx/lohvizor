"""Прогон 50 разных запросов по живым площадкам перед выпуском: python -m tests.live_sweep (около двух минут).

Не тест: площадки меняются. Смотреть глазами, где мало нашлось, где странная обычная цена и что лежит в начале списка.
"""
from __future__ import annotations

import pathlib
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from lohvizor import compare
from lohvizor.db import Db
from lohvizor.fx import Fx
from lohvizor.http_client import Fetcher
from tests.test_smoke import make_cfg

QUERIES = {
    "olx": ["samsung s23 ultra", "redmi note 13", "airpods pro 2", "macbook air m2", "монитор 27", "холодильник samsung",
            "стиральная машина lg", "диван угловой", "коляска", "chevrolet cobalt"],
    "olx_kz": ["айфон 15 про макс", "ноутбук lenovo", "ps4", "телевизор 55", "кондиционер", "велосипед", "шуруповерт makita",
               "toyota camry 70", "зимние шины r16", "кроссовки nike 42"],
    "olx_ua": ["xiaomi 13", "ipad air", "rtx 3070", "ryzen 7 5800x3d", "ddr5 32gb", "dyson v11", "робот пылесос", "генератор",
               "бензопила stihl", "canon r6"],
    "lalafo": ["айфон 14", "apple watch 9", "гитара", "самокат электрический", "швейная машина"],
    "somon": ["samsung a54", "ноутбук hp", "хонда фит", "ковер", "стол"],
    "olx_pl": ["iphone 12 mini", "xbox series x", "nintendo switch oled", "lego technic", "ekspres delonghi"],
    "kleinanzeigen": ["thinkpad t480", "bosch akkuschrauber", "kinderwagen", "sony wh-1000xm5", "samsung 870 evo 1tb"],
}


def main() -> None:
    cfg = make_cfg(pathlib.Path(tempfile.mkdtemp()))
    cfg.http = {}
    type(cfg).access_on = lambda self, way: way == "direct"
    db = Db(cfg.db)
    fetcher = Fetcher(cfg)
    fx = Fx(db, fetcher, {})
    usd = fx.to_rub(1, "USD") or 1

    def site(key: str) -> None:
        for query in QUERIES[key]:
            began = time.monotonic()
            row = compare.run(cfg, db, fx, fetcher, None, query, [key])["markets"][0]
            print(f"{key:13} {query:24} {row['count']:>3} шт  ${(row.get('median_rub') or 0) / usd:<6.0f} {time.monotonic() - began:>3.0f} с  {row['error'][:60]}\n"
                  + "".join(f"      ${x['price_rub'] / usd:<6.0f} {x['title'][:80]}\n" for x in row["items"][:4]), flush=True)

    with ThreadPoolExecutor(len(QUERIES)) as pool:
        list(pool.map(site, QUERIES))


if __name__ == "__main__":
    main()
