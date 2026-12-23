"""Длинный ответ бота режется на части: Telegram не берёт сообщение длиннее 4096 знаков."""
from lotvizor.bot import MAX_TEXT, split_text

from .test_bot import CHAT


def test_short_text_is_one_part():
    assert split_text("привет\nмир") == ["привет\nмир"]


def test_long_text_splits_by_lines():
    lines = [f"<b>Площадка {i}</b>: ошибка " + "x" * 150 for i in range(60)]
    parts = split_text("\n".join(lines))
    assert len(parts) > 1
    assert all(len(p) <= MAX_TEXT for p in parts)
    assert "\n".join(parts) == "\n".join(lines)  # ничего не потеряно, строки целые
    assert all(p.count("<b>") == p.count("</b>") for p in parts)


def test_huge_line_splits_by_words():
    line = "слово " * 2000
    parts = split_text(line)
    assert all(len(p) <= MAX_TEXT for p in parts)
    assert " ".join(parts).split() == line.split()


def test_bot_sends_long_status_in_parts(bot):
    keyboard = {"inline_keyboard": [[{"text": "ok", "callback_data": "x"}]]}
    bot.say(CHAT, "\n".join("строка " + "y" * 200 for _ in range(50)), keyboard)
    sent = [p for m, p in bot.tg.calls if m == "sendMessage"]
    assert len(sent) > 1
    assert all(len(p["text"]) <= MAX_TEXT for p in sent)
    assert "reply_markup" in sent[-1]
    assert all("reply_markup" not in p for p in sent[:-1])
