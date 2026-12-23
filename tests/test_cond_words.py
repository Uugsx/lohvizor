"""Состояние из названия: бренды и слова вроде «New Balance» или «for any occasion» не состояние."""
import pytest

from lohvizor.normalize import condition_kind


@pytest.mark.parametrize(("title", "kind"), [
    ("New Balance 574 размер 42", ""),
    ("New York Yankees cap", ""),
    ("New Era кепка", ""),
    ("Neutrogena крем", ""),
    ("Newton книга", ""),
    ("iPhone news", ""),
    ("Robe parfaite pour toute occasion", ""),
    ("Second edition book", ""),
    ("Кроссовки New Balance б/у", "used"),
    ("New Balance новые", "new"),
    ("Samsung S23 new", "new"),
    ("Brand new sealed", "new"),
    ("brand-new", "new"),
    ("Nintendo Switch neu OVP", "new"),
    ("Neue Jacke", "new"),
    ("nuevo sin abrir", "new"),
    ("nowy telefon", "new"),
    ("neuf jamais servi", "new"),
    ("Vélo d'occasion", "used"),
    ("iPhone second hand", "used"),
    ("secondhand jacket", "used"),
])
def test_condition_from_title(title, kind):
    assert condition_kind("", title) == kind
