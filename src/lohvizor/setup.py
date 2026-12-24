"""Первая настройка и автозапуск: одинаково на Windows, Linux и macOS."""
from __future__ import annotations

import getpass
import os
import plistlib
import secrets
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from . import __version__, icon
from .bot import Telegram
from .i18n import echo, tr

LINK_TIMEOUT = 300  # сек: сколько ждём нажатия «Старт» в Telegram
SERVICE = "com.lohvizor.start"


# --- файлы --------------------------------------------------------------
def ensure_config(path: str | Path) -> bool:
    """Создать config.yaml из примера, если его нет."""
    target = Path(path).expanduser().resolve()
    if target.exists():
        return False
    here = Path(__file__).resolve()
    for sample in (here.parent / "config.example.yaml", here.parents[2] / "config.example.yaml"):
        if sample.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(sample, target)
            return True
    raise FileNotFoundError("не найден config.example.yaml")


def env_path(config: str | Path) -> Path:
    return Path(config).expanduser().resolve().parent / ".env"


def _pair(line: str) -> tuple[str, str] | None:
    key, sep, value = line.strip().removeprefix("export ").partition("=")
    key = key.strip()
    if not sep or not key or key.startswith("#"):
        return None
    value = value.strip()
    if value[:1] in ("'", '"') and value.find(value[0], 1) > 0:
        value = value[1:value.find(value[0], 1)]
    else:
        value = value.split(" #")[0].strip()
    return key, value


def load_env(path: Path) -> None:
    """Переменные из .env. Уже заданные в окружении важнее файла."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        pair = _pair(line)
        if pair and not os.environ.get(pair[0]):
            os.environ[pair[0]] = pair[1]


def save_env(path: Path, values: dict[str, str]) -> None:
    """Обновить ключи, не трогая остальные строки. Файл доступен только владельцу."""
    left = dict(values)
    lines = []
    for line in path.read_text(encoding="utf-8-sig").splitlines() if path.is_file() else []:
        pair = _pair(line)
        if pair and pair[0] in values:
            if pair[0] in left:
                lines.append(f"{pair[0]}={left.pop(pair[0])}")
            continue
        lines.append(line)
    lines += [f"{k}={v}" for k, v in left.items()]
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    path.chmod(0o600)
    os.environ.update(values)


# --- мастер -------------------------------------------------------------
def yes(question: str, default: bool) -> bool:
    answer = input(f"{tr(question)} [{'Д/н' if default else 'д/Н'}]: ").strip().lower()
    return answer[:1] in ("д", "y", "l") if answer else default  # l: «д» в английской раскладке


def wait_chat(tg: Any, code: str, timeout: float = LINK_TIMEOUT) -> str | None:
    """Ждём /start с одноразовым кодом: чужой чат так не привяжется."""
    end = time.monotonic() + timeout
    offset = 0
    while time.monotonic() < end:
        res = tg.call("getUpdates", {"timeout": 20, "offset": offset, "allowed_updates": ["message"]}, 30)
        if not res.get("ok"):
            if res.get("error_code") == 409:
                echo("Этот бот уже запущен в другом окне. Останови его, я подожду.")
            time.sleep(3)
            continue
        for upd in res["result"]:
            offset = upd["update_id"] + 1
            msg = upd.get("message") or {}
            parts = (msg.get("text") or "").split()
            if len(parts) == 2 and parts[0].split("@")[0] == "/start" and parts[1] == code:
                tg.call("getUpdates", {"timeout": 0, "offset": offset})  # подтвердить прочтение
                return str(msg["chat"]["id"])
    return None


def ask_token() -> tuple[str, str] | None:
    """Токен и имя бота. Ввод скрыт, пустая строка пропускает шаг."""
    echo("\nНужен свой бот, это займёт минуту:\n"
          "  1. Открой в Telegram https://t.me/BotFather и отправь /newbot\n"
          "  2. Придумай имя и адрес, который кончается на bot\n"
          "  3. Скопируй токен вида 123456:ABC и вставь сюда\n"
          "При вставке символы не видны, это нормально. Enter без текста пропускает шаг.")
    while True:
        token = getpass.getpass("Токен: ").strip()
        if not token:
            return None
        me = Telegram(token).call("getMe")
        if me.get("ok"):
            return token, me["result"]["username"]
        echo("Нет связи с Telegram, проверь интернет или VPN." if me.get("error_code") == 0
              else "Telegram не принял токен, скопируй его ещё раз целиком.")


def setup(config: str, token_env: str = "TG_TOKEN", chat_env: str = "TG_CHAT") -> int:
    env = env_path(config)
    token, name = os.environ.get(token_env, ""), ""
    if token:
        me = Telegram(token).call("getMe")
        name = me["result"]["username"] if me.get("ok") else ""
        if not name:
            echo("Сохранённый токен не проходит проверку.")
        if not name or not yes(f"Уже настроен бот @{name}. Оставить его?", True):
            token = ""
    if not token:
        got = ask_token()
        if not got:
            echo("Бот пропущен. Вернуться к нему: lohvizor setup")
            return 0
        token, name = got
        save_env(env, {token_env: token, chat_env: ""})
        echo(f"Бот @{name} подключён.")
    if not os.environ.get(chat_env) or not yes("Чат уже привязан. Оставить его?", True):
        code = secrets.token_hex(8)
        echo(f"\nОткрой ссылку и нажми «Старт»:\n  https://t.me/{name}?start={code}\nЖду до 5 минут…")
        tg = Telegram(token)
        chat = wait_chat(tg, code)
        if not chat:
            echo("Не дождался. Запусти ещё раз: lohvizor setup")
            return 1
        save_env(env, {chat_env: chat})
        tg.call("sendMessage", {"chat_id": chat, "text": "Готово, бот привязан к этому чату. "
                                "После запуска создай подписку: /new iphone 13 128"})
        echo("Чат привязан, бот отвечает только тебе.")
    return 0


# --- автозапуск ---------------------------------------------------------
def quiet_python() -> Path:
    exe = Path(sys.executable)
    if sys.platform == "win32" and exe.with_name("pythonw.exe").exists():
        return exe.with_name("pythonw.exe")  # без окна консоли
    return exe


def program() -> list[str]:
    """Чем запускать программу: собранным приложением или Python с модулем."""
    if getattr(sys, "frozen", False):
        return [os.environ.get("APPIMAGE") or sys.executable]  # AppImage распакован лишь на время работы
    return [str(quiet_python()), "-m", "lohvizor"]


def start_command(config: str) -> list[str]:
    cfg = Path(config).expanduser().resolve()
    return [*program(), str(cfg), "start", "--no-browser",
            "--log", str(cfg.parent / "data" / "lohvizor.log")]


def autostart_file(platform: str = sys.platform) -> Path:
    if platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return base / "Microsoft/Windows/Start Menu/Programs/Startup/lohvizor.vbs"
    if platform == "darwin":
        return Path.home() / "Library/LaunchAgents" / f"{SERVICE}.plist"
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "systemd/user/lohvizor.service"


def _quoted(command: list[str]) -> str:
    """Кавычки для systemd и .desktop."""
    return " ".join('"' + p.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"'
                    for p in command)


def autostart_body(command: list[str], platform: str = sys.platform) -> bytes:
    if platform == "win32":
        line = " ".join(f'""{part}""' for part in command)
        # UTF-16: иначе wscript не прочтёт кириллицу в пути
        return f'CreateObject("WScript.Shell").Run "{line}", 0, False\r\n'.encode("utf-16")
    if platform == "darwin":
        return plistlib.dumps({"Label": SERVICE, "ProgramArguments": command,
                               "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False}})
    line = _quoted(command).replace("$", "$$")
    return ("[Unit]\nDescription=lohvizor\nAfter=network-online.target\n\n"
            f"[Service]\nExecStart={line}\nRestart=on-failure\nRestartSec=10\n\n"
            "[Install]\nWantedBy=default.target\n").encode()


# пути идут через окружение: так в PowerShell не нужно экранировать кавычки и кириллицу
WINDOWS_LINK = (
    "$s = New-Object -ComObject WScript.Shell; "
    "$l = $s.CreateShortcut((Join-Path $s.SpecialFolders('Desktop') 'Lot(h)vizor.lnk')); "
    "$l.TargetPath = $env:LV_EXE; $l.Arguments = $env:LV_ARGS; $l.WorkingDirectory = $env:LV_DIR; $l.IconLocation = $env:LV_ICON; $l.Save()")


def shortcut_file() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Desktop" / "Lot(h)vizor.app"
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return base / "applications" / "lohvizor.desktop"


def mac_app(path: Path, command: list[str]) -> None:
    """Обычная программа для macOS: без терминала, запускает фоновый процесс и выходит."""
    old = path.with_suffix(".command")  # ярлык прошлой версии открывал терминал
    if old.is_file() and "-m lohvizor" in old.read_text(encoding="utf-8", errors="replace"):
        old.unlink()
    exe = path / "Contents/MacOS/lohvizor"
    exe.parent.mkdir(parents=True, exist_ok=True)
    (path / "Contents/Resources").mkdir(exist_ok=True)
    (path / "Contents/Resources/lohvizor.icns").write_bytes(icon.icns())
    (path / "Contents/Info.plist").write_bytes(plistlib.dumps({
        "CFBundleName": "Lot(h)vizor", "CFBundleIdentifier": "com.lohvizor.app",
        "CFBundleExecutable": "lohvizor", "CFBundleIconFile": "lohvizor",
        "CFBundlePackageType": "APPL", "CFBundleShortVersionString": __version__, "LSUIElement": True}))
    exe.write_text(
        f"#!/bin/sh\n{shlex.join(command)} || osascript -e 'display alert \"Lot(h)vizor не запустился\" "
        "message \"Подробности в файле data/lohvizor.log в папке программы.\"'\n", encoding="utf-8")
    exe.chmod(0o755)


def linux_entry(command: list[str], icon_path: Path) -> str:
    return ("[Desktop Entry]\nType=Application\nName=Lot(h)vizor\nTerminal=false\n"
            f"Icon={icon_path}\nExec={_quoted(command)}\n")


def shortcut(config: str) -> int:
    """Ярлык запуска: рабочий стол на Windows и macOS, меню программ на Linux."""
    cfg = Path(config).expanduser().resolve()
    command = [*program(), str(cfg), "launch"]
    data = cfg.parent / "data"
    try:
        data.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            (data / "lohvizor.ico").write_bytes(icon.ico())
            env = {**os.environ, "LV_EXE": command[0], "LV_DIR": str(cfg.parent),
                   "LV_ICON": str(data / "lohvizor.ico"), "LV_ARGS": subprocess.list2cmdline(command[1:])}
            if not _run("powershell", "-NoProfile", "-Command", WINDOWS_LINK, env=env):
                raise OSError(0, "Windows не разрешила")
        elif sys.platform == "darwin":
            mac_app(shortcut_file(), command)
        else:
            path = shortcut_file()
            path.parent.mkdir(parents=True, exist_ok=True)
            (data / "lohvizor.png").write_bytes(icon.png(256))
            path.write_text(linux_entry(command, data / "lohvizor.png"), encoding="utf-8")
            path.chmod(0o755)
    except OSError as exc:
        echo(f"Ярлык не создался ({exc.strerror}), запускай start.bat или start.sh")
        return 1
    echo("Ярлык Lot(h)vizor " + ("есть в меню программ." if sys.platform.startswith("linux")
                               else "лежит на рабочем столе."))
    return 0


def spawn(command: list[str]) -> None:
    """Фоновый процесс, который переживёт закрытие терминала."""
    extra: dict[str, Any] = {"start_new_session": True}
    if sys.platform == "win32":
        extra = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **extra,
                     env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})


def _run(*command: str, env: dict[str, str] | None = None) -> bool:
    try:
        return subprocess.run(command, capture_output=True, check=False, env=env).returncode == 0
    except OSError:
        return False


def autostart(config: str, enable: bool, now: bool = True) -> int:
    """Запуск вместе с системой от имени пользователя, без прав администратора.

    now=False только меняет настройку: так программа не останавливает саму себя со страницы.
    """
    path = autostart_file()
    domain = f"gui/{os.getuid()}" if sys.platform == "darwin" else ""
    linux = not domain and sys.platform != "win32"
    at_once = ("--now",) if now else ()
    if domain and now:
        _run("launchctl", "bootout", f"{domain}/{SERVICE}")
    if not enable:
        if linux:
            _run("systemctl", "--user", "disable", *at_once, "lohvizor")
        path.unlink(missing_ok=True)
        echo("Автозапуск выключен.")
        return 0
    command = start_command(config)
    Path(command[-1]).parent.mkdir(parents=True, exist_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(autostart_body(command))
    ok = True  # Windows и macOS сами прочитают файл при следующем входе
    if linux:
        ok = _run("systemctl", "--user", "daemon-reload") \
            and _run("systemctl", "--user", "enable", *at_once, "lohvizor")
    elif now:
        ok = _run("wscript.exe", str(path)) if not domain else _run("launchctl", "bootstrap", domain, str(path))
    if not ok:
        echo(f"Файл автозапуска создан, но система его не приняла: {path}")
        return 1
    echo("Автозапуск включён." + (f" Программа уже работает: http://127.0.0.1:8765\nЛог: {command[-1]}" if now else ""))
    return 0
