from __future__ import annotations

import json
import sqlite3
import threading
import time
import weakref
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from . import dup
from .normalize import published_ts

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
  uid TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  ext_id TEXT NOT NULL,
  title TEXT NOT NULL,
  norm TEXT NOT NULL,
  price REAL,
  currency TEXT,
  price_rub REAL,
  url TEXT NOT NULL,
  city TEXT, region TEXT, category TEXT, condition TEXT, seller TEXT,
  is_business INTEGER DEFAULT 0,
  description TEXT, images TEXT, published_at TEXT,
  first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL,
  raw TEXT
);
-- площадка + свежесть: на этом держатся подбор пар и слежение (в 10-20 раз быстрее на большой базе)
DROP INDEX IF EXISTS idx_listings_source;
CREATE INDEX IF NOT EXISTS idx_listings_seen ON listings(source, last_seen);
CREATE INDEX IF NOT EXISTS idx_listings_norm ON listings(norm);

CREATE TABLE IF NOT EXISTS pairs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  buy_uid TEXT NOT NULL,
  sell_uid TEXT NOT NULL,
  direction TEXT NOT NULL,
  score REAL NOT NULL,
  profit_rub REAL NOT NULL,
  margin REAL NOT NULL,
  created INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'new',
  UNIQUE(buy_uid, sell_uid)
);
CREATE INDEX IF NOT EXISTS idx_pairs_status ON pairs(status, created);

CREATE TABLE IF NOT EXISTS fx (
  pair TEXT PRIMARY KEY,
  rate REAL NOT NULL,
  fetched INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  slug TEXT NOT NULL,
  parent TEXT
);
CREATE INDEX IF NOT EXISTS idx_categories_parent ON categories(parent);

CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY,
  value TEXT
);

CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  search TEXT, source TEXT, fetched INTEGER, stored INTEGER,
  started INTEGER, finished INTEGER, error TEXT
);

CREATE TABLE IF NOT EXISTS price_log (
  uid TEXT NOT NULL,
  price REAL NOT NULL,
  currency TEXT,
  ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_price_log_uid ON price_log(uid, ts);

CREATE TABLE IF NOT EXISTS deals (
  uid TEXT PRIMARY KEY,
  status TEXT NOT NULL,
  buy_rub REAL, sell_rub REAL,
  created INTEGER NOT NULL, updated INTEGER NOT NULL,
  extra_rub REAL, name TEXT, bought_at INTEGER, sold_at INTEGER
);

CREATE TABLE IF NOT EXISTS life (  -- срок жизни объявления; строка остаётся, когда само объявление удалено
  uid TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  title TEXT NOT NULL,
  born INTEGER NOT NULL,    -- выложено
  entry INTEGER NOT NULL,   -- впервые увидели
  checked INTEGER NOT NULL,
  gone INTEGER              -- пропало с площадки
);
CREATE INDEX IF NOT EXISTS idx_life_source ON life(source, checked);

CREATE TABLE IF NOT EXISTS sweep (  -- что было в прошлой выдаче того же запроса: из неё видно, что пропало
  scope TEXT NOT NULL,
  uid TEXT NOT NULL,
  miss INTEGER NOT NULL DEFAULT 0,
  at INTEGER NOT NULL,
  PRIMARY KEY (scope, uid)
);

CREATE TABLE IF NOT EXISTS subs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id TEXT NOT NULL,
  query TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT 'both',
  price_min REAL, price_max REAL, price_cur TEXT NOT NULL DEFAULT 'RUB',
  city TEXT NOT NULL DEFAULT '',
  condition TEXT NOT NULL DEFAULT '',
  stop TEXT NOT NULL DEFAULT '',
  private_only INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 0,
  started INTEGER NOT NULL DEFAULT 0,
  primed TEXT NOT NULL DEFAULT '',
  gain REAL,  -- охота: наименьшая прибыль в price_cur, NULL у обычного слежения
  swap TEXT  -- обмен: что отдаю взамен, NULL у обычного слежения
);

CREATE TABLE IF NOT EXISTS sub_seen (
  sub_id INTEGER NOT NULL,
  uid TEXT NOT NULL,
  price REAL,
  sent INTEGER NOT NULL DEFAULT 0,
  seller_key TEXT,
  PRIMARY KEY (sub_id, uid)
);
CREATE INDEX IF NOT EXISTS idx_sub_seen_uid ON sub_seen(uid);

CREATE TABLE IF NOT EXISTS shop_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  url TEXT NOT NULL UNIQUE,
  shop TEXT NOT NULL,
  title TEXT NOT NULL,
  price REAL NOT NULL,
  currency TEXT NOT NULL DEFAULT 'RUB',
  in_stock INTEGER NOT NULL DEFAULT 1,
  target REAL,
  added INTEGER NOT NULL,
  checked INTEGER NOT NULL,
  error TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS shop_prices (
  item_id INTEGER NOT NULL,
  price REAL NOT NULL,
  ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_shop_prices ON shop_prices(item_id, ts);

CREATE TABLE IF NOT EXISTS shop_words (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  words TEXT NOT NULL UNIQUE,
  max_rub REAL,
  added INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS shop_deals (
  id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  store TEXT NOT NULL,
  price REAL, old_price REAL,
  url TEXT NOT NULL,
  ts INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS hidden (
  chat_id TEXT NOT NULL,
  key TEXT NOT NULL,
  PRIMARY KEY (chat_id, key)
);
"""

# столбцы, которых нет в базах до 1.2.5
ADDED = (("listings", "look", "TEXT"), ("deals", "plan_rub", "REAL"), ("listings", "seller_id", "TEXT"), ("listings", "mark", "TEXT"), ("listings", "photo", "TEXT"),
         ("subs", "gain", "REAL"), ("subs", "swap", "TEXT"), ("deals", "extra_rub", "REAL"), ("deals", "name", "TEXT"),
         ("sub_seen", "cur", "TEXT"), ("deals", "bought_at", "INTEGER"), ("deals", "sold_at", "INTEGER"))
DEAL_STATUSES = ("work", "bought", "sold", "dropped")
DEFAULT_MAX_AGE_DAYS = 14


MAX_AGE = 3650  # дней: дольше десяти лет объявления не живут


def fresh_since(days: float | None) -> int:
    """Граница last_seen. 0 дней снимает лимит, но снятые (last_seen=0) всё равно вне выдачи."""
    limit = DEFAULT_MAX_AGE_DAYS if days is None else float(days)
    return max(1, int(time.time() - min(limit, MAX_AGE) * 86400)) if limit > 0 else 1


class _Conn(sqlite3.Connection):
    """Наследник нужен ради weakref: базовый класс его не поддерживает.

    Ошибка посреди записи откатывает её сразу: поток живёт дальше, и незакрытая запись запирала бы базу остальным."""

    def execute(self, sql: str, args: Any = ()) -> sqlite3.Cursor:
        try:
            return super().execute(sql, args)
        except sqlite3.Error:
            if self.in_transaction:
                self.rollback()
            raise

    def executemany(self, sql: str, args: Any) -> sqlite3.Cursor:
        try:
            return super().executemany(sql, args)
        except sqlite3.Error:
            if self.in_transaction:
                self.rollback()
            raise

    def commit(self) -> None:
        try:
            super().commit()
        except sqlite3.Error:
            if self.in_transaction:
                self.rollback()
            raise


KEEP_DAYS = 180  # дней: объявления, которых столько не видели, удаляются при запуске


class Db:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._all: weakref.WeakSet[_Conn] = weakref.WeakSet()
        self._lock = threading.Lock()
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        for table, column, kind in ADDED:
            if column in {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}:
                continue
            try:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
            except sqlite3.OperationalError as exc:
                if "duplicate column" not in str(exc):  # второй процесс успел раньше
                    raise
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_listings_photo ON listings(photo)")
        self.conn.commit()
        self.refresh_norm()
        self.unglue()

    def unglue(self) -> int:
        """До 1.6.5 цена М.Видео склеивалась с бонусами: «22 100» и «441 990» давали 22 100 441 990. Возвращаем настоящую."""
        fixed = 0
        for table, cols in (("listings", ("price", "price_rub")), ("price_log", ("price",)), ("sub_seen", ("price",))):
            for col in cols:
                fixed += self.conn.execute(f"UPDATE {table} SET {col} = CAST({col} AS INTEGER) % 1000000 "
                                           f"WHERE uid LIKE 'mvideo:%' AND {col} >= 10000000").rowcount
        self.conn.commit()
        return fixed

    def refresh_norm(self) -> int:
        """Правила разбора названий поменялись в новой версии: пересчитать `norm` и отпечаток фото у сохранённых объявлений.

        Иначе поиск по базе («айфон», «кобальт») не находил бы то, что сохранено старой версией.
        """
        import hashlib

        from . import normalize
        # отпечаток правил храним в user_version базы: отдельной строки в таблицах не нужно
        rules = [getattr(normalize, name, None) for name in
                 ("GB", "GLUED", "CONSOLE", "PS_PLUS", "PLUS_SIGN", "_PUNCT", "_STOP", "HIDDEN", "_ROOMS", "_FLAT", "_FLAT_WORD")]
        mark = int(hashlib.sha1(repr((sorted(normalize.ALIASES.items()),
                                      [sorted(r) if isinstance(r, set) else getattr(r, "pattern", r)
                                       for r in rules], dup.RULES)).encode()).hexdigest()[:7], 16)  # множество без порядка
        if self.conn.execute("PRAGMA user_version").fetchone()[0] == mark:
            return 0
        rows = self.conn.execute("SELECT uid, title, images FROM listings").fetchall()
        self.conn.executemany("UPDATE listings SET norm=?, photo=? WHERE uid=?",
                              [(normalize.norm_text(r["title"] or ""), dup.key(r["title"] or "", json.loads(r["images"] or "[]")), r["uid"])
                               for r in rows])
        self.conn.execute(f"PRAGMA user_version={mark}")
        self.conn.commit()
        return len(rows)

    @property
    def conn(self) -> sqlite3.Connection:
        """Соединение текущего потока: общее на всех смешивало бы чужие транзакции."""
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self.path), check_same_thread=False,
                                   timeout=30, factory=_Conn)
            conn.row_factory = sqlite3.Row
            self._local.conn = conn
            with self._lock:
                self._all.add(conn)
        return conn

    def close(self) -> None:
        with self._lock:
            for conn in list(self._all):
                conn.close()

    def upsert_listing(self, row: dict[str, Any], norm: str, price_rub: float | None) -> bool:
        """True, если объявление новое. Проверка и запись под одним замком: второй поиск мог добавить его между ними."""
        if not self.conn.in_transaction:
            self.conn.execute("BEGIN IMMEDIATE")
        try:
            return self._upsert(row, norm, price_rub)
        except BaseException:
            self.conn.rollback()
            raise

    def _upsert(self, row: dict[str, Any], norm: str, price_rub: float | None) -> bool:
        now = int(time.time())
        photo = dup.key(row["title"], row["images"])  # по нему ловим перезалив с теми же снимками
        cur = self.conn.execute("SELECT price FROM listings WHERE uid=?", (row["uid"],))
        existing = cur.fetchone()
        old, price = (existing["price"] if existing else None), row["price"]
        # меньше 1% это дрожание курса у цен, которые площадка пересчитывает сама
        if price and (not old or abs(price / old - 1) >= 0.01):
            self.conn.execute("INSERT INTO price_log (uid, price, currency, ts) VALUES (?,?,?,?)",
                              (row["uid"], price, row["currency"], now))
        if existing:
            self.conn.execute(
                "UPDATE listings SET title=?, norm=?, price=?, currency=?, price_rub=?, url=?,"
                " city=?, region=?, category=?, condition=?, seller=?, is_business=?,"
                " description=?, images=?, photo=?, published_at=?, last_seen=?, raw=? WHERE uid=?",
                (row["title"], norm, row["price"], row["currency"], price_rub, row["url"],
                 row["city"], row["region"], row["category"], row["condition"],
                 row["seller"], int(bool(row["is_business"])), row["description"],
                 json.dumps(row["images"], ensure_ascii=False), photo, row["published_at"],
                 now, json.dumps(row.get("raw") or {}, ensure_ascii=False), row["uid"]))
            self._note_seller(row)
            self.conn.commit()
            return False
        self.conn.execute(
            "INSERT INTO listings (uid, source, ext_id, title, norm, price, currency, price_rub,"
            " url, city, region, category, condition, seller, is_business, description, images, photo,"
            " published_at, first_seen, last_seen, raw)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (row["uid"], row["source"], row["ext_id"], row["title"], norm, row["price"],
             row["currency"], price_rub, row["url"], row["city"], row["region"],
             row["category"], row["condition"], row["seller"], int(bool(row["is_business"])),
             row["description"], json.dumps(row["images"], ensure_ascii=False), photo,
             row["published_at"], now, now,
             json.dumps(row.get("raw") or {}, ensure_ascii=False)))
        self._note_seller(row)
        self.conn.commit()
        return True

    def _note_seller(self, row: dict[str, Any]) -> None:
        if "mark" in row:
            self.conn.execute("UPDATE listings SET mark=? WHERE uid=?", (row["mark"], row["uid"]))
        if row.get("seller_id"):  # площадка называет продавца не всегда: известное не затираем
            self.conn.execute("UPDATE listings SET seller_id=? WHERE uid=?", (row["seller_id"], row["uid"]))

    def candidates(self, source: str, price_rub: float | None,
                   window: tuple[float, float], limit: int = 400, since: int = 0) -> list[sqlite3.Row]:
        if price_rub:
            lo, hi = price_rub * window[0], price_rub * window[1]
            cur = self.conn.execute(
                "SELECT * FROM listings WHERE source=? AND price_rub BETWEEN ? AND ?"
                " AND last_seen>=? ORDER BY last_seen DESC LIMIT ?", (source, lo, hi, since, limit))
        else:
            cur = self.conn.execute(
                "SELECT * FROM listings WHERE source=? AND last_seen>=?"
                " ORDER BY last_seen DESC LIMIT ?", (source, since, limit))
        return cur.fetchall()

    def add_pair(self, buy_uid: str, sell_uid: str, direction: str, score: float,
                 profit_rub: float, margin: float) -> bool:
        try:
            self.conn.execute(
                "INSERT INTO pairs (buy_uid, sell_uid, direction, score, profit_rub, margin, created)"
                " VALUES (?,?,?,?,?,?,?)",
                (buy_uid, sell_uid, direction, score, profit_rub, margin, int(time.time())))
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            self.conn.execute(
                "UPDATE pairs SET score=?, profit_rub=?, margin=? WHERE buy_uid=? AND sell_uid=?",
                (score, profit_rub, margin, buy_uid, sell_uid))
            self.conn.commit()
            return False

    def get_listing(self, uid: str) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM listings WHERE uid=?", (uid,)).fetchone()

    def execute(self, sql: str, args: tuple | list = ()) -> sqlite3.Cursor:
        """Одиночная запись с фиксацией."""
        cur = self.conn.execute(sql, args)
        self.conn.commit()
        return cur

    def price_history(self, uid: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute(
            "SELECT price, currency, ts FROM price_log WHERE uid=? ORDER BY ts, rowid", (uid,))]

    def mark_gone(self, uid: str) -> None:
        """Объявление снято: вернётся в выдачу, только если снова придёт с площадки."""
        row = self.get_listing(uid)
        if row:
            self.track(row, gone=True)
        self.execute("UPDATE listings SET last_seen=0 WHERE uid=?", (uid,))

    def track(self, row: Any, gone: bool) -> None:
        """Записать, что объявление на месте или пропало: из этого считается скорость продажи."""
        now = int(time.time())
        entry = row["first_seen"] or now
        born = min(int(published_ts(row["published_at"] or "") or entry), entry)
        self.execute("INSERT INTO life (uid, source, title, born, entry, checked, gone) VALUES (?,?,?,?,?,?,?)"
                     " ON CONFLICT(uid) DO UPDATE SET checked=excluded.checked, gone=excluded.gone",
                     (row["uid"], row["source"], row["title"] or "", born, entry, now, now if gone else None))

    def has_pair(self, buy_uid: str, sell_uid: str) -> bool:
        return self.conn.execute("SELECT 1 FROM pairs WHERE buy_uid=? AND sell_uid=?",
                                 (buy_uid, sell_uid)).fetchone() is not None

    def set_deal(self, uid: str, status: str, buy_rub: float | None = None,
                 sell_rub: float | None = None, extra_rub: float | None = None, name: str | None = None) -> None:
        if status not in DEAL_STATUSES:
            raise ValueError(f"неизвестный статус: {status}")
        now = int(time.time())
        self.execute(
            "INSERT INTO deals (uid, status, buy_rub, sell_rub, created, updated, extra_rub, name, bought_at, sold_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT(uid) DO UPDATE SET status=excluded.status,"
            " buy_rub=COALESCE(excluded.buy_rub, buy_rub),"
            " sell_rub=COALESCE(excluded.sell_rub, sell_rub), extra_rub=COALESCE(excluded.extra_rub, extra_rub),"
            " name=COALESCE(excluded.name, name), bought_at=COALESCE(bought_at, excluded.bought_at),"
            " sold_at=COALESCE(sold_at, excluded.sold_at), updated=excluded.updated",
            (uid, status, buy_rub, sell_rub, now, now, extra_rub, name,
             now if status == "bought" else None, now if status == "sold" else None))

    def has_deal(self, uid: str) -> bool:
        return self.conn.execute("SELECT 1 FROM deals WHERE uid=?", (uid,)).fetchone() is not None

    def deals(self, limit: int = 100) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT d.*, COALESCE(l.title, d.name) title, l.url, l.city, l.source, l.price_rub, l.price, l.currency, l.images FROM deals d"
            " LEFT JOIN listings l ON l.uid=d.uid ORDER BY d.updated DESC LIMIT ?",
            (limit,)).fetchall()

    def get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def set_meta(self, key: str, value: str) -> None:
        self.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)", (key, value))

    def set_pair_status(self, pair_id: int, status: str) -> None:
        self.conn.execute("UPDATE pairs SET status=? WHERE id=?", (status, pair_id))
        self.conn.commit()

    def fresh_pairs(self, limit: int = 20) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT p.*, b.title buy_title, b.price buy_price, b.currency buy_cur, b.url buy_url,"
            " b.city buy_city, s.title sell_title, s.price sell_price, s.currency sell_cur,"
            " s.url sell_url, s.city sell_city"
            " FROM pairs p JOIN listings b ON b.uid=p.buy_uid JOIN listings s ON s.uid=p.sell_uid"
            " WHERE p.status='new' ORDER BY p.profit_rub DESC LIMIT ?", (limit,)).fetchall()

    def top_pairs(self, limit: int = 20, days: int = 7) -> list[sqlite3.Row]:
        since = int(time.time()) - days * 86400
        return self.conn.execute(
            "SELECT p.*, b.title buy_title, b.price buy_price, b.currency buy_cur, b.url buy_url,"
            " b.city buy_city, s.title sell_title, s.price sell_price, s.currency sell_cur,"
            " s.url sell_url, s.city sell_city"
            " FROM pairs p JOIN listings b ON b.uid=p.buy_uid JOIN listings s ON s.uid=p.sell_uid"
            " WHERE p.created>=? ORDER BY p.profit_rub DESC LIMIT ?", (since, limit)).fetchall()

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for t in ("pairs",):
            out[t] = self.conn.execute(f"SELECT COUNT(*) c FROM {t}").fetchone()["c"]
        for src in ("olx", "avito"):
            out[src] = self.conn.execute(
                "SELECT COUNT(*) c FROM listings WHERE source=?", (src,)).fetchone()["c"]
        out["listings"] = self.conn.execute("SELECT COUNT(*) c FROM listings").fetchone()["c"]
        out["sources"] = self.conn.execute(
            "SELECT COUNT(DISTINCT source) c FROM listings").fetchone()["c"]
        out["new_pairs"] = self.conn.execute(
            "SELECT COUNT(*) c FROM pairs WHERE status='new'").fetchone()["c"]
        return out

    def log_run(self, search: str, source: str, fetched: int, stored: int,
                started: int, error: str | None = None) -> None:
        self.conn.execute(
            "INSERT INTO runs (search, source, fetched, stored, started, finished, error)"
            " VALUES (?,?,?,?,?,?,?)",
            (search, source, fetched, stored, started, int(time.time()), error))
        self.conn.commit()

    def set_fx(self, pair: str, rate: float) -> None:
        self.conn.execute(
            "INSERT INTO fx (pair, rate, fetched) VALUES (?,?,?)"
            " ON CONFLICT(pair) DO UPDATE SET rate=excluded.rate, fetched=excluded.fetched",
            (pair, rate, int(time.time())))
        self.conn.commit()

    def get_fx(self, pair: str) -> tuple[float, int] | None:
        row = self.conn.execute("SELECT rate, fetched FROM fx WHERE pair=?", (pair,)).fetchone()
        return (row["rate"], row["fetched"]) if row else None

    def iter_listings(self, source: str | None = None) -> Iterable[sqlite3.Row]:
        q = "SELECT * FROM listings"
        args: tuple = ()
        if source:
            q += " WHERE source=?"
            args = (source,)
        return self.conn.execute(q, args)

    def housekeep(self, keep_days: int = KEEP_DAYS, force: bool = False) -> dict[str, int]:
        """Чистка старого раз в сутки: база бота, работающего месяцами, не должна расти без конца.

        Удаляет объявления, которых не видели `keep_days` дней, их историю цен и
        необработанные пары к ним, а также журнал прогонов старше `keep_days`.
        Сохранённое (сделки) и пары, с которыми уже работали, не трогаются.
        """
        last = float(self.get_meta("housekeep_at") or 0)
        if keep_days <= 0 or (not force and time.time() - last < 86400):
            return {}
        cutoff = int(time.time()) - keep_days * 86400
        c = self.conn
        out = {
            "pairs": c.execute(
                "DELETE FROM pairs WHERE status='new' AND created<? AND (buy_uid IN"
                " (SELECT uid FROM listings WHERE last_seen<?) OR sell_uid IN"
                " (SELECT uid FROM listings WHERE last_seen<?))", (cutoff, cutoff, cutoff)).rowcount,
            "listings": c.execute(
                "DELETE FROM listings WHERE last_seen<? AND uid NOT IN (SELECT uid FROM deals)"
                " AND uid NOT IN (SELECT buy_uid FROM pairs) AND uid NOT IN (SELECT sell_uid FROM pairs)",
                (cutoff,)).rowcount,
            "runs": c.execute("DELETE FROM runs WHERE started<?", (cutoff,)).rowcount,
        }
        out["prices"] = c.execute(
            "DELETE FROM price_log WHERE uid NOT IN (SELECT uid FROM listings)").rowcount
        c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('housekeep_at', ?)", (str(int(time.time())),))
        c.commit()
        c.execute("PRAGMA optimize")
        return out
