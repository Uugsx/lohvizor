from __future__ import annotations

from types import SimpleNamespace

import pytest

from lotvizor.http_client import Fetcher

from .test_smoke import make_cfg


def test_rate_limiter_keeps_hosts_apart(tmp_path):
    """Пауза для одного хоста не держит другие: раньше сон шёл под общим замком."""
    from lotvizor.http_client import HostRateLimiter
    cfg = make_cfg(tmp_path)
    cfg.http = {"rate": {"slow.test": 5.0, "fast.test": 0}}
    lim = HostRateLimiter(cfg)
    assert lim.reserve("slow.test") == 0
    assert lim.reserve("slow.test") >= 4.9  # второй запрос к тому же хосту ждёт
    assert lim.reserve("fast.test") == 0  # другой хост не ждёт
    assert lim.reserve("fast.test") == 0


def test_not_found_is_not_retried(tmp_path, monkeypatch):
    import lotvizor.http_client as hc
    cfg = make_cfg(tmp_path)
    cfg.http = {"retries": 3, "rate": {"x.test": 0}}
    calls = []
    monkeypatch.setattr(hc.time, "sleep", lambda s: calls.append(("sleep", s)))

    def get(url, **kw):
        calls.append("get")
        return SimpleNamespace(status_code=404, text="")
    fetcher = Fetcher(cfg)
    fetcher._local.session = SimpleNamespace(get=get)
    with pytest.raises(RuntimeError, match="404"):
        fetcher.get("https://x.test/")
    assert calls == ["get"]


def test_server_error_retried_without_trailing_sleep(tmp_path, monkeypatch):
    import lotvizor.http_client as hc
    cfg = make_cfg(tmp_path)
    cfg.http = {"retries": 3, "rate": {"x.test": 0}}
    calls = []
    monkeypatch.setattr(hc.time, "sleep", lambda s: calls.append("sleep"))

    def get(url, **kw):
        calls.append("get")
        return SimpleNamespace(status_code=503, text="")
    fetcher = Fetcher(cfg)
    fetcher._local.session = SimpleNamespace(get=get)
    with pytest.raises(RuntimeError, match="503"):
        fetcher.get("https://x.test/")
    assert calls == ["get", "sleep", "get", "sleep", "get"]  # после последней попытки не спим


def test_429_waits_as_long_as_site_asks(tmp_path, monkeypatch):
    import lotvizor.http_client as hc
    cfg = make_cfg(tmp_path)
    cfg.http = {"retries": 2, "rate": {"x.test": 0}}
    naps = []
    monkeypatch.setattr(hc.time, "sleep", naps.append)
    answers = iter([SimpleNamespace(status_code=429, text="", headers={"Retry-After": "7"}),
                    SimpleNamespace(status_code=200, text="", headers={})])
    fetcher = Fetcher(cfg)
    fetcher._local.session = SimpleNamespace(get=lambda url, **kw: next(answers))
    assert fetcher.get("https://x.test/").status_code == 200
    assert naps == [7.0]
    assert hc.retry_after(SimpleNamespace(headers={"Retry-After": "3600"})) == hc.MAX_RETRY_AFTER
    assert hc.retry_after(SimpleNamespace(headers={"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"})) is None
