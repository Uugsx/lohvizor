"""Проверка собранного приложения: python packaging/smoke.py путь-к-программе."""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PORT = 8799
URL = f"http://127.0.0.1:{PORT}"


def get(path):
    with urllib.request.urlopen(URL + path, timeout=30) as r:
        return r.read().decode("utf-8")


def main():
    exe = str(Path(sys.argv[1]).resolve())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        home = Path(tmp).resolve() / "папка с пробелом"  # Windows даёт короткое имя RUNNER~1
        home.mkdir()
        env = {**os.environ, "HOME": str(home), "LOCALAPPDATA": str(home), "APPDATA": str(home),
               "XDG_DATA_HOME": str(home), "XDG_CONFIG_HOME": str(home), "BROWSER": "true"}
        log = home / "log.txt"
        subprocess.Popen([exe, "start", "--no-browser", "--port", str(PORT), "--log", str(log)], env=env)
        state = None
        for _ in range(90):
            try:
                state = json.loads(get("/api/state"))
                break
            except OSError:
                time.sleep(1)
        if not state:
            print(log.read_text(encoding="utf-8") if log.exists() else "журнала нет")
            return 1
        assert "Lot(h)vizor" in get("/")
        assert "Помощь" in get("/static/en.json")
        assert str(home) in state["db"], state["db"]
        assert len(json.loads(get("/api/sources"))) > 40
        if sys.platform != "linux":  # своё окно: открывается, грузит страницу и закрывается
            shown = subprocess.run([exe, "launch", "--check-window", "--port", str(PORT)], env=env, timeout=120)
            assert shown.returncode == 0, "окно не открылось"
        assert subprocess.run([exe, "stop", "--port", str(PORT)], env=env, timeout=60).returncode == 0
        try:
            get("/api/state")
        except OSError:
            print("ok", state["version"])
            return 0
        print("не остановилась")
        return 1


if __name__ == "__main__":
    sys.exit(main())
