"""«iPhone13ProMax» слитно и «S24+» с плюсом понимаются как модель и версия."""
import pytest

from lotvizor.compare import relevant
from lotvizor.normalize import norm_text


@pytest.mark.parametrize(("title", "query", "ok"), [
    ("iPhone13ProMax 256GB", "iphone 13 promax", True),
    ("Galaxy S24+", "galaxy s24 plus", True),
    ("Galaxy S24 Plus 256GB", "galaxy s24+", True),
    ("Galaxy S24+", "galaxy s24", False),   # обычная S24 и S24+ разные модели
    ("Galaxy S24", "galaxy s24+", False),
])
def test_glued_and_plus(title, query, ok):
    assert relevant(title, query, []) is ok


def test_plus_with_space_is_not_version():
    assert "plus" not in norm_text("iPhone 13 + чехол в подарок")
