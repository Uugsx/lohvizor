"""Переход с Lotvizor на Lot(h)vizor: ничего не теряется, две программы не работают сразу."""
from __future__ import annotations

import sqlite3

import pytest

from lohvizor import app, setup
from lohvizor.config import load


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "home_dir", lambda: tmp_path / "Lohvizor")
    monkeypatch.setattr(setup, "shortcut_file", lambda: tmp_path / "Lot(h)vizor.app")
    monkeypatch.setattr(setup, "autostart_file", lambda: tmp_path / "com.lohvizor.start.plist")
    monkeypatch.setattr(setup, "_run", lambda *a, **kw: True)
    return tmp_path


def test_data_moves_to_the_new_name(home) -> None:
    old = home / "Lotvizor"
    (old / "data/window").mkdir(parents=True)
    (old / "data/window/choice").write_text("dark", encoding="utf-8")
    (old / "config.yaml").write_text("db: data/lotvizor.sqlite3\nhome: RU\n", encoding="utf-8")
    (old / ".env").write_text("TG_TOKEN=x\n", encoding="utf-8")
    with sqlite3.connect(old / "data/lotvizor.sqlite3") as con:
        con.execute("CREATE TABLE t (x)")
        con.execute("INSERT INTO t VALUES (7)")
    con.close()
    new = home / "Lohvizor/config.yaml"
    assert app.migrate(new)
    cfg = load(new)
    assert cfg.home == "RU" and cfg.db.name == "lohvizor.sqlite3"
    with sqlite3.connect(cfg.db) as copy:
        assert copy.execute("SELECT x FROM t").fetchone() == (7,)
    copy.close()
    assert (home / "Lohvizor/.env").is_file() and (home / "Lohvizor/data/window/choice").is_file()
    assert (old / "data/lotvizor.sqlite3").is_file()  # старая папка цела
    assert not app.migrate(new)


def test_old_autostart_and_shortcut_are_gone(home) -> None:
    (home / "Lotvizor.app/Contents/MacOS").mkdir(parents=True)
    (home / "Lotvizor.app/Contents/MacOS/lotvizor").write_text("#!/bin/sh", encoding="utf-8")
    (home / "com.lotvizor.start.plist").write_text("x", encoding="utf-8")
    assert app.retire()
    assert not (home / "Lotvizor.app").exists() and not (home / "com.lotvizor.start.plist").exists()
    assert not app.retire()


def test_foreign_folder_with_the_old_name_is_kept(home) -> None:
    (home / "Lotvizor.app").mkdir()
    (home / "Lotvizor.app/note").write_text("x", encoding="utf-8")
    app.retire()
    assert (home / "Lotvizor.app/note").is_file()


def test_old_base_is_found_next_to_config(tmp_path) -> None:
    (tmp_path / "data").mkdir()
    (tmp_path / "data/lotvizor.sqlite3").write_bytes(b"")
    (tmp_path / "config.yaml").write_text("db: data/lohvizor.sqlite3\n", encoding="utf-8")
    assert load(tmp_path / "config.yaml").db.name == "lotvizor.sqlite3"
