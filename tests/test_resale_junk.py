"""Пары перепродажи не строятся из «Куплю», муляжей, чехлов и «на запчасти»: это выдуманная выгода."""
import json

from lohvizor.config import Search
from lohvizor.db import Db
from lohvizor.engine import pair_direction
from lohvizor.normalize import norm_text
from lohvizor.sources import avito, olx

from .test_smoke import FIX, StubFx, StubNotifier, make_cfg


def load(tmp_path, rename):
    cfg = make_cfg(tmp_path)
    db = Db(cfg.db)
    fx = StubFx()
    for offer in json.loads((FIX / "olx_offers.json").read_text(encoding="utf-8"))["data"]:
        lst = olx.parse_offer(offer)
        if lst.uid == "olx:900001":
            lst.title = rename(lst.title)
        db.upsert_listing(lst.to_row(), norm_text(lst.title), fx.to_rub(lst.price, lst.currency))
    for lst in avito.parse_api(json.loads((FIX / "avito_api.json").read_text(encoding="utf-8"))):
        db.upsert_listing(lst.to_row(), norm_text(lst.title), fx.to_rub(lst.price, lst.currency))
    return cfg, db, fx


def pairs(tmp_path, rename):
    cfg, db, fx = load(tmp_path, rename)
    search = Search(name="t", query="iphone", must_keywords=["iphone"], exclude_keywords=[])
    pair_direction(cfg, db, fx, StubNotifier(), search, "olx2avito", "olx", "avito", {"notified": 0})
    return [r["buy_uid"] for r in db.fresh_pairs(20)]


def test_normal_listing_makes_pair(tmp_path):
    assert "olx:900001" in pairs(tmp_path, lambda t: t)


def test_wanted_ad_makes_no_pair(tmp_path):
    assert "olx:900001" not in pairs(tmp_path, lambda t: "Куплю " + t)


def test_broken_makes_no_pair(tmp_path):
    assert "olx:900001" not in pairs(tmp_path, lambda t: t + " донор")


def test_cheap_list_skips_junk(tmp_path):
    from lohvizor.analysis import cheap_local

    cfg, db, fx = load(tmp_path, lambda t: "Куплю " + t)
    uids = [i["buy"]["uid"] for i in cheap_local(db, fx, None, None)["items"]]
    assert "olx:900001" not in uids
