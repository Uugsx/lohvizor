"""«ps5» находит PlayStation 5, но не PlayStation 4."""
import pytest

from lotvizor.normalize import title_has


@pytest.mark.parametrize(("title", "ps5", "ps4"), [
    ("Sony PlayStation 4 Pro", False, True),
    ("PS4 slim", False, True),
    ("PlayStation 5 Slim", True, False),
    ("PS5 digital", True, False),
    ("Плейстейшн 5", True, False),
    ("PS 5", True, False),
    ("Sony PS-5", True, False),
    ("пс5 диск", True, False),
])
def test_playstation_number(title, ps5, ps4):
    assert title_has(title, "ps5") is ps5
    assert title_has(title, "ps4") is ps4
    assert title_has(title, "playstation 5") is ps5


def test_ps4_and_ps5_are_different_generations():
    from lotvizor.match import generation, score

    assert generation("Sony PS5 Digital") == "playstation:5"
    assert generation("PlayStation 4 Pro") == "playstation:4"
    assert score("Sony PlayStation 5 Slim 1TB", "Sony PlayStation 4 Slim 1TB") < 0.6


def test_ps_plus_is_a_subscription_not_a_model():
    from lotvizor.match import variant

    assert variant("PS5 + PS Plus Extra") == frozenset()
    assert variant("iPhone 14 Plus") == {"plus"}
