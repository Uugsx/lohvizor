"""Общие фикстуры и подъём пути для запуска тестов без установки пакета."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"

SRC = ROOT / "src"
if SRC.is_dir() and str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@pytest.fixture
def bot(tmp_path):
    """Бот на временной базе, без сети и без настоящего Telegram."""
    from lohvizor.bot import Bot
    from lohvizor.db import Db

    from .test_bot import CHAT, FakeTg
    from .test_smoke import StubFx, make_cfg

    cfg = make_cfg(tmp_path)
    b = Bot(cfg, Db(cfg.db), None, StubFx(), FakeTg(), {CHAT})
    b.feed = []
    b.send_gap = 0  # в тестах карточки шлём без паузы
    b.fetch = lambda sub, source: list(b.feed)
    yield b
    b.db.close()


@pytest.fixture(autouse=True)
def no_real_window(monkeypatch):
    """Настоящее окно на экране тестам не нужно."""
    monkeypatch.setenv("LOHVIZOR_BROWSER", "1")
    monkeypatch.setenv("TZ", "UTC")  # валюта по умолчанию не должна зависеть от того, где запущены тесты


@pytest.fixture(autouse=True)
def no_release_check(monkeypatch):
    """GitHub о новой версии тесты не спрашивают."""
    from lohvizor import __version__, updates
    monkeypatch.setattr(updates, "latest", lambda: {"version": __version__, "file": "", "page": ""})


@pytest.fixture(autouse=True)
def russian_console(monkeypatch):
    """Тексты консоли зависят от языка системы, в CI он английский."""
    monkeypatch.setenv("LC_ALL", "ru_RU.UTF-8")


@pytest.fixture(autouse=True)
def no_real_rates(monkeypatch):
    """За курсами на cbu.uz тесты не ходят: с настоящим клиентом сразу «нет связи», подставной работает как был."""
    from lohvizor.fx import Fx
    from lohvizor.http_client import Fetcher
    live = Fx._live

    def quiet(self):
        if isinstance(self._fetcher, Fetcher):
            raise OSError("в тестах сети нет")
        return live(self)
    monkeypatch.setattr(Fx, "_live", quiet)


@pytest.fixture
def web(tmp_path):
    """Программа и клиент к ней, курсы постоянные."""
    from fastapi.testclient import TestClient

    from lohvizor import server

    from .test_server import yaml_cfg
    from .test_smoke import StubFx

    api = server.create_app(str(yaml_cfg(tmp_path)))
    api.lohvizor.fx = StubFx()
    yield api.lohvizor, TestClient(api, raise_server_exceptions=False)
    api.lohvizor.db.close()


@pytest.fixture(autouse=True)
def quick_base(monkeypatch):
    """Временная база не ждёт, пока диск подтвердит каждую запись: на Windows это половина времени тестов."""
    from lohvizor import db
    make = db._Conn.__init__

    def quick(self, *args, **kw):
        make(self, *args, **kw)
        self.execute("PRAGMA synchronous=OFF")
    monkeypatch.setattr(db._Conn, "__init__", quick)


@pytest.fixture(autouse=True)
def no_time_zone(monkeypatch):
    """Страну по часам задаёт сам тест: иначе в Ташкенте и на GitHub ответы были бы разными."""
    from lohvizor import zone
    monkeypatch.setattr(zone, "name", lambda: "Etc/UTC")
