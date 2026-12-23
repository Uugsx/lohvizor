from __future__ import annotations

import time

import pytest

from lohvizor.bot import ago
from lohvizor.i18n import english

from .test_bot import running


@pytest.mark.parametrize(("sec", "text"), [(0, "0 с"), (59, "59 с"), (60, "1 мин"), (7380, "2 ч"), (200000, "2 дн")])
def test_ago(sec, text):
    assert ago(sec) == text


def test_status_is_readable_in_both_languages(bot):
    running(bot)
    bot.last_ok["olx"] = time.time() - 7380
    text = bot.status_text()
    assert "ответила 2 ч назад" in text
    assert "answered 2 h ago" in english(text)
