from __future__ import annotations

from lotvizor.db import Db


def test_fresh_listings_query_uses_index(tmp_path):
    """Подбор пар идёт по свежим объявлениям площадки: без составного индекса это полный перебор."""
    db = Db(tmp_path / "x.db")
    plan = " ".join(str(tuple(r)) for r in db.conn.execute(
        "EXPLAIN QUERY PLAN SELECT * FROM listings WHERE source=? AND price_rub BETWEEN ? AND ?"
        " AND last_seen>=? ORDER BY last_seen DESC LIMIT 400", ("olx", 1, 2, 0)))
    assert "idx_listings_seen" in plan
    assert "TEMP B-TREE" not in plan  # сортировка берётся из индекса
    db.close()
