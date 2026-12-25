"""Две темы страницы: по умолчанию как в системе, обе описаны полностью и читаются."""
import re

from fastapi.testclient import TestClient

from lohvizor import server

from .test_server import yaml_cfg


def _page(tmp_path):
    api = server.create_app(str(yaml_cfg(tmp_path)))
    client = TestClient(api)
    out = client.get("/").text, client.get("/static/style.css").text, client.get("/static/theme.js")
    api.lohvizor.db.close()
    return out


def _themes(css):
    dark, light = (re.search(rf"^{re.escape(sel)} {{(.*?)^}}", css, re.S | re.M)[1]
                   for sel in (":root", ':root[data-theme="light"]'))
    return tuple(dict(re.findall(r"--([\w-]+): (#\w+)", block)) for block in (dark, light))


def test_theme_is_set_before_styles(tmp_path):
    page, css, script = _page(tmp_path)
    assert script.status_code == 200
    assert page.index("/static/theme.js") < page.index("/static/style.css")
    assert 'id="theme"' in page
    assert "color-scheme: dark" in css
    assert "color-scheme: light" in css


def _lum(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_both_themes_are_complete_and_readable(tmp_path):
    css = _page(tmp_path)[1]
    dark, light = _themes(css)
    assert set(dark) - set(light) == {"tag", "on-tag", "hot", "on-hot"}  # ценник одинаковый в обеих темах
    rules = css[css.index("* { box-sizing"):]
    assert set(re.findall(r"var\(--([\w-]+)\)", rules)) <= set(dark) | {"radius", "r2", "wide", "edge", "num", "sans", "head", "tabs", "v", "i"}
    for theme in (dark, {**dark, **light}):
        for text in ("text", "soft", "muted", "accent", "ok", "bad", "in"):
            for back in ("bg", "bg2", "panel"):
                assert _contrast(theme[text], theme[back]) >= 4.5, (text, back)
        assert _contrast(theme["on-tag"], theme["tag"]) >= 7
        assert _contrast(theme["on-hot"], theme["hot"]) >= 4.5
        assert _contrast(theme["on-fill"], theme["fill"]) >= 7
        assert _contrast(theme["ok-text"], theme["ok-bg"]) >= 4.5
        assert _contrast(theme["warn-text"], theme["warn-bg"]) >= 4.5
