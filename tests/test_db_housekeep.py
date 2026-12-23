from __future__ import annotations

import time

from lohvizor.db import Db
from lohvizor.models import Listing


def test_housekeep_drops_only_stale_and_untouched(tmp_path):
    db = Db(tmp_path / "x.db")
    old = int(time.time()) - 400 * 86400

    def put(uid, last_seen):
        row = Listing(source="olx", ext_id=uid, title=uid, url="u", price=10, currency="RUB").to_row()
        db.upsert_listing(row, uid, 10)
        db.execute("UPDATE listings SET last_seen=? WHERE uid=?", (last_seen, row["uid"]))
        return row["uid"]
    fresh, stale, saved, worked, buy = (put(u, ts) for u, ts in (
        ("fresh", int(time.time())), ("stale", old), ("saved", old), ("worked", old), ("buy", old)))
    db.execute("INSERT INTO deals (uid, status, created, updated) VALUES (?, 'work', 0, 0)", (saved,))
    db.add_pair(buy, worked, "olx2avito", 0.9, 1000, 0.5)
    db.execute("UPDATE pairs SET status='seen'")
    db.add_pair(stale, fresh, "olx2avito", 0.9, 1000, 0.5)
    db.execute("UPDATE pairs SET created=? WHERE buy_uid=?", (old, stale))

    done = db.housekeep()
    assert (done["listings"], done["pairs"]) == (1, 1)
    left = {r["uid"] for r in db.conn.execute("SELECT uid FROM listings")}
    assert left == {fresh, saved, worked, buy}
    assert db.conn.execute("SELECT COUNT(*) c FROM pairs").fetchone()["c"] == 1  # с ним работали
    assert db.conn.execute("SELECT COUNT(*) c FROM price_log WHERE uid=?", (stale,)).fetchone()["c"] == 0
    assert db.housekeep() == {}  # второй раз в те же сутки ничего не делает
    db.close()
