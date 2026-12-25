"""Обновление по кнопке: скачать выпуск, сверить отпечаток с GitHub, подменить программу и открыть её снова.

Работает только в готовой программе. Прежняя копия остаётся в data/update: не открылась новая, вернёшь руками.
"""
from __future__ import annotations

import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import requests

MAX_BYTES = 600_000_000
CHUNK = 1 << 18
TRIES, PAUSE = 6, 3.0  # обрывов подряд и сколько секунд ждать, с каждым разом дольше
ATTACH_TRIES, ATTACH_PAUSE = 3, 1.5

# Программа держит свои файлы, поэтому подменяет её отдельный процесс, когда она закроется.
# Не закрылась за две минуты: ничего не трогаем, остаётся прежняя.
MAC = """
app=$1; new=$2; old=$3; note=$4; n=0
while ps -axwwo command= | grep -F "$app/Contents/MacOS/" | grep -v grep >/dev/null; do
  n=$((n+1)); [ $n -gt 120 ] && { rm -rf "$new"; touch "$note" 2>/dev/null; open "$app"; exit 1; }
  sleep 1
done
rm -rf "$old"
mv "$app" "$old" && { mv "$new" "$app" || mv "$old" "$app"; }
open "$app"
"""
LINUX = """
app=$1; new=$2; old=$3; pid=$4; note=$5; n=0
while kill -0 "$pid" 2>/dev/null && [ $n -lt 120 ]; do n=$((n+1)); sleep 1; done
if kill -0 "$pid" 2>/dev/null; then rm -f "$new"; touch "$note" 2>/dev/null; exit 1; fi
cp -p "$app" "$old"; mv -f "$new" "$app"
exec "$app"
"""
WINDOWS = """
$exe = $env:LV_EXE
for ($n = 0; $n -lt 120; $n++) {
  if (-not (Get-Process | Where-Object { $_.Path -eq $exe })) { break }
  Start-Sleep -Seconds 1
}
if (Get-Process | Where-Object { $_.Path -eq $exe }) { New-Item -ItemType File -Force -Path $env:LV_NOTE | Out-Null; exit 1 }
Start-Process -Wait -FilePath $env:LV_SETUP -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'
Start-Process -FilePath $exe
"""


STUCK = "not-closed"  # отметка от последнего шага: старая программа так и не закрылась


def stuck(data: Path) -> bool:
    return (data / "update" / STUCK).exists()


class UpgradeError(RuntimeError):
    """Обновить не вышло: программа осталась прежней, текст показываем человеку."""


def target() -> Path | None:
    """Что подменять. None: программу запустили из исходников, с образа диска или нет прав на папку."""
    if sys.platform == "android":
        return Path("Lohvizor")  # подменяет сама система, папка не нужна
    if not getattr(sys, "frozen", False):
        return None
    if sys.platform == "darwin":
        app = Path(sys.executable).parents[2]
        ok = app.suffix == ".app" and not str(app).startswith(("/Volumes/", "/private/var/folders/"))
    elif sys.platform == "win32":
        app = Path(sys.executable)
        ok = (app.parent / "unins000.exe").is_file()
    else:
        app = Path(os.environ.get("APPIMAGE") or "")
        ok = app.is_file()
    return app if ok and os.access(app.parent, os.W_OK) else None


def download(url: str, sha: str, folder: Path, step: Callable[[str], None]) -> Path:
    """Файл выпуска. Отпечаток обязан совпасть с тем, что назвал GitHub."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / url.rsplit("/", 1)[-1]
    if path.is_file():  # уже скачан, но в прошлый раз человек передумал ставить
        with path.open("rb") as ready:
            if hashlib.file_digest(ready, "sha256").hexdigest() == sha.lower():
                return path
    part, told = path.with_name(f"{path.name}.{sha[:12].lower()}.part"), -1  # отпечаток в имени: кусок прошлой версии к новой не приклеится
    for old in folder.glob(path.name + "*.part"):
        if old != part:
            old.unlink(missing_ok=True)
    for turn in range(TRIES):
        try:
            told = _pull(url, part, step, told)
            break
        except requests.HTTPError:  # файла нет или не дают: повтор не поможет
            raise UpgradeError("Файл обновления не скачался, попробуй позже") from None
        except requests.RequestException:  # связь оборвалась: скачанное остаётся, продолжаем с того же места
            if turn == TRIES - 1:
                raise UpgradeError("Файл обновления не скачался, попробуй позже. Скачанное сохранится") from None
            time.sleep(PAUSE * turn)
    with part.open("rb") as ready:
        same = hashlib.file_digest(ready, "sha256").hexdigest() == sha.lower()
    if not same:
        part.unlink(missing_ok=True)
        raise UpgradeError("Файл обновления повреждён или подменён, ставить не буду")
    part.replace(path)
    return path


def _pull(url: str, part: Path, step: Callable[[str], None], told: int) -> int:
    """Докачать файл с того места, где остановились. Сервер так не умеет: качаем сначала."""
    got = part.stat().st_size if part.exists() else 0
    head = {"User-Agent": "Lohvizor", **({"Range": f"bytes={got}-"} if got else {})}
    try:
        with requests.get(url, stream=True, timeout=30, headers=head) as r:
            if got and r.status_code == 416:  # уже всё, осталось сверить отпечаток
                return told
            r.raise_for_status()
            if r.status_code != 206:
                got = 0
            size = int(r.headers.get("Content-Length") or 0)
            total = got + size if size else 0
            with part.open("ab" if got else "wb") as f:
                for piece in r.iter_content(CHUNK):
                    got += len(piece)
                    if got > MAX_BYTES:
                        raise UpgradeError("Файл обновления слишком большой")
                    f.write(piece)
                    share = got * 100 // total if total else got // 1_000_000  # размер не прислали: считаем мегабайты
                    if share > told:  # на медленной сети пять процентов идут полминуты, и кажется, что всё встало
                        told = share
                        step(f"Качаю: {share} %" if total else f"Качаю: {share} МБ")
    except UpgradeError:
        part.unlink(missing_ok=True)
        raise
    if total and got < total:
        raise requests.ConnectionError("файл пришёл не целиком")
    return told


def spawn(command: list[str]) -> None:
    from .setup import (
        spawn as run,  # setup сам зовёт бота, а бот нас: сверху файла получился бы круг
    )

    run(command)


def _ok(*command: str) -> bool:
    return subprocess.run(command, capture_output=True, check=False).returncode == 0


def _attach(dmg: Path, folder: str) -> bool:
    """Система иногда отвечает «ресурс занят» на исправный образ: пробуем ещё."""
    for turn in range(ATTACH_TRIES):
        if turn:
            time.sleep(ATTACH_PAUSE)
        if _ok("hdiutil", "attach", str(dmg), "-nobrowse", "-readonly", "-mountpoint", folder):
            return True
    return False


def unpack_mac(dmg: Path, app: Path, version: str) -> Path:
    """Достать программу из образа и проверить подпись и номер версии."""
    new = app.with_name(".Lohvizor-new.app")
    shutil.rmtree(new, ignore_errors=True)
    with tempfile.TemporaryDirectory() as tmp:
        if not _attach(dmg, tmp):
            raise UpgradeError("Образ с обновлением не открылся")
        try:
            inside = next((p for p in Path(tmp).glob("*.app") if not p.is_symlink()), None)
            if not inside or not _ok("ditto", str(inside), str(new)):
                raise UpgradeError("Образ с обновлением не открылся")
        finally:
            if not _ok("hdiutil", "detach", tmp):
                _ok("hdiutil", "detach", "-force", tmp)
    try:
        info = plistlib.loads((new / "Contents/Info.plist").read_bytes())
    except (OSError, plistlib.InvalidFileException):
        info = {}
    if info.get("CFBundleShortVersionString") != version or not _ok("codesign", "--verify", "--deep", "--strict", str(new)):
        shutil.rmtree(new, ignore_errors=True)
        raise UpgradeError("Файл обновления повреждён или подменён, ставить не буду")
    return new


def prepare(url: str, sha: str, version: str, data: Path, step: Callable[[str], None]) -> Callable[[], None]:
    """Всё, что можно сделать, пока программа работает. Возвращает последний шаг: он ждёт её закрытия."""
    app = target()
    if not app or not sha:
        raise UpgradeError("Эту копию обнови вручную: скачай файл и поставь поверх")
    folder, note = data / "update", data / "update" / STUCK
    note.unlink(missing_ok=True)
    file = download(url, sha, folder, step)
    if sys.platform == "android":
        return lambda: None  # дальше страница зовёт системную установку: Phone.install в MainActivity
    step("Проверяю и ставлю")
    if sys.platform == "darwin":
        new = unpack_mac(file, app, version)
        file.unlink(missing_ok=True)
        return lambda: spawn(["/bin/sh", "-c", MAC, "lohvizor-update", str(app), str(new), str(folder / "previous.app"), str(note)])
    if sys.platform == "win32":
        def install() -> None:
            os.environ.update(LV_EXE=str(app), LV_SETUP=str(file), LV_NOTE=str(note))
            spawn(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", WINDOWS])
        return install
    new = app.with_name(f".{app.name}.new")
    shutil.copyfile(file, new)
    new.chmod(0o755)
    file.unlink(missing_ok=True)
    return lambda: spawn(["/bin/sh", "-c", LINUX, "lohvizor-update", str(app), str(new), str(folder / "previous.AppImage"), str(os.getpid()), str(note)])
