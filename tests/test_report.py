"""«Сообщить о проблеме»: лишнее вырезано, уходит ровно показанное, приёмник держит спам."""
import base64
import http.client
import importlib.util
import json
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
import requests
from fastapi.testclient import TestClient

from lohvizor import report, server

from .test_server import yaml_cfg

spec = importlib.util.spec_from_file_location("receiver", Path(__file__).parents[1] / "feedback_server" / "receiver.py")
assert spec and spec.loader
receiver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(receiver)

TOKEN = "123456789:" + "AbCdEfGhIjKlMnOpQrStUvWxYz123456789"
JPEG = b"\xff\xd8\xff" + b"x" * 50
SHOT = base64.b64encode(JPEG).decode()


def test_error_loses_private_parts():
    out = report.clean_error(f"не нашёл Redmi Note 12 на https://u:p@site.uz/list?q=redmi {TOKEN} /Users/vasya/x.db C:\\Users\\Петя\\y "
                             "me@mail.ru +998 90 123-45-67 «ps5 самарканд»", ["redmi note 12"])
    for bad in ("Redmi", "q=", "u:p", TOKEN, "vasya", "Петя", "me@", "998", "ps5"):
        assert bad not in out, bad
    assert "https://site.uz" in out and "[запрос]" in out


def test_own_words_stay():
    text = "Искал iPhone 13 за 5 000 000 сум, окно пустое"
    assert report.clean(text) == text
    assert TOKEN not in report.clean("ключ " + TOKEN)


def test_trace_has_no_message(tmp_path):
    log = tmp_path / "lohvizor.log"
    assert report.trace(log) == ""
    log.write_text('Traceback (most recent call last):\n  File "/Users/vasya/lohvizor/bot.py", line 5, in f\n    x(secret)\nValueError: iphone самарканд\n'
                   "дальше обычный журнал\n", encoding="utf-8")
    assert report.trace(log) == "bot.py:5\nValueError"


def test_issue_is_public_so_no_contact():
    body = report.build("Ж" * 2500, "@vasya", "упало", [], "ru", Path("нет"), True)
    link = report.issue(body)
    assert len(link) <= report.MAX_LINK and "vasya" not in link and link.startswith(report.ISSUES)


def test_sends_exactly_what_was_shown(tmp_path, monkeypatch):
    sent = []

    class Ok:
        status_code = 200

        def json(self):
            return {"ok": True, "id": "a1b2c3", "shot": True}
    monkeypatch.setattr(report, "RECEIVER", "")
    monkeypatch.setattr(report.requests, "post", lambda url, **kw: sent.append((url, kw["json"])) or Ok())
    api = server.create_app(str(yaml_cfg(tmp_path)))
    client = TestClient(api)
    ask = {"text": "Окно пустое", "contact": "@vasya", "error": "нет «iphone»", "hide": [], "lang": "ru"}
    shown = client.post("/api/report/preview", json=ask).json()
    assert not shown["ready"] and not sent
    off = client.post("/api/report/send", json={"draft": shown["draft"]}).json()
    assert not off["ok"] and off["issue"].startswith(report.ISSUES) and not sent  # приёмника нет: в сеть не идём

    monkeypatch.setattr(report, "RECEIVER", "https://receiver.example/r")
    shown = client.post("/api/report/preview", json=ask).json()
    assert client.post("/api/report/send", json={"draft": shown["draft"], "shot": "bm90"}).status_code == 400
    assert client.post("/api/report/send", json={"draft": "чужой"}).status_code == 409
    assert client.post("/api/report/send", json={"draft": shown["draft"], "shot": SHOT}).json()["ok"]
    assert sent == [("https://receiver.example/r", {**shown["body"], "shot": SHOT})]
    assert client.post("/api/report/send", json={"draft": shown["draft"]}).status_code == 409  # дважды не уйдёт
    bare = client.post("/api/report/preview", json={**ask, "details": False}).json()["body"]
    assert bare["error"] == bare["trace"] == ""
    api.lohvizor.db.close()


def test_no_network_offers_github(monkeypatch):
    def down(*a, **k):
        raise requests.ConnectionError
    monkeypatch.setattr(report, "RECEIVER", "https://receiver.example/r")
    monkeypatch.setattr(report.requests, "post", down)
    got = report.send(report.build("Не открывается", "", "", [], "ru", Path("нет"), True), "")
    assert got["why"] == "net" and got["issue"]


class Chat:
    def __init__(self):
        self.texts, self.shots, self.broken = [], [], False

    def text(self, text):
        if self.broken:
            raise OSError
        self.texts.append(text)

    def shot(self, number, data):
        self.shots.append(data)


@pytest.fixture
def relay():
    chat, clock = Chat(), [0.0]
    srv = ThreadingHTTPServer(("127.0.0.1", 0), receiver.make_handler(chat, receiver.Guard(lambda: clock[0])))
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def post(body, ip="1.1.1.1", path=receiver.PATH, **headers):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=5)
        c.request("POST", path, body if isinstance(body, str) else json.dumps(body), {"Content-Type": "application/json", "X-Forwarded-For": "9.9.9.9, " + ip, **headers})
        r = c.getresponse()
        got = r.status, json.loads(r.read())
        c.close()
        return got
    yield post, chat, clock
    srv.shutdown()
    srv.server_close()


def test_receiver_takes_what_program_builds(relay):
    post, chat, _ = relay
    body = report.build("Окно пустое\nпосле поиска", "@vasya", "упало", [], "ru", Path("нет"), True)
    status, got = post({**body, "shot": SHOT})
    assert status == 200 and got["ok"] and got["shot"] and chat.shots == [JPEG]
    assert "Окно пустое\nпосле поиска" in chat.texts[0] and "@vasya" in chat.texts[0]


def test_receiver_refuses_junk(relay):
    post, chat, _ = relay
    good = report.build("Окно пустое", "", "", [], "ru", Path("нет"), False)
    assert post("[" * 5000)[0] == 400
    assert post({**good, "admin": "1"})[0] == 400
    assert post({**good, "text": "я" * 2501})[0] == 400
    assert post({**good, "version": "1.0\nx"})[0] == 400
    assert post({**good, "shot": base64.b64encode(b"<svg>").decode()})[0] == 400
    assert post(good, path="/")[0] == 404
    assert post(good, **{"Content-Type": "text/plain"})[0] == 415
    assert post(good, **{"Content-Length": "99999999"})[0] == 413
    assert post({**good, "website": "spam"})[0] == 200
    assert not chat.texts


def test_receiver_limits(relay, monkeypatch):
    post, chat, clock = relay
    make = lambda n: report.build(f"Проблема {n}", "", "", [], "ru", Path("нет"), False)  # noqa: E731
    assert [post(make(n))[0] for n in range(4)] == [200, 200, 200, 429]
    assert post(make(9), ip="2.2.2.2")[0] == 200
    assert post(make(9), ip="2.2.2.2")[0] == 200 and len(chat.texts) == 4  # повтор отброшен
    assert post(make(9), ip="3.3.3.3")[0] == 200 and len(chat.texts) == 5  # то же от другого человека доходит
    clock[0] += receiver.WINDOW
    assert post(make(5))[0] == 200
    chat.broken = True
    assert post(make(6), ip="4.4.4.4")[0] == 502
    chat.broken = False
    assert post(make(6), ip="4.4.4.4")[0] == 200 and len(chat.texts) == 7  # после сбоя повтор проходит
    monkeypatch.setattr(receiver, "ALL_DAY", 0)
    assert post(make(7), ip="5.5.5.5")[0] == 429
