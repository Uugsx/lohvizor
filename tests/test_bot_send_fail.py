"""Telegram не принял карточку: остальные в этот обход не шлём, но и не теряем."""
from .test_bot import lot, running


def sends(bot):
    return [m for m, _ in bot.tg.calls if m.startswith("send")]


def test_no_network_stops_the_pass_and_keeps_cards(bot):
    running(bot)
    bot.feed = [lot(i) for i in range(1, 6)]
    bot.tg.fail = {"ok": False, "error_code": 0}
    assert bot.tick("olx") == 0
    assert len(sends(bot)) == 1  # одна попытка, а не пять таймаутов подряд
    bot.tg.fail = None
    bot.tg.calls.clear()
    assert bot.tick("olx") == 5  # связь вернулась: пришли все


def test_blocked_chat_does_not_retry_photo_as_text(bot):
    running(bot)
    bot.feed = [lot(1, images=["https://img/1"])]
    bot.tg.fail = {"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}
    assert bot.tick("olx") == 0
    assert sends(bot) == ["sendPhoto"]
    assert "blocked" in bot.last_error["telegram"]


def test_bad_photo_still_goes_as_text(bot):
    running(bot)
    bot.feed = [lot(1, images=["https://img/1"])]
    call = bot.tg.call
    bot.tg.call = lambda m, p=None, timeout=20: (call(m, p), {"ok": m != "sendPhoto", "error_code": 400})[1]
    assert bot.tick("olx") == 1
    assert sends(bot) == ["sendPhoto", "sendMessage"]
