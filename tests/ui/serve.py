"""Программа с подставными площадками для проверки страницы: `python -m tests.ui.serve 8811`.

Сеть не нужна: площадки отдают выдуманные объявления, курсы постоянные.
"""
from __future__ import annotations

import os
import random
import sys
import tempfile
import time
from pathlib import Path

import uvicorn

from lohvizor import report, server, sources, updates
from lohvizor.models import Listing

from ..test_server import yaml_cfg
from ..test_smoke import StubFx

TITLES = ("iPhone 13 128GB", "iPhone 13 128 ГБ б/у", "Новый iPhone 13 128gb", "iPhone 13 128 магазин")


def lots(key: str, n: int, base: float, cur: str) -> list[Listing]:
    rnd = random.Random(key)
    now = time.time()
    return [Listing(source=key, ext_id=str(i), title=rnd.choice(TITLES), url=f"https://{key}.example/{i}?a=1&b=2",
                    price=round(base * rnd.uniform(0.7, 1.4)), currency=cur, city="Ташкент",
                    condition=rnd.choice(["", "new", "used"]), is_business=rnd.random() < 0.3,
                    images=[f"https://img.example/{key}/{i}.jpg"] if rnd.random() < 0.7 else [],
                    published_at=str(int((now - rnd.randint(0, 9) * 86400) * 1000)) if key == "avito" else "")
            for i in range(n)]


def barters() -> list[Listing]:
    """Обмены на все случаи: точное желание, доплаты в обе стороны, отказ, магазин и «про обмен молчит»."""
    rows = (("iPhone 15 128GB", 6_000_000, "Обмен на iPhone 13 с вашей доплатой", False), ("PlayStation 5 Slim", 5_100_000, "Меняю на айфон, без доплат", False),
            ("Xiaomi 15 256GB", 3_600_000, "Рассмотрю обмен с моей доплатой", False), ("iPhone 15 Pro 256GB", None, "Обмен, предлагайте варианты", False),
            ("Steam Deck 256GB", 4_500_000, "Обмен только на видеокарту", False), ("iPhone 15 128GB чёрный", 6_100_000, "Без обмена", False),
            ("iPhone 15 128 синий", 5_900_000, "Trade-in, выкуп, рассрочка", True), ("iPhone 15 128GB белый", 6_200_000, "Отличное состояние", False),
            ("iPhone 15 128GB розовый", 6_300_000, "Полный комплект", False))
    return [Listing(source="olx", ext_id=f"s{n}", title=title, url=f"https://olx.example/s{n}", price=price, currency="UZS" if price else "", city="Ташкент",
                    condition="used", seller=f"продавец {n}", is_business=shop, description=text, raw=None if price else {"swap": True})
            for n, (title, price, text, shop) in enumerate(rows)]


def main(port: int) -> None:
    cfg = yaml_cfg(Path(tempfile.mkdtemp()))
    cfg.write_text(cfg.read_text(encoding="utf-8") + "sources: [olx, avito]\n", encoding="utf-8")
    feed = {"olx": lots("olx", 30, 5_000_000, "UZS"), "avito": lots("avito", 30, 45_000, "RUB")}
    sources.fetch = lambda key, *a, **k: iter([*feed.get(key, []), *(barters() if key == "olx" and getattr(a[1], "swap", False) else [])])
    os.environ.update(TG_TOKEN="123:abcdefghijklmnopqrstuvwxyz", TG_CHAT="42")  # бот «подключён», в сеть не ходит
    server.Fx = lambda *a, **k: StubFx()  # и после сохранения настроек курсы не идут в сеть
    server.catalog.read = lambda fetcher, site: [
        {"id": 1, "name": "Электроника", "slug": "e", "parent": None}, {"id": 2, "name": "Телефоны", "slug": "e/t", "parent": "e"}]
    report.RECEIVER = "https://receiver.example/report"  # в сеть не ходит: отправка подменена
    report.send = lambda body, shot: {"ok": True, "id": "abc123", "shot": bool(shot)}
    updates.latest = lambda: {"version": "99.1", "file": updates.PAGE + "/download/v99.1/x", "page": updates.PAGE + "/tag/v99.1"}
    api = server.create_app(str(cfg))
    uvicorn.run(api, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8811)
