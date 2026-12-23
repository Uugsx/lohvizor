"""«apple iphone 13» находит и «iPhone 13» без «Apple»: производителя продавцы часто не пишут."""
import pytest

from lohvizor.normalize import title_has


@pytest.mark.parametrize(("title", "query"), [
    ("iPhone 13 128", "apple iphone 13"),
    ("Pixel 7", "google pixel 7"),
    ("PlayStation 5", "sony playstation 5"),
    ("POCO X5 Pro", "xiaomi poco x5"),
])
def test_maker_implied(title, query):
    assert title_has(title, query)


@pytest.mark.parametrize(("title", "query"), [
    ("Watch 8", "apple watch 8"),   # «watch» бывает и у Samsung
    ("Samsung TV", "sony tv"),
    ("iPhone 13", "apple"),          # одно название производителя без товара остаётся обязательным
])
def test_maker_required(title, query):
    assert not title_has(title, query)
