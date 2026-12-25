"""Быстрый запуск. Треть времени телефон заново собирал одни и те же регулярные выражения: храним их готовыми."""
from __future__ import annotations

import _sre
import gc
import marshal
import os
import re
import sys
import threading
from pathlib import Path
from typing import Any

_compiler: Any = re._compiler  # type: ignore[attr-defined]
_plain = _compiler.compile
_ready: dict[Any, Any] = {}
_file: Path | None = None
_fresh = False
_program = ""
_lock = threading.Lock()


def _mark() -> tuple[Any, ...]:
    return sys.version, _sre.MAGIC, _program  # другой Python или другая программа: собираем заново


def _compile(pattern: Any, flags: int = 0) -> Any:
    """То же, что в re._compiler.compile, только собранное берётся из запаса. Шаблон получается настоящий."""
    global _fresh
    if not isinstance(pattern, (str, bytes)):
        return _plain(pattern, flags)
    key = (pattern, int(flags))
    if key in _ready:
        try:
            return _sre.compile(pattern, *_ready[key])
        except (TypeError, ValueError, RuntimeError, OverflowError):
            pass  # запас испорчен: собираем заново
    tree = _compiler._parser.parse(pattern, flags)
    code = [int(x) for x in _compiler._code(tree, flags)]
    names = tree.state.groupdict
    order: list[str | None] = [None] * tree.state.groups
    for name, number in names.items():
        order[number] = name
    made = (int(flags | tree.state.flags), code, tree.state.groups - 1, dict(names), tuple(order))
    _ready[key] = made
    _fresh = True
    return _sre.compile(pattern, *made)


def begin(folder: Path, version: str) -> None:
    """Перед загрузкой программы. Уборку мусора на это время откладываем: убирать ещё нечего."""
    global _file, _program
    with _lock:
        if _file is not None:
            return
        _program = version
        _file = folder / "patterns.bin"
        try:
            mark, saved = marshal.loads(_file.read_bytes())
            if mark == _mark():
                _ready.update(saved)
        except (OSError, ValueError, EOFError, TypeError):
            pass  # запаса нет или он испорчен: соберём
        _compiler.compile = _compile
        gc.disable()


def end() -> None:
    """После загрузки: всё как обычно, а собранное впервые сохраняем для следующего запуска."""
    with _lock:
        if _file is None or _compiler.compile is not _compile:
            return
        _compiler.compile = _plain
        gc.enable()
        if _fresh:
            part = _file.with_suffix(".part")
            try:
                part.write_bytes(marshal.dumps((_mark(), dict(_ready))))
                os.replace(part, _file)
            except (OSError, ValueError):
                pass  # нет места: в следующий раз соберём снова
        _ready.clear()
