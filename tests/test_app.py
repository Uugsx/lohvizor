from __future__ import annotations

import sqlite3
import sys

import pytest

from lohvizor import __version__, app, cli, setup
from lohvizor.config import load


@pytest.fixture
def places(tmp_path, monkeypatch):
    """Старая копия из архива и чистая личная папка, настоящая система не затрагивается."""
    old = tmp_path / "старая папка"
    (old / "data").mkdir(parents=True)
    link, auto = tmp_path / "link.desktop", tmp_path / "auto.plist"
    monkeypatch.setattr(app, "home_dir", lambda: tmp_path / "home")
    monkeypatch.setattr(setup, "shortcut_file", lambda: link)
    monkeypatch.setattr(setup, "autostart_file", lambda: auto)
    return old, link, auto, tmp_path / "home" / "config.yaml"


def test_migrate_copies_settings_token_and_base(places):
    old, link, _, new = places
    (old / "config.yaml").write_text("db: data/my.sqlite3\nhome: UZ\n", encoding="utf-8")
    (old / ".env").write_text("TG_TOKEN=x\n", encoding="utf-8")
    con = sqlite3.connect(old / "data/my.sqlite3")
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE t (x)")
    con.execute("INSERT INTO t VALUES (5)")
    con.commit()  # соединение открыто: так выглядит работающая старая копия
    link.write_text(f"#!/bin/sh\n'/x/python' -m lohvizor '{old / 'config.yaml'}' launch\n", encoding="utf-8")
    assert app.migrate(new)
    assert load(new).home == "UZ"
    with sqlite3.connect(load(new).db) as copy:
        assert copy.execute("SELECT x FROM t").fetchone() == (5,)
    copy.close()
    con.close()
    assert (new.parent / ".env").read_text(encoding="utf-8") == "TG_TOKEN=x\n"
    assert (old / "config.yaml").exists()
    assert not app.migrate(new)  # второй запуск ничего не перезаписывает


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16", "utf-16-le"])
def test_old_config_found_in_any_shortcut(places, encoding):
    old, _, auto, _ = places
    (old / "config.yaml").write_text("{}", encoding="utf-8")
    auto.write_bytes(f'Run ""py"" ""{old / "config.yaml"}"" ""start""'.encode(encoding))
    assert app.old_config() == old / "config.yaml"


def test_nothing_to_migrate(places):
    assert not app.migrate(places[3])
    assert not places[3].exists()


def test_frozen_program_runs_itself(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "/opt/Lohvizor")
    monkeypatch.delenv("APPIMAGE", raising=False)
    assert setup.program() == ["/opt/Lohvizor"]
    monkeypatch.setenv("APPIMAGE", "/home/me/Lohvizor.AppImage")
    assert setup.start_command("c.yaml")[0] == "/home/me/Lohvizor.AppImage"


@pytest.mark.parametrize(("state", "restart"), [("same", False), ("old", True), ("other", True)])
def test_launch_replaces_old_copy(tmp_path, monkeypatch, state, restart):
    config = tmp_path / "config.yaml"
    config.write_text("{}", encoding="utf-8")
    own = {"avito": {}, "version": __version__, "db": str(load(config).db)}
    now = [{"same": own, "old": {**own, "version": "1.0.0"}, "other": {**own, "db": "/x"}}[state]]
    log = []
    monkeypatch.setattr(cli, "running_state", lambda url: now[0])
    monkeypatch.setattr(cli, "stop_running", lambda url: (log.append("stop"), now.__setitem__(0, {})))
    monkeypatch.setattr(setup, "spawn", lambda command: (log.append("start"), now.__setitem__(0, own)))
    monkeypatch.setattr("webbrowser.open", lambda url: log.append("open"))
    assert cli.main([str(config), "launch"]) == 0
    assert log == (["stop", "start", "open"] if restart else ["open"])


def test_launch_prefers_own_window(tmp_path, monkeypatch):
    """Окно открылось: браузер не трогаем."""
    from lohvizor import window
    config = tmp_path / "config.yaml"
    config.write_text("{}", encoding="utf-8")
    log = []
    monkeypatch.setattr(cli, "running_state", lambda url: {"avito": {}, "version": __version__, "db": str(load(config).db)})
    monkeypatch.setattr("webbrowser.open", lambda url: log.append("browser"))
    monkeypatch.setattr(window, "show", lambda url, data, check=False: log.append("window") or True)
    assert cli.main([str(config), "launch"]) == 0
    assert log == ["window"]


def test_window_only_where_it_works(monkeypatch):
    from lohvizor import window
    monkeypatch.delenv("LOHVIZOR_BROWSER", raising=False)
    assert window.possible("darwin") and not window.possible("linux")
    monkeypatch.setattr(window, "has_webview2", lambda: False)
    assert not window.possible("win32")  # старый движок страницу не покажет
    monkeypatch.setenv("LOHVIZOR_BROWSER", "1")
    assert not window.possible("darwin")


def test_window_closes_after_program_stops(monkeypatch):
    """Один сбой связи окно не закрывает, выключенная программа закрывает."""
    import threading

    from lohvizor import window
    answers, log = [False, True, False, False, False], []
    monkeypatch.setattr(window, "LOOK_AGAIN", 0)
    monkeypatch.setattr(window, "BYE", 0)
    monkeypatch.setattr(window, "alive", lambda url: answers.pop(0))
    window.follow("http://127.0.0.1:1", lambda: log.append("close"), threading.Event())
    assert log == ["close"] and not answers


def test_version_is_the_same_everywhere():
    import tomllib
    from pathlib import Path
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["version"] == __version__


def test_watch_survives_failed_run_and_stops_cleanly(tmp_path, monkeypatch, capsys):
    """Сбой одного прогона не роняет watch, Ctrl+C выходит без трейсбека."""
    from .test_server import yaml_cfg
    runs = []

    def run_search(*a, **k):
        runs.append(1)
        raise RuntimeError("площадка упала")

    def sleep(_):
        raise KeyboardInterrupt
    monkeypatch.setattr(cli, "run_search", run_search)
    monkeypatch.setattr(cli.time, "sleep", sleep)
    cfg = yaml_cfg(tmp_path)
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(
        "searches: []", "searches:\n  - {name: a, query: iphone}\n  - {name: b, query: ps5}"), encoding="utf-8")
    assert cli.main([str(cfg), "watch"]) == 0
    out = capsys.readouterr().out
    assert len(runs) == 2  # второй поиск прогнан, хотя первый упал
    assert "площадка упала" in out
    assert "стоп" in out


def test_no_command_shows_help(capsys):
    """«lohvizor» и «lohvizor config.yaml» без команды показывают список команд, а не ошибку."""
    from lohvizor import cli

    for argv in ([], ["config.yaml"]):
        assert cli.main(argv) == 0
        out = capsys.readouterr().out
        assert "start" in out
        assert "lohvizor start" in out


def test_help_in_english_on_english_system(monkeypatch, capsys):
    """На английской системе --help по-английски: подсказки переводятся, как и остальной вывод."""
    from lohvizor import cli, i18n

    monkeypatch.setattr(i18n, "system_lang", lambda: "en")
    with pytest.raises(SystemExit):
        cli.main(["probe", "--help"])
    out = capsys.readouterr().out
    assert "site key, for example olx or avito" in out
    assert not any("а" <= ch <= "я" for ch in out.lower())


@pytest.mark.parametrize(("release", "engine", "works"), [
    (528040, "120.0.2210.91", True), (528040, "0.0.0.0", False), (528040, None, False), (393295, "120.0.2210.91", False)])
def test_windows_engine_is_checked_like_the_library_does(monkeypatch, release, engine, works):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from lohvizor import window

    def value(path, name):
        found = release if name == "Release" else engine if "WOW6432Node" in path else None
        if found is None:
            raise FileNotFoundError(path)
        return found, 1
    monkeypatch.setitem(sys.modules, "winreg", SimpleNamespace(
        HKEY_LOCAL_MACHINE=1, HKEY_CURRENT_USER=2, OpenKey=lambda root, path: nullcontext(path), QueryValueEx=value))
    monkeypatch.setattr("platform.machine", lambda: "AMD64")
    assert window.has_webview2("win32") is works
