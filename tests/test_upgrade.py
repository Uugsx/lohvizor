"""Обновление кнопкой, объявление о продаже и утренняя сводка."""
import hashlib
import plistlib
import re
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest
import requests

from lohvizor import advert, digest, updates, upgrade
from lohvizor.config import load
from lohvizor.i18n import english
from lohvizor.normalize import norm_text

from . import test_trust_life, test_watch_input
from .test_server import yaml_cfg

db, lot, put = test_trust_life.db, test_trust_life.lot, test_trust_life.put
web = test_watch_input.web
DAY = 86400


def serve(monkeypatch, body):
    class Reply:
        headers = {"Content-Length": str(len(body))}  # noqa: RUF012
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *a): ...

        def raise_for_status(self): ...

        def iter_content(self, n):
            return (body[i:i + 3] for i in range(0, len(body), 3))
    monkeypatch.setattr(requests, "get", lambda *a, **k: Reply())


def test_download_checks_fingerprint(tmp_path, monkeypatch):
    serve(monkeypatch, b"new version")
    said = []
    path = upgrade.download("https://x/app.bin", hashlib.sha256(b"new version").hexdigest(), tmp_path, said.append)
    assert path.read_bytes() == b"new version" and said[-1] == "Качаю: 100 %"
    with pytest.raises(upgrade.UpgradeError):
        upgrade.download("https://x/evil.bin", "0" * 64, tmp_path, said.append)
    assert [p.name for p in tmp_path.iterdir()] == ["app.bin"]


def test_download_goes_on_after_a_break(tmp_path, monkeypatch):
    body, asked = b"0123456789" * 3, []
    monkeypatch.setattr(upgrade, "PAUSE", 0)

    class Reply:
        def __init__(self, start):
            self.rest, self.status_code = body[start:], 206 if start else 200
            self.headers = {"Content-Length": str(len(self.rest))}

        def __enter__(self):
            return self

        def __exit__(self, *a): ...

        def raise_for_status(self): ...

        def iter_content(self, n):
            yield self.rest[:10]
            if len(self.rest) > 10:
                raise requests.ConnectionError

    def get(url, headers, **kw):
        asked.append(headers.get("Range"))
        return Reply(int(asked[-1][6:-1]) if asked[-1] else 0)
    monkeypatch.setattr(requests, "get", get)
    (tmp_path / "app.bin.000000000000.part").write_bytes(b"old")  # кусок прошлой версии
    path = upgrade.download("https://x/app.bin", hashlib.sha256(body).hexdigest(), tmp_path, print)
    assert path.read_bytes() == body and asked == [None, "bytes=10-", "bytes=20-"]
    assert [p.name for p in tmp_path.iterdir()] == ["app.bin"]


def test_download_keeps_its_part_without_network(tmp_path, monkeypatch):
    monkeypatch.setattr(upgrade, "PAUSE", 0)
    sha = "a" * 64
    part = tmp_path / f"app.bin.{sha[:12]}.part"
    part.write_bytes(b"12345")

    def down(*a, **k):
        raise requests.ConnectionError
    monkeypatch.setattr(requests, "get", down)
    with pytest.raises(upgrade.UpgradeError):
        upgrade.download("https://x/app.bin", sha, tmp_path, print)
    assert part.read_bytes() == b"12345"


def test_phone_only_downloads_and_keeps_running(web, monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "android")
    serve(monkeypatch, b"apk")
    new = {"version": "99.0.1", "file": updates.PAGE + "/download/v99.0.1/Lohvizor-Android.apk", "page": "https://p", "sha": hashlib.sha256(b"apk").hexdigest()}
    monkeypatch.setattr(updates, "latest", lambda: new)
    assert web.get("/api/update").json()["can"] is True
    stopped = []
    web.app.lohvizor.stop = lambda: stopped.append(1)
    monkeypatch.setattr("lohvizor.server.BYE", 0)
    job = web.post("/api/update/install", json={}).json()["job"]
    for _ in range(100):
        if web.get(f"/api/job/{job}").json()["state"] != "running":
            break
        time.sleep(0.05)
    assert web.get(f"/api/job/{job}").json()["state"] == "done"
    assert (web.app.lohvizor.db.path.parent / "update/Lohvizor-Android.apk").read_bytes() == b"apk"
    time.sleep(0.1)
    assert not stopped
    serve(monkeypatch, b"broken")  # второй раз не качаем
    upgrade.prepare(new["file"], new["sha"], "99.0.1", web.app.lohvizor.db.path.parent, print)()


def test_sources_and_unknown_fingerprint_are_not_touched(tmp_path):
    assert upgrade.target() is None  # из исходников обновлять нечего
    with pytest.raises(upgrade.UpgradeError):
        upgrade.prepare("https://x/a", "", "2.0.0", tmp_path, print)


def test_page_offers_button_only_with_fingerprint(web, monkeypatch, tmp_path):
    new = {"version": "99.0.1", "file": "https://f", "page": "https://p", "sha": "a" * 64}
    monkeypatch.setattr(updates, "latest", lambda: new)
    assert web.get("/api/update").json()["can"] is False
    assert web.post("/api/update/install", json={}).status_code == 409
    monkeypatch.setattr(upgrade, "target", lambda: tmp_path)
    assert web.get("/api/update").json()["can"] is True
    stopped, done = [], []
    web.app.lohvizor.stop = lambda: stopped.append(1)
    monkeypatch.setattr("lohvizor.server.BYE", 0)
    monkeypatch.setattr(upgrade, "prepare", lambda url, sha, version, data, step: lambda: done.append((url, sha, version)))
    job = web.post("/api/update/install", json={}).json()["job"]
    for _ in range(50):
        if stopped:
            break
        time.sleep(0.05)
    assert done == [("https://f", "a" * 64, "99.0.1")] and stopped and web.get(f"/api/job/{job}").json()["state"] == "done"


@pytest.mark.skipif(sys.platform != "darwin", reason="образы dmg есть только на Mac")
def test_mac_swap(tmp_path):
    def app(where, version):
        exe = where / "Contents/MacOS/Lohvizor"
        exe.parent.mkdir(parents=True)
        exe.write_text("#!/bin/sh\n", encoding="utf-8")
        exe.chmod(0o755)
        (where / "Contents/Info.plist").write_bytes(plistlib.dumps(
            {"CFBundleShortVersionString": version, "CFBundleExecutable": "Lohvizor", "CFBundleIdentifier": "t.t"}))
        subprocess.run(["codesign", "-s", "-", str(where)], check=True, capture_output=True)
        return where
    app(tmp_path / "box/Lot(h)vizor.app", "2.0.0")
    dmg = tmp_path / "x.dmg"
    subprocess.run(["hdiutil", "create", "-srcfolder", str(tmp_path / "box"), str(dmg)], check=True, capture_output=True)
    old = app(tmp_path / "Мои программы/Lot(h)vizor.app", "1.0.0")
    with pytest.raises(upgrade.UpgradeError):
        upgrade.unpack_mac(dmg, old, "3.0.0")
    new = upgrade.unpack_mac(dmg, old, "2.0.0")
    script = re.sub(r"\bopen \"\$app\"", "true", upgrade.MAC)
    subprocess.run(["/bin/sh", "-c", script, "x", str(old), str(new), str(tmp_path / "previous.app")], check=True, timeout=20)

    def version(p):
        return plistlib.loads((p / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"]
    assert (version(old), version(tmp_path / "previous.app"), new.exists()) == ("2.0.0", "1.0.0", False)


@pytest.mark.skipif(sys.platform == "win32", reason="сценарий для sh")
def test_linux_swap(tmp_path):
    old, new = tmp_path / "Lot(h) vizor.AppImage", tmp_path / ".new"
    old.write_text("#!/bin/sh\necho old\n", encoding="utf-8")
    new.write_text("#!/bin/sh\necho new\n", encoding="utf-8")
    for p in (old, new):
        p.chmod(0o755)
    gone = subprocess.Popen(["true"])
    gone.wait()
    r = subprocess.run(["/bin/sh", "-c", upgrade.LINUX, "x", str(old), str(new), str(tmp_path / "prev"), str(gone.pid)],
                       check=True, timeout=20, capture_output=True, text=True, encoding="utf-8")
    assert r.stdout == "new\n" and "old" in (tmp_path / "prev").read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform != "win32", reason="сценарий для PowerShell")
def test_windows_script_parses():
    check = "$e=$null; [void][ScriptBlock]::Create($env:LV_SCRIPT); 'ok'"
    import os
    r = subprocess.run(["powershell", "-NoProfile", "-Command", check], env={**os.environ, "LV_SCRIPT": upgrade.WINDOWS},
                       capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    assert "ok" in r.stdout, r.stderr


def test_advert(web):
    base = web.app.lohvizor.db
    for n in range(1, 13):
        item = lot(n, n, title="iPhone 13 128GB", price=38000 + n * 500, seller=f"П{n}", description="Полный комплект, коробка, АКБ 87%")
        base.upsert_listing(item.to_row(), norm_text(item.title), item.price)
    mine = put(base, lot(50, 1, title="СРОЧНО!!! Продам iPhone 13 128GB, торг 🔥", price=20000, seller="Я"))
    base.set_deal(mine.uid, "bought", buy_rub=20000)
    d = web.get(f"/api/stock/{mine.uid}/advert").json()
    assert d["title"] == "iPhone 13 128GB" and d["count"] == 12
    assert 38000 < d["quick_rub"] <= d["fair_rub"] < d["start_rub"]
    assert "состояние аккумулятора" in d["topics"] and "гарантия" not in d["topics"]
    own = web.post("/api/stock", json={"name": "Диван синий", "buy_rub": 100}).json()["uid"]
    d = web.get(f"/api/stock/{own}/advert").json()
    assert d["title"] == "Диван синий" and d["fair_rub"] is None
    assert web.get("/api/stock/own:нет/advert").status_code == 404


def test_long_title_is_cut_at_a_word():
    assert len(advert.title("слово " * 30)) <= advert.MAX_TITLE and advert.title("слово " * 30).endswith("слово")


def cfg_ru(tmp_path):
    cfg = load(yaml_cfg(tmp_path))
    cfg.home = "RU"
    return cfg


def test_digest(db, tmp_path):
    cfg, cash = cfg_ru(tmp_path), lambda v: f"{v:.0f} ₽"
    assert digest.build(db, cfg, cash) == ""
    for n in range(1, 15):
        put(db, lot(n, n, price=40000 + n * 100, seller=f"П{n}"))
    db.execute("UPDATE listings SET first_seen=first_seen-?", (3 * DAY,))
    put(db, lot(99, 1, price=30000, seller="Дёшево <b>", title="iPhone 13 128GB <идеал>"))
    put(db, lot(70, 200, price=50000, title="Велосипед"))
    db.set_deal("avito:70", "work")
    db.execute("UPDATE price_log SET ts=ts-? WHERE uid='avito:70'", (2 * DAY,))
    put(db, lot(70, 200, price=45000, title="Велосипед"))
    put(db, lot(71, 900, price=9000, title="Самокат"))
    db.set_deal("avito:71", "bought", buy_rub=5000)
    db.execute("UPDATE deals SET bought_at=? WHERE uid='avito:71'", (int(time.time()) - 30 * DAY,))
    text = digest.build(db, cfg, cash)
    assert "iPhone 13 128GB &lt;идеал&gt;</a> · цена 30000 ₽" in text
    assert "Велосипед</a> · было 50000 ₽ · стало 45000 ₽" in text
    assert "Самокат</a> · лежит 30 дн." in text
    left = re.sub(r"<a.*?</a>", "", english(text))
    assert not re.search("[а-яё]", left, re.I), left


def test_digest_once_a_day_in_the_morning(db):
    def at(day, hour):
        return time.mktime((2026, 12, day, hour, 0, 0, 0, 0, -1))
    assert not digest.due(db, at(24, 8)) and not digest.due(db, at(24, 23))
    assert digest.due(db, at(24, 9)) and digest.due(db, at(24, 15))
    digest.done(db, at(24, 9))
    assert not digest.due(db, at(24, 15)) and digest.due(db, at(25, 10))
    digest.turn(db, False)
    assert not digest.due(db, at(25, 10))


def test_bot_sends_digest_to_everyone_once(monkeypatch, db):
    from lohvizor.bot import Bot
    said = []
    bot = SimpleNamespace(chats={"2", "1"}, db=db, cfg=None, cash=None, say=lambda chat, text: said.append((chat, text)))
    monkeypatch.setattr(digest, "build", lambda *a: "сводка")
    noon = time.mktime((2026, 12, 24, 12, 0, 0, 0, 0, -1))
    assert Bot.digest_tick(bot, noon) and not Bot.digest_tick(bot, noon)
    assert said == [("1", "сводка"), ("2", "сводка")]


def test_digest_switch(web):
    assert web.get("/api/digest").json() == {"on": True}
    assert web.post("/api/digest", json={"on": False}).json() == {"on": False} == web.get("/api/digest").json()
