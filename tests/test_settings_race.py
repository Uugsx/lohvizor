"""Два сохранения настроек одновременно (язык при загрузке и страна) не портят config.yaml."""
from __future__ import annotations

import threading

import pytest
import yaml

from lotvizor import server
from lotvizor.config import load

from .test_server import yaml_cfg


def test_parallel_saves_keep_config_valid(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    app = api.lotvizor
    errors = []

    def save(key, value):
        for _ in range(30):
            try:
                app.save_yaml({key: value})
            except Exception as exc:  # битый файл на чтении
                errors.append(exc)
    threads = [threading.Thread(target=save, args=a) for a in (("lang", "ru"), ("home", "UZ"), ("sources", ["olx"]))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    raw = yaml.safe_load(app.cfg_path.read_text(encoding="utf-8"))
    assert errors == []
    assert (raw["lang"], raw["home"], raw["sources"], raw["db"]) == ("ru", "UZ", ["olx"], "db.sqlite3")
    assert not list(tmp_path.glob(".config.yaml.*.tmp"))
    app.db.close()


def test_busy_file_is_retried(tmp_path, monkeypatch):
    """На Windows файл, который сейчас читает бот, подменить нельзя: пробуем ещё раз."""
    import os as _os

    from lotvizor import server as srv

    api = srv.create_app(str(yaml_cfg(tmp_path)))
    app = api.lotvizor
    real, calls = _os.replace, []

    def flaky(src, dst):
        calls.append(dst)
        if len(calls) < 3:
            raise PermissionError("busy")
        real(src, dst)

    monkeypatch.setattr(srv.os, "replace", flaky)
    app.save_yaml({"lang": "en"})
    assert len(calls) == 3
    assert load(app.cfg_path).lang == "en"
    monkeypatch.setattr(srv.os, "replace", lambda *a: (_ for _ in ()).throw(PermissionError("busy")))
    with pytest.raises(PermissionError):
        app.save_yaml({"lang": "ru"})
    assert not list(tmp_path.glob(".*.tmp"))
    app.db.close()
