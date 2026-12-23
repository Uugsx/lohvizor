"""Квартиры: «2 xonali kvartira» и «2-комн. квартира» находятся по «2 комнатная квартира»."""
import pytest

from lohvizor.compare import relevant


@pytest.mark.parametrize(("title", "query"), [
    ("2 xonali kvartira Chilonzor", "квартира 2 комнатная"),
    ("Продаю 2-комн. квартиру", "2 комнатная"),
    ("Kvartira 3 xonali", "квартира 3"),
    ("2-комнатная квартира", "2 xonali kvartira"),
])
def test_flat_words(title, query):
    assert relevant(title, query, [])


def test_rooms_differ():
    assert not relevant("3 xonali kvartira", "2 xonali kvartira", [])
