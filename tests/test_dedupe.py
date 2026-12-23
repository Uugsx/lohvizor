"""Одно объявление дважды в выдаче (поднятое или выложенное заново) считается один раз."""
from lotvizor import compare, sources
from lotvizor.db import Db
from lotvizor.models import Listing

from .test_smoke import StubFx, make_cfg


def lot(ext_id, price, seller="7", title="iPhone 13 128GB"):
    return Listing(source="olx", ext_id=str(ext_id), title=title, url=f"https://olx.uz/{ext_id}",
                   price=price, currency="UZS", city="Ташкент", seller=seller)


def test_same_ad_counted_once(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path)
    feed = [lot(1, 3_000_000), lot(1, 3_000_000),             # тот же номер дважды
            lot(2, 3_100_000), lot(3, 3_100_000),             # тот же продавец выложил заново
            lot(4, 3_100_000, seller="8"), lot(5, 3_200_000)]  # другой продавец с той же ценой остаётся
    monkeypatch.setattr(sources, "fetch", lambda key, *a, **k: iter(feed))
    res = compare.run(cfg, Db(cfg.db), StubFx(), None, None, "iphone 13", ["olx"])
    assert res["markets"][0]["count"] == 4
