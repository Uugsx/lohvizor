"""Ошибки чужой системы ловим у себя, а не на GitHub: на Windows части модулей Python нет."""
from __future__ import annotations

import subprocess
import sys

from .conftest import ROOT

CODE = """
import sys
for name in ("grp", "pwd", "resource", "termios", "tty", "pty"):  # есть только на Mac и Linux
    sys.modules[name] = None
import pytest
sys.exit(pytest.main(["--collect-only", "-q", "-p", "no:cacheprovider", "tests"]))
"""


def test_everything_opens_without_unix_modules():
    got = subprocess.run([sys.executable, "-c", CODE], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
    assert got.returncode == 0, got.stdout[-1500:] + got.stderr[-500:]
