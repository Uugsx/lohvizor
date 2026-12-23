"""Ссылки на объявления ставятся только для http(s): «javascript:» с чужого сайта не выполнится."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "lohvizor" / "web"


def test_every_link_is_checked():
    for js in WEB.glob("*.js"):
        for n, line in enumerate(js.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\.href\s*=(?!\s*(?:\"|URL\.createObjectURL))", line):  # своя выгрузка таблицей можно
                assert "https?:" in line, f"{js.name}:{n}: ссылка без проверки схемы"
