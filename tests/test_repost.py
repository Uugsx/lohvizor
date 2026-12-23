"""Продавец снял объявление и выложил заново по той же цене: бот не шлёт его второй раз."""
from .test_bot import lot, running


def test_repost_not_sent_again(bot):
    running(bot)
    bot.feed = []
    bot.tick("olx")                      # первый обход молча запоминает выдачу
    bot.tg.calls.clear()
    bot.feed = [lot(1)]
    bot.tick("olx")
    assert len(bot.tg.cards()) == 1
    bot.feed = [lot(2)]                  # первое пропало, тот же продавец выложил заново
    bot.tick("olx")
    assert bot.tg.cards() == []
    bot.feed = [lot(3, price=2_500_000)]  # дешевле: это уже новость
    bot.tick("olx")
    assert len(bot.tg.cards()) == 1
    bot.feed = [lot(3, price=2_500_000), lot(4, raw={"user_id": 8})]  # другой продавец
    bot.tick("olx")
    assert len(bot.tg.cards()) == 1


def test_shop_with_many_same_items_is_not_repost(bot):
    running(bot)
    bot.feed = []
    bot.tick("olx")
    bot.tg.calls.clear()
    bot.feed = [lot(i) for i in range(1, 4)]  # магазин выложил три одинаковых сразу
    bot.tick("olx")
    assert len(bot.tg.cards()) == 3
