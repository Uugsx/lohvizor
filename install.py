"""Установка lohvizor: python install.py. Работает на Windows, Linux и macOS."""
import locale
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


RUSSIAN = ("ru", "uk", "be", "kk", "ky", "uz", "tg", "hy")


def say(russian, english):
    lang = os.environ.get("LC_ALL") or os.environ.get("LANG") or locale.getlocale()[0] or ""
    print(russian if lang.lower().startswith(RUSSIAN) else english, flush=True)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if sys.version_info < (3, 11):  # noqa: UP036
        now = sys.version.split()[0]
        say(f"Нужен Python 3.11 или новее, сейчас {now}. Скачать: https://www.python.org/downloads/",
            f"Python 3.11 or newer is required, found {now}. Download: https://www.python.org/downloads/")
        return 1
    if not PYTHON.exists():
        say("Создаю окружение…", "Creating the environment…")
        if subprocess.call([sys.executable, "-m", "venv", str(VENV)]):
            say("Не вышло. На Debian и Ubuntu сначала: sudo apt install python3-venv",
                "Failed. On Debian and Ubuntu first run: sudo apt install python3-venv")
            return 1
    say("Ставлю зависимости, это займёт пару минут…", "Installing dependencies, this takes a couple of minutes…")
    if subprocess.call([str(PYTHON), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                        "-e", str(ROOT)]):
        say("Зависимости не установились, причина выше.", "Dependencies failed to install, see above.")
        return 1
    if "--no-setup" in sys.argv:
        return 0
    subprocess.call([str(PYTHON), "-m", "lohvizor", "shortcut"], cwd=str(ROOT))
    say("Готово. Telegram-бота можно подключить на странице программы.",
        "Done. You can connect the Telegram bot on the program page.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
