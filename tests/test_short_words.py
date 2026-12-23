"""Короткие слова запроса ищутся целиком: «s» в «xbox series s» не находится внутри «series»."""
import pytest

from lohvizor.normalize import title_has


@pytest.mark.parametrize(("title", "query", "found"), [
    ("Xbox Series X 1TB", "xbox series s", False),
    ("Xbox Series S 512", "xbox series x", False),
    ("Xbox Series S 512", "xbox series s", True),
    ("Xbox Series X", "xbox series x", True),
    ("Canon EOS RP", "canon eos r", False),
    ("Canon EOS R", "canon eos r", True),
    ("iPhone SE 2020", "iphone se", True),
    ("Galaxy Z Fold 5", "galaxy z fold", True),
])
def test_short_words(title, query, found):
    assert title_has(title, query) is found
