"""Копия данных одним файлом: база и настройки. Токены и пароли прокси в неё не попадают."""
from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .config import Config
from .db import Db

BASE, SETTINGS = "base.sqlite3", "settings.json"
KEYS = ("home", "cur", "lang", "econ", "match", "routes", "sources")
MAX_BYTES = 2_000_000_000
KEEP_SAFE = 3  # сколько баз «до восстановления» держим рядом
NEEDED = {"listings", "deals", "subs"}


class BackupError(ValueError):
    """Файл не подходит: человеку показываем текст как есть."""


def folder(db: Db) -> Path:
    """«Загрузки», а на сервере без них папка рядом с базой."""
    loads = Path.home() / "Downloads"
    place = loads if loads.is_dir() else db.path.parent / "backups"
    place.mkdir(parents=True, exist_ok=True)
    return place


def _copy(source: sqlite3.Connection, target: Path) -> None:
    out = sqlite3.connect(target)
    try:
        source.backup(out)
        out.execute("PRAGMA journal_mode=DELETE")  # один файл, без хвостов рядом
    finally:
        out.close()


def save(db: Db, cfg: Config, place: Path | None = None) -> Path:
    """Собрать копию, вернуть путь к файлу."""
    place = place or folder(db)
    target = place / f"Lohvizor-{time.strftime('%Y-%m-%d-%H%M%S')}.zip"
    settings = {k: getattr(cfg, k) for k in KEYS}
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / BASE
        _copy(db.conn, base)
        half = target.with_suffix(".part")
        try:
            with zipfile.ZipFile(half, "w", zipfile.ZIP_DEFLATED) as z:
                z.write(base, BASE)
                z.writestr(SETTINGS, json.dumps(settings, ensure_ascii=False, indent=1, default=str))
            half.replace(target)
        finally:
            half.unlink(missing_ok=True)
    return target


def check(data: bytes) -> None:
    """Копия ли это. Базу не трогает: спрашивать про замену есть смысл только после этого."""
    _unpack(data, lambda new: None)


def restore(db: Db, data: bytes) -> dict[str, Any]:
    """Заменить базу содержимым копии. Нынешняя остаётся рядом в before-restore.sqlite3. Возвращает настройки из копии."""
    def put(new: sqlite3.Connection) -> None:
        safe = db.path.with_name("before-restore.sqlite3")
        for n in range(KEEP_SAFE - 1, 0, -1):  # прежние запасные сдвигаем: второе восстановление подряд не сотрёт исходную базу
            old = safe if n == 1 else safe.with_name(f"before-restore-{n}.sqlite3")
            if old.exists():
                old.replace(safe.with_name(f"before-restore-{n + 1}.sqlite3"))
        _copy(db.conn, safe)
        new.backup(db.conn)

    settings = _unpack(data, put)
    fresh = Db(db.path)  # копия могла быть из старой версии: добавит недостающие столбцы
    fresh.close()
    return {k: settings[k] for k in KEYS if settings.get(k)}


def _unpack(data: bytes, use: Callable[[sqlite3.Connection], None]) -> dict[str, Any]:
    """Проверить копию и отдать её базу в use. Возвращает настройки из копии."""
    wrong = "Это не копия Lot(h)vizor или файл повреждён"
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / BASE
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if z.getinfo(BASE).file_size > MAX_BYTES or z.getinfo(SETTINGS).file_size > 5_000_000:
                    raise BackupError("Копия слишком большая")
                base.write_bytes(z.read(BASE))
                settings = json.loads(z.read(SETTINGS))
        except BackupError:
            raise
        except (zipfile.BadZipFile, KeyError, ValueError, OSError, RuntimeError):
            raise BackupError(wrong) from None
        new = sqlite3.connect(base)
        try:
            names = {r[0] for r in new.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not names >= NEEDED or new.execute("PRAGMA quick_check").fetchone()[0] != "ok" or not isinstance(settings, dict):
                raise BackupError(wrong)
            use(new)
        except sqlite3.DatabaseError:
            raise BackupError(wrong) from None
        finally:
            new.close()
    return settings
