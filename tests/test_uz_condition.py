"""Состояние по-узбекски: «yangidek» и «ideal holatda» это б/у, «Yangiyo'l» и «Yangihayot» это места."""
import pytest

from lotvizor.normalize import condition_kind


@pytest.mark.parametrize(("title", "kind"), [
    ("iPhone 13 yangi", "new"),
    ("iPhone 13 янги", "new"),
    ("iPhone 13 yangidek", "used"),
    ("iPhone 13 ideal holatda", "used"),
    ("iPhone 13 идеальное состояние", "used"),
    ("iPhone 13 b/u", "used"),
    ("iPhone 13 ишлатилган", "used"),
    ("iPhone 13, Yangiyo'l", ""),
    ("iPhone 13, Toshkent, Yangihayot tumani", ""),
    ("iPhone 13 новый, идеальный подарок", "new"),
])
def test_uzbek_condition(title, kind):
    assert condition_kind("", title) == kind
