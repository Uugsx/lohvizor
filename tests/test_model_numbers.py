"""Модель с цифрой в конце не находится внутри более длинной: «a5» это не «a54»."""
import pytest

from lohvizor.normalize import title_has


@pytest.mark.parametrize(("title", "query", "found"), [
    ("Samsung Galaxy A54", "samsung a5", False),
    ("Galaxy A13", "galaxy a1", False),
    ("MacBook M10", "macbook m1", False),
    ("Samsung S230", "samsung s23", False),
    ("Samsung Galaxy A5 2017", "samsung a5", True),
    ("Samsung S23 Ultra", "samsung s23", True),
    ("Intel i5-12400", "i5", True),
    ("MacBook M1 Pro", "macbook m1", True),
    ("RTX 3060 Ti", "rtx 3060", True),
    ("Samsung S23FE", "samsung s23", True),
    ("iPhone13", "iphone 13", True),
])
def test_model_numbers(title, query, found):
    assert title_has(title, query) is found
