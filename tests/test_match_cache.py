from __future__ import annotations

import pytest

from lotvizor import match, normalize


def test_cached_parts_are_immutable_and_stable():
    a = normalize.specs("iPhone 13 128 ГБ 6.1 дюйма")
    assert a == normalize.specs("iPhone 13 128 ГБ 6.1 дюйма")
    with pytest.raises(AttributeError):
        a.add("mem:1t")  # из кэша отдаём неизменяемое: чужая правка не испортит следующий подбор
    assert normalize.tokens("iPhone 13 128GB") == normalize.tokens("iphone 13 128 гб")


def test_pick_same_with_warm_cache():
    cands = [{"title": t} for t in ("iPhone 13 128GB идеал", "iPhone 13 Pro 128GB", "iPhone 14 128GB", "Чехол iPhone 13")]
    first = match.pick("Apple iPhone 13 128 ГБ", cands, 0.55, 3)
    assert first == match.pick("Apple iPhone 13 128 ГБ", cands, 0.55, 3)
    assert first[0][0]["title"] == "iPhone 13 128GB идеал"
