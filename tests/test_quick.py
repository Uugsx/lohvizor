"""Быстрый запуск на телефоне: шаблоны из запаса должны вести себя как обычные."""
import gc
import importlib.util
import marshal
import re
import sys
from pathlib import Path

import pytest

FILE = Path(__file__).parents[1] / "android/app/src/main/python/quick.py"
pytestmark = pytest.mark.skipif(sys.version_info < (3, 11), reason="устройство re другое")
CASES = [(r"(?P<год>\d{4})-(\w+)?", re.I), (r"(?i)айфон[а-яё]*\s", 0), (rb"\x00+(a|b)", 0), (r"[^\W\d_]+(?=!)", re.M | re.S), (r"(?x) a  b # c", 0)]


@pytest.fixture
def load():
    plain = re._compiler.compile

    def fresh():
        spec = importlib.util.spec_from_file_location("quick", FILE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        re.purge()
        return module
    yield fresh
    re._compiler.compile = plain
    gc.enable()
    re.purge()


def same(a, b):
    return (a.pattern, a.flags, a.groups, dict(a.groupindex)) == (b.pattern, b.flags, b.groups, dict(b.groupindex))


def test_saved_patterns_work_like_plain_ones(load, tmp_path):
    plain = [re.compile(p, f) for p, f in CASES]
    first = load()
    first.begin(tmp_path, "1")
    assert not gc.isenabled()
    assert all(same(re.compile(p, f), x) for (p, f), x in zip(CASES, plain, strict=True))
    first.end()
    assert gc.isenabled() and re._compiler.compile is first._plain

    second = load()
    second.begin(tmp_path, "1")
    second._compiler._parser.parse, parse = None, second._compiler._parser.parse  # разбирать заново не должен
    try:
        made = [re.compile(p, f) for p, f in CASES]
    finally:
        second._compiler._parser.parse = parse
    second.end()
    assert all(same(a, b) for a, b in zip(made, plain, strict=True))
    assert made[0].search("в 2024-МАЙ").groupdict() == {"год": "2024"} and made[1].search("АЙФОНЫ ")


@pytest.mark.parametrize("spoil", [b"", b"junk", None])
def test_spoiled_or_foreign_store_is_ignored(load, tmp_path, spoil):
    first = load()
    first.begin(tmp_path, "1")
    re.compile(*CASES[0])
    first.end()
    store = tmp_path / "patterns.bin"
    if spoil is None:  # на вид целый, а внутри чепуха
        mark, saved = marshal.loads(store.read_bytes())
        store.write_bytes(marshal.dumps((mark, {k: (0, [1, 2, 3], 0, {}, (None,)) for k in saved})))
    else:
        store.write_bytes(spoil)
    second = load()
    second.begin(tmp_path, "1")
    assert re.compile(*CASES[0]).search("2024-май")
    second.end()

    other = load()
    other.begin(tmp_path, "2")
    assert not other._ready  # новая версия программы: старое не берём
    other.end()
