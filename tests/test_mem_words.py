"""«128gb» в запросе находит и объявления, где объём написан без «гб»."""
import pytest

from lotvizor.normalize import title_has


@pytest.mark.parametrize(("title", "query", "found"), [
    ("iPhone 13 128", "iphone 13 128gb", True),
    ("iPhone 13 128 гб", "iphone 13 128gb", True),
    ("iPhone 13 128 gigabayt", "iphone 13 128gb", True),
    ("iPhone 13 256GB", "iphone 13 128gb", False),
    ("iPhone 13 1280", "iphone 13 128gb", False),
    ("iPhone 13 1TB", "iphone 13 1tb", True),
    ("iPhone 13 1", "iphone 13 1tb", False),   # «1» без «тб» слишком неоднозначно
])
def test_memory_size(title, query, found):
    assert title_has(title, query) is found
