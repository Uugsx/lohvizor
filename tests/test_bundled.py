"""Телефон с чехлом в придачу или «без ремонта» остаётся в сравнении, сам чехол нет."""
import pytest

from lotvizor.compare import relevant


@pytest.mark.parametrize(("title", "keep"), [
    ("iPhone 13 mit Hülle und Panzerglas", True),
    ("iPhone 13 inkl. OVP + Schutzhülle", True),
    ("iPhone 13 incl. case and charger", True),
    ("iPhone 13 + чехол в подарок", True),
    ("iPhone 13 чехол в подарок", True),
    ("iPhone 13 со стеклом и чехлом", True),
    ("Айфон 13 стекло целое", True),
    ("iPhone 13 без ремонта", True),
    ("iPhone 13 не ремонтировался", True),
    ("Чехол для iPhone 13", False),
    ("Чехол iPhone 13 силикон", False),
    ("iPhone 13 Hülle Silikon schwarz", False),
    ("Защитное стекло iPhone 13", False),
    ("Чехол и стекло для iPhone 13", False),
    ("iPhone 13 на запчасти", False),
    ("Silicone case iPhone 13", False),
])
def test_bundled_accessories(title, keep):
    assert relevant(title, "iphone 13", []) is keep
