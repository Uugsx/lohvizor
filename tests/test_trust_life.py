"""Исчезновения с Avito, поправка прогноза, одинаковые фото и копия данных."""
import io
import json
import sqlite3
import time
import zipfile
from pathlib import Path

import pytest
from PIL import Image

from lohvizor import backup, life, photos
from lohvizor.db import Db
from lohvizor.models import Listing
from lohvizor.normalize import norm_text

from . import test_watch_input

HOUR = 3600
web = test_watch_input.web  # страница с подключённым ботом


@pytest.fixture
def db(tmp_path):
    base = Db(tmp_path / "x.sqlite3")
    yield base
    base.close()


def lot(n, age_h, source="avito", **kw):
    stamp = str(int(time.time() - age_h * HOUR))
    return Listing(source=source, ext_id=str(n), title=kw.pop("title", "iPhone 13 128GB"), url=f"https://a.ru/{n}",
                   price=kw.pop("price", 40000), currency="RUB", city="Москва", published_at=stamp, **kw)


def put(db, item):
    db.upsert_listing(item.to_row(), norm_text(item.title), item.price)
    return item


def gone(db):
    return {r["uid"] for r in db.conn.execute("SELECT uid FROM life WHERE gone IS NOT NULL")}


def later(db, hours=4):
    db.execute("UPDATE sweep SET at=at-?", (hours * HOUR,))


def test_sweep_needs_two_misses_and_a_fresh_item(db):
    page = [put(db, lot(n, n)) for n in range(1, 21)]
    assert life.sweep(db, "avito", "q", page) == 0
    without = [x for x in page if x.uid not in ("avito:3", "avito:20")]
    assert life.sweep(db, "avito", "q", without) == 0  # только что видели
    later(db)
    assert life.sweep(db, "avito", "q", without) == 0 and not gone(db)  # один пропуск бывает из-за сбоя
    later(db)
    assert life.sweep(db, "avito", "q", without) == 1
    assert gone(db) == {"avito:3"}  # двадцатое просто старое: оно утонуло в выдаче
    assert life.sweep(db, "avito", "q", page) == 0
    assert not gone(db)  # вернулось


def test_sweep_ignores_other_queries_short_pages_and_sites(db):
    page = [put(db, lot(n, n)) for n in range(1, 21)]
    life.sweep(db, "avito", "a", page)
    later(db)
    assert life.sweep(db, "avito", "b", page[5:]) == 0
    assert life.sweep(db, "avito", "a", page[:3]) == 0
    assert life.sweep(db, "olx", "a", page) == 0
    assert not gone(db)


def test_reserved_counts_as_gone(db):
    page = [put(db, lot(n, n)) for n in range(1, 12)]
    page[0].raw = {"reserved": True}
    life.sweep(db, "avito", "q", page)
    assert gone(db) == {"avito:1"}


def test_gone_price_is_for_the_same_memory(db):
    for n in range(6):
        put(db, lot(n, 24, price=30000 + n))
        db.track(db.get_listing(f"avito:{n}"), gone=True)
    for n in range(10, 16):
        put(db, lot(n, 24, price=60000, title="iPhone 13 512GB"))
        db.track(db.get_listing(f"avito:{n}"), gone=True)
    speed = life.Pace(db, "avito")
    assert 30000 <= speed.price("Продам iPhone 13 128GB") <= 30006
    assert speed.price("iPhone 13 256GB") is None and speed.price("диван") is None


def test_honest_only_lowers():
    deal = {"buy_rub": 20000, "sell_rub": 40000, "profit_rub": 20000, "margin": 1.0}
    assert life.honest(deal, None) == {**deal, "pace": None}
    assert life.honest(deal, {"price": 50000})["sell_rub"] == 40000
    cut = life.honest(deal, {"price": 30000}, 0.8)
    assert (cut["sell_rub"], cut["profit_rub"], cut["before_rub"]) == (24000, 4000, 40000)
    assert not life.worth(life.honest(deal, {"price": 20000}))


def test_bias_waits_for_enough_sales(db):
    for n in range(life.MIN_DEALS):
        assert life.bias(db) is None
        put(db, lot(n, 5))
        db.set_deal(f"avito:{n}", "sold", buy_rub=1000, sell_rub=900)
        db.execute("UPDATE deals SET plan_rub=1000 WHERE uid=?", (f"avito:{n}",))
    assert life.bias(db) == pytest.approx(0.9)


def picture(seed, size=(640, 480), quality=90):
    img = Image.new("RGB", (32, 24))
    img.putdata([((x * seed * 37 + y * 91) % 256, (x * y * seed) % 256, (x * 13 + y * seed * 7) % 256) for y in range(24) for x in range(32)])
    out = io.BytesIO()
    img.resize(size, Image.Resampling.BICUBIC).save(out, "JPEG", quality=quality)
    return out.getvalue()


def test_same_photo_survives_resize(db, monkeypatch):
    files = {"https://i.ru/1": picture(3), "https://i.ru/2": picture(3, (320, 240), 40), "https://i.ru/3": picture(5)}
    monkeypatch.setattr(photos, "load", files.__getitem__)
    for n in (1, 2, 3):
        put(db, lot(n, 1, images=[f"https://i.ru/{n}"], seller=f"Продавец {n}"))
    put(db, lot(4, 1, images=["https://i.ru/1"], seller="Продавец 1"))
    uids = [f"avito:{n}" for n in (1, 2, 3, 4)]
    assert photos.scan(db, uids) == 4 and photos.scan(db, uids) == 0
    found = photos.twins(db, uids)
    assert set(found) == {"avito:1", "avito:2", "avito:4"}
    assert found["avito:1"]["n"] == 1 and not found["avito:1"]["catalog"]  # свой перезалив не в счёт
    db.execute("UPDATE listings SET is_business=1 WHERE uid='avito:2'")
    assert photos.twins(db, uids)["avito:1"]["catalog"]  # тот же снимок у магазина


def test_photo_mark_refuses_plain_and_broken():
    out = io.BytesIO()
    Image.new("RGB", (50, 50), "white").save(out, "PNG")
    assert photos.mark(out.getvalue()) == photos.mark(b"nope") == photos.NONE


@pytest.mark.parametrize("url", ["http://a.ru/1", "https://127.0.0.1/x", "https://[::1]/", "https://localhost/x", "https://nas.local/x", "file:///etc/passwd", ""])
def test_photos_do_not_visit_home_network(url):
    assert not photos.outside(url)


def test_backup_round_trip(web, tmp_path, monkeypatch):
    client, app = web, web.app.lohvizor
    base = app.db
    put(base, lot(1, 1))
    client.post("/api/settings", json={"econ": {"fees_pct": 0.07}, "proxies": ["http://u:secret@h:1"]})
    monkeypatch.setattr(backup, "folder", lambda db: tmp_path)
    path = client.post("/api/backup", json={}).json()["path"]
    with zipfile.ZipFile(path) as z:
        assert set(z.namelist()) == {backup.BASE, backup.SETTINGS}
        assert "secret" not in z.read(backup.SETTINGS).decode()
    base.execute("DELETE FROM listings")
    client.post("/api/settings", json={"econ": {"fees_pct": 0.5}})
    data = Path(path).read_bytes()
    r = client.post("/api/restore", content=data, headers={"X-Lohvizor": "1", "Content-Type": "application/zip"})
    assert r.status_code == 200 and r.json()["count"] == 1, r.text
    assert app.cfg.econ["fees_pct"] == 0.07 and base.get_listing("avito:1")
    assert base.path.with_name("before-restore.sqlite3").is_file()
    assert client.post("/api/restore", content=data, headers={"Content-Type": "application/zip"}).status_code == 403


def test_restore_refuses_strangers(db):
    put(db, lot(1, 1))
    other = io.BytesIO()
    with zipfile.ZipFile(other, "w") as z:
        z.writestr(backup.BASE, b"SQLite format 3\0 junk")
        z.writestr(backup.SETTINGS, "{}")
    for data in (b"", b"PK", other.getvalue()):
        with pytest.raises(backup.BackupError):
            backup.restore(db, data)
    assert db.get_listing("avito:1")


def test_old_backup_gets_new_columns(db, tmp_path):
    put(db, lot(1, 1))
    path = backup.save(db, type("C", (), dict.fromkeys(backup.KEYS))(), tmp_path)
    old = tmp_path / "old.sqlite3"
    with zipfile.ZipFile(path) as z:
        old.write_bytes(z.read(backup.BASE))
    conn = sqlite3.connect(old)
    conn.execute("ALTER TABLE deals DROP COLUMN plan_rub")
    conn.commit()
    conn.close()
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.write(old, backup.BASE)
        z.writestr(backup.SETTINGS, json.dumps({"home": "RU"}))
    assert backup.restore(db, data.getvalue()) == {"home": "RU"}
    assert db.deals() == [] and life.bias(db) is None
