"""Telegram продавца из описания («tg: @seller») показывается в карточке рядом с телефоном."""
import pytest

from lohvizor.bot import handles

from .test_bot import lot, running


@pytest.mark.parametrize(("text", "found"), [
    ("tg: @seller_uz пишите", ["seller_uz"]),
    ("Telegram @Seller_UZ, @seller_uz", ["Seller_UZ"]),
    ("почта ivan@mail.ru", []),
    ("@ab", []),
    ("@user.name", []),
])
def test_handles(text, found):
    assert handles(text) == found


def test_card_shows_handle(bot):
    running(bot)
    bot.feed = []
    bot.tick("olx")
    bot.tg.calls.clear()
    bot.feed = [lot(1, description="Срочно, пишите в tg: @seller_uz")]
    bot.tick("olx")
    card = bot.tg.cards()[0]
    assert "@seller_uz" in (card.get("caption") or card.get("text"))
