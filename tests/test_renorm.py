"""Новая версия разбирает названия иначе: сохранённые объявления пересчитываются, и поиск по базе их находит."""
from lohvizor.db import Db
from lohvizor.models import Listing


def test_old_norm_refreshed(tmp_path):
    db = Db(tmp_path / "db.sqlite3")
    item = Listing(source="olx", ext_id="1", title="Айфон 13 128гб", url="u", price=1, currency="UZS")
    db.upsert_listing(item.to_row(), "старый разбор", 100.0)
    db.conn.execute("PRAGMA user_version=1")  # как будто база от прошлой версии
    db.conn.commit()
    db.close()
    db = Db(tmp_path / "db.sqlite3")
    assert db.conn.execute("SELECT norm FROM listings").fetchone()["norm"] == "iphone 13 128g"
    assert db.refresh_norm() == 0  # второй раз ничего не делает
    db.close()
