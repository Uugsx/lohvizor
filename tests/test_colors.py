"""Цвет в запросе не прячет объявления, где он не указан; имя с цветом внутри остаётся именем."""
import pytest

from lohvizor import colors, compare


@pytest.mark.parametrize(("query", "plain", "asked"), [
    ("iphone 17 black", "iphone 17", {"black"}),
    ("iPhone 17 black 256", "iPhone 17 256", {"black"}),
    ("чёрный iphone 17", "iphone 17", {"black"}),
    ("iphone 17 pro black titanium 256gb", "iphone 17 pro 256gb", {"black"}),
    ("ps5 white", "ps5", {"white"}),
    ("джинсы levis 501 синие", "джинсы levis 501", {"blue"}),
    ("call of duty black ops 6", "call of duty black ops 6", set()),
    ("black shark 5", "black shark 5", set()),
    ("red dead redemption 2", "red dead redemption 2", set()),
    ("tefal black", "tefal black", set()),
])
def test_split(query, plain, asked):
    assert colors.split(query) == (plain, asked)


def test_silent_title_fits_other_color_does_not():
    ok = lambda t: compare.relevant(t, "iphone 17 black", [])  # noqa: E731
    assert ok("iPhone 17, 256 ГБ, eSIM") and ok("Айфон 17 256 чёрный") and ok("iPhone 17 Black/White")
    assert not ok("iPhone 17 256 White") and not ok("iPhone 17 голубой")
    assert not ok("iPhone 17 Pro, 256 ГБ") and not ok("iPhone 16 black") and not ok("Чехол iPhone 17 чёрный")
