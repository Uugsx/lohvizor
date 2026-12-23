"""Цикл приёма команд: раньше падал на первом же запросе к Telegram, и бот не отвечал ни на что."""
from __future__ import annotations

import pytest

from lotvizor.bot import Bot
from lotvizor.db import Db

from .test_bot import CHAT
from .test_smoke import StubFx, make_cfg


class ScriptedTg:
    """Отдаёт заранее заданные ответы getUpdates и записывает всё, что бот отправил."""

    def __init__(self, updates):
        self.updates = list(updates)
        self.calls = []

    def call(self, method, payload=None, timeout=20):
        self.calls.append((method, payload or {}, timeout))
        if method == "getUpdates":
            if not self.updates:
                raise KeyboardInterrupt  # конец сценария
            return self.updates.pop(0)
        return {"ok": True, "result": {}}


def test_poll_loop_answers_commands(tmp_path):
    cfg = make_cfg(tmp_path)
    tg = ScriptedTg([{"ok": True, "result": [{"update_id": 7, "message": {"text": "/help", "chat": {"id": int(CHAT)}}}]},
                     {"ok": True, "result": []}])
    bot = Bot(cfg, Db(cfg.db), None, StubFx(), tg, {CHAT})
    with pytest.raises(KeyboardInterrupt):
        bot.poll_loop()
    polls = [c for c in tg.calls if c[0] == "getUpdates"]
    assert polls[0][2] == 35  # долгий опрос: ждём дольше, чем Telegram держит соединение
    assert polls[1][1]["offset"] == 8  # обработанное обновление не приходит снова
    assert any(m == "sendMessage" and p["chat_id"] == CHAT for m, p, _ in tg.calls)  # ответ на /help ушёл


def test_poll_loop_stops_on_bad_token(tmp_path):
    cfg = make_cfg(tmp_path)
    tg = ScriptedTg([{"ok": False, "error_code": 401, "description": "Unauthorized"}])
    bot = Bot(cfg, Db(cfg.db), None, StubFx(), tg, {CHAT})
    assert bot.poll_loop() == 1
