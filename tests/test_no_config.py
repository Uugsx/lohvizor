"""Без config.yaml команды не падают трассировкой: demo и ui создают настройки, остальные подсказывают."""
from lotvizor import cli


def test_report_without_config_explains(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LANG", "ru_RU.UTF-8")
    assert cli.main(["report"]) == 1
    out = capsys.readouterr().out
    assert "Не найден файл настроек" in out
    assert "lotvizor start" in out
    assert not (tmp_path / "config.yaml").exists()


def test_demo_without_config_creates_it(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["demo"]) == 0
    assert (tmp_path / "config.yaml").exists()
