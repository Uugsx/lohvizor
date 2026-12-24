"""Страница релиза говорит, что нового: сначала по-английски, потом по-русски."""
from __future__ import annotations

import re
from pathlib import Path

from lohvizor import __version__

PACK = Path(__file__).resolve().parents[1] / "packaging"


def test_this_version_has_news():
    text = (PACK / "news" / f"{__version__}.md").read_text(encoding="utf-8")
    english, russian = text.split("## Что нового")
    assert english.startswith("## What's new") and not re.search("[а-яё]", english, re.I)
    assert english.count("\n- ") == russian.count("\n- ") > 0
    assert "\u2014" not in text


def test_release_page_uses_the_news():
    flow = (PACK.parent / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert "packaging/news/${GITHUB_REF_NAME#v}.md" in flow and "--notes-file notes.md" in flow
