"""Средние доставка и пошлина, когда пользователь не вписал свои."""
import pytest

from lohvizor import auto, routes

from .test_smoke import StubFx


class Rates(StubFx):
    def to_rub(self, value, cur):
        return value * {"RUB": 1, "EUR": 100, "USD": 90}[cur] if value is not None else None


FX = Rates()


def rub(value, cur):
    return FX.to_rub(value, cur)


def test_no_customs_inside_unions():
    assert auto.duty("KZ", "RU", 90_000, FX) == 0
    assert auto.duty("DE", "PL", 90_000, FX) == 0


@pytest.mark.parametrize(("buy", "sell", "free", "rate"), [
    ("UZ", "RU", (200, "EUR"), 0.15), ("RU", "UZ", (200, "USD"), 0.30), ("US", "DE", (0, "EUR"), 0.21)])
def test_duty_over_limit(buy, sell, free, rate):
    assert auto.duty(buy, sell, 100_000, FX) == pytest.approx((100_000 - (rub(*free) or 0)) * rate)
    if free[0]:
        assert auto.duty(buy, sell, 1000, FX) == 0


def test_unknown_country_is_not_zero():
    assert auto.duty("RU", "JP", 100_000, FX) is None


def test_shipping_grows_with_distance_and_weight():
    near, far = auto.shipping("DE", "PL", FX), auto.shipping("DE", "JP", FX)
    assert 0 < near < far
    assert auto.shipping("RU", "UZ", FX, 3) > auto.shipping("RU", "UZ", FX, 1) == 2200
    assert auto.shipping("RU", "RU", FX) == 0


def test_deal_uses_average_only_when_asked():
    rules = {"shipping_rub": 5000, "fees_pct": 0.2, "reserve_pct": 0.2, "duty_pct": 0.1}
    own = routes.best(50_000, "RUB", 100_000, "RUB", "avito", "olx", FX, rules)
    assert (own.shipping_rub, own.duty_rub, own.fees_rub) == (5000, 5000, 20_000)
    mean = routes.best(50_000, "RUB", 100_000, "RUB", "avito", "olx", FX,
                       {**rules, "auto": ["shipping", "duty", "fees", "reserve"]}, weight=1)
    assert (mean.shipping_rub, mean.fees_rub, mean.reserve_rub) == (2200, 5000, 6000)
    assert mean.duty_rub == pytest.approx(auto.duty("RU", "UZ", 50_000, FX), abs=0.01)


def test_kazakhstan_to_russia_has_no_duty():
    rules = {"duty": {"rf": {"free_limit_eur": 200, "rate": 0.15}}}
    assert routes.best(90_000, "RUB", 100_000, "RUB", "olx_kz", "avito", FX, rules).duty_rub == 0
    assert routes.best(90_000, "RUB", 100_000, "RUB", "olx", "avito", FX, rules).duty_rub > 0
