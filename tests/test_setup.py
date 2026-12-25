from __future__ import annotations

import os
import plistlib
import sys

import pytest

from lohvizor import cli, setup
from lohvizor.bot import Bot
from lohvizor.config import load
from lohvizor.db import Db

from .test_bot import FakeTg
from .test_smoke import StubFx


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for key in ("TG_TOKEN", "TG_CHAT", "OTHER"):
        monkeypatch.setenv(key, "")


class LinkTg:
    """Чужой /start без кода приходит раньше владельца."""

    def __init__(self):
        self.sent = []

    def call(self, method, payload=None, timeout=20):
        if method == "getMe":
            return {"ok": True, "result": {"username": "my_bot"}}
        if method == "getUpdates" and payload["offset"] == 0:
            return {"ok": True, "result": [
                {"update_id": 1, "message": {"text": "/start", "chat": {"id": 666}}},
                {"update_id": 2, "message": {"text": "/start wrong", "chat": {"id": 666}}},
                {"update_id": 3, "message": {"text": "/start code", "chat": {"id": 42}}}]}
        self.sent.append((method, payload))
        return {"ok": True, "result": []}


def test_env_roundtrip(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# мой файл\nexport OTHER='a b' # x\nTG_TOKEN=old\n", encoding="utf-8")
    setup.save_env(env, {"TG_TOKEN": "1:new", "TG_CHAT": "-5"})
    text = env.read_text(encoding="utf-8")
    assert text == "# мой файл\nexport OTHER='a b' # x\nTG_TOKEN=1:new\nTG_CHAT=-5\n"
    os.environ["TG_CHAT"] = "из окружения"
    setup.load_env(env)
    assert (os.environ["OTHER"], os.environ["TG_CHAT"]) == ("a b", "из окружения")
    if sys.platform != "win32":
        assert env.stat().st_mode & 0o777 == 0o600


def test_wizard_links_only_owner(tmp_path, monkeypatch, capsys):
    tg = LinkTg()
    monkeypatch.setattr(setup, "Telegram", lambda token: tg)
    monkeypatch.setattr(setup.getpass, "getpass", lambda prompt: "1:secret")
    monkeypatch.setattr(setup.secrets, "token_hex", lambda n: "code")
    monkeypatch.setattr("builtins.input", lambda q: "")
    made = []
    monkeypatch.setattr(setup, "shortcut", made.append)
    config = tmp_path / "config.yaml"
    assert cli.main([str(config), "setup"]) == 0
    assert config.exists()
    assert made == [str(config)]
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "TG_TOKEN=1:secret\nTG_CHAT=42\n"
    out = capsys.readouterr().out
    assert "https://t.me/my_bot?start=code" in out
    assert "secret" not in out


def test_autostart_files():
    command = ["/путь с пробелом/python", "-m", "lohvizor", "100%.yaml"]
    assert plistlib.loads(setup.autostart_body(command, "darwin"))["ProgramArguments"] == command
    unit = setup.autostart_body(command, "linux").decode()
    assert 'ExecStart="/путь с пробелом/python" "-m" "lohvizor" "100%%.yaml"' in unit
    vbs = setup.autostart_body(command, "win32").decode("utf-16")
    assert '.Run """/путь с пробелом/python"" ""-m""' in vbs


def test_bot_reloads_config(tmp_path):
    path = tmp_path / "config.yaml"
    setup.ensure_config(path)
    cfg = load(path)
    bot = Bot(cfg, Db(cfg.db), None, StubFx(), FakeTg(), set())
    path.write_text("econ: {shipping_rub: 7}\n", encoding="utf-8")
    os.utime(path, (1, 1))
    bot.reload_config()
    assert bot.cfg.econ["shipping_rub"] == 7
    bot.db.close()


def test_old_database_is_picked_up(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "arbix.sqlite3").touch()
    path = tmp_path / "config.yaml"
    setup.ensure_config(path)
    assert load(path).db.name == "arbix.sqlite3"
    (tmp_path / "data" / "lohvizor.sqlite3").touch()
    assert load(path).db.name == "lohvizor.sqlite3"


def test_shortcut_files(tmp_path):
    command = ["/моя папка/python", "-m", "lohvizor"]
    assert 'Exec="/моя папка/python" "-m" "lohvizor"\n' in setup.linux_entry(command, tmp_path / "i.png")
    app = tmp_path / "Рабочий стол" / "Lot(h)vizor.app"
    app.parent.mkdir()
    old = app.with_suffix(".command")
    old.write_text("exec python -m lohvizor x start", encoding="utf-8")
    setup.mac_app(app, command)
    setup.mac_app(app, command)  # повторное создание не падает
    assert not old.exists()
    assert plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleExecutable"] == "lohvizor"
    assert "'/моя папка/python' -m lohvizor ||" in (app / "Contents/MacOS/lohvizor").read_text(encoding="utf-8")
    assert (app / "Contents/Resources/lohvizor.icns").read_bytes()[:4] == b"icns"


def test_launch_starts_background_once(tmp_path, monkeypatch):
    spawned, opened = [], []
    monkeypatch.setattr(cli, "already_running", lambda url: bool(spawned))
    monkeypatch.setattr(setup, "spawn", spawned.append)
    monkeypatch.setattr("webbrowser.open", opened.append)
    for _ in range(2):
        assert cli.main([str(tmp_path / "config.yaml"), "launch", "--port", "9"]) == 0
    assert len(spawned) == 1
    assert spawned[0][-2:] == ["--port", "9"]
    assert opened == [f"http://127.0.0.1:9/?v={cli.__version__}"] * 2


def test_second_start_only_opens_browser(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(cli, "already_running", lambda url: True)
    monkeypatch.setattr("webbrowser.open", opened.append)
    monkeypatch.setattr(cli, "_boot", lambda path: pytest.fail("второй экземпляр"))
    assert cli.main([str(tmp_path / "config.yaml"), "start"]) == 0
    assert opened == ["http://127.0.0.1:8765"]
