"""Вкладку открывают ссылкой через решётку: обработчик стоит в конце старта, иначе его перебивает
переключение на поиск. Магазины при этом не уезжают в общий список площадок."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src" / "lohvizor" / "web"


def test_hash_opens_tab_after_boot():
    boot = (WEB / "home.js").read_text(encoding="utf-8")
    assert 'location.hash.slice(1)' in boot
    assert 'document.querySelector(\'.tab[data-view="\'' in boot
    assert '.tab[data-view]' in boot.split("const TABS", 1)[1].split(";", 1)[0]  # список берётся из самих вкладок
    page = (WEB / "index.html").read_text(encoding="utf-8")
    for view in ("markets", "saved", "shops", "sites", "demand", "search"):
        assert f'data-view="{view}"' in page


def test_search_link_wins_over_tab():
    """#q=… — это поиск, а не вкладка: он должен разбираться первым."""
    boot = (WEB / "home.js").read_text(encoding="utf-8")
    assert boot.index('link.get("q")') < boot.index("TABS.has(location.hash.slice(1))")


def test_market_chips_are_not_board_chips():
    """Класс board уводит чип в общий список площадок, откуда его снимает pickBoards."""
    shops = (WEB / "shops.js").read_text(encoding="utf-8")
    assert 'el("label", "chip board"' not in shops
    assert 'el("label", "chip"' in shops


def test_markets_search_goes_to_network():
    """Поиск в магазинах идёт в compare, а не в базу: иначе вкладка всегда пустая."""
    shops = (WEB / "shops.js").read_text(encoding="utf-8")
    assert 'api("/api/compare"' in shops
    assert "watchJob(" in shops


def test_hash_link_works_inside_open_page():
    """Переход по ссылке #markets в уже открытой странице — это hashchange, а не новая загрузка."""
    boot = (WEB / "home.js").read_text(encoding="utf-8")
    assert 'addEventListener("hashchange"' in boot


def test_search_card_opens_comparables():
    """Факты о продавце живут в блоке «Похожие», а он открывался только из старой ленты."""
    boot = (WEB / "home.js").read_text(encoding="utf-8")
    assert 'button("quiet", "Похожие", () => showComparables(lot.uid, c))' in boot
    css = (WEB / "style.css").read_text(encoding="utf-8")
    assert "grid-column: 1 / -1" in css.split(".card.comp", 1)[1].split("}", 1)[0]


def test_page_scripts_do_not_share_names():
    """let/const с именем из другого файла: браузер не загрузит такой файл целиком."""
    owner: dict[str, str] = {}
    for file in sorted(WEB.glob("*.js")):
        for name in set(re.findall(r"^(?:let|const|var|(?:async )?function) +([\w$]+)", file.read_text(encoding="utf-8"), re.M)):
            assert name not in owner, f"{name} есть и в {owner[name]}, и в {file.name}"
            owner[name] = file.name
