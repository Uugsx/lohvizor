from __future__ import annotations

import html
from typing import Any

import requests

from .db import Db
from .econ import Deal

API = "https://api.telegram.org/bot{token}/{method}"


class Notifier:
    def __init__(self, token: str | None, chat_id: str | None, db: Db | None = None,
                 disable_preview: bool = False):
        self.token = token
        self.chat_id = chat_id
        self.db = db
        self.disable_preview = disable_preview

    def _post(self, method: str, payload: dict[str, Any]) -> dict | None:
        if not (self.token and self.chat_id):
            return None
        try:
            r = requests.post(API.format(token=self.token, method=method),
                              json=payload, timeout=20)
            return r.json()
        except Exception:
            return None

    def deal_text(self, pair: dict, buy: dict, sell: dict, deal: Deal, search: str) -> str:
        def f(x: float) -> str:
            return f"{x:,.0f}".replace(",", " ")
        lines = [
            f"<b>АРБИТРАЖ · {html.escape(search)}</b>",
            f"маржа <b>{deal.margin * 100:.0f}%</b> · профит <b>{f(deal.profit_rub)} ₽</b>",
            "",
            f"🛒 <b>Вход</b> {html.escape(buy['title'][:90])}",
            f"{f(deal.buy_rub)} ₽ · {html.escape(buy.get('city') or '—')} · {html.escape(buy['source'])}",
            html.escape(buy["url"]),  # «&» в ссылке без экранирования Telegram отвергает всё сообщение
            "",
            f"💰 <b>Выход</b> {html.escape(sell['title'][:90])}",
            f"{f(deal.sell_rub)} ₽ · {html.escape(sell.get('city') or '—')} · {html.escape(sell['source'])}",
            html.escape(sell["url"]),
            "",
            (f"пошлина {f(deal.duty_rub)} ₽ · доставка {f(deal.shipping_rub)} ₽ · "
             f"сборы {f(deal.fees_rub)} ₽ · резерв {f(deal.reserve_rub)} ₽"),
            f"совпадение {pair['score']:.2f}",
        ]
        return "\n".join(lines)

    def send_pair(self, pair: dict, buy: dict, sell: dict, deal: Deal, search: str) -> bool:
        photo = (buy.get("images") or ["", ""])[0] if isinstance(buy.get("images"), list) else ""
        kb = {"inline_keyboard": [[
            {"text": "👍 В работу", "callback_data": f"take:{pair['id']}"},
            {"text": "🚫 Мимо", "callback_data": f"skip:{pair['id']}"},
        ]]}
        text = self.deal_text(pair, buy, sell, deal, search)
        payload = {"chat_id": self.chat_id, "caption": text, "parse_mode": "HTML",
                   "reply_markup": kb}  # disable_preview про превью ссылок, звук уведомления не трогаем
        res = None
        if photo:
            res = self._post("sendPhoto", {"photo": photo, **payload})
        if not res or not res.get("ok"):
            res = self._post("sendMessage", {"chat_id": self.chat_id, "text": text,
                                             "parse_mode": "HTML",
                                             "reply_markup": kb,
                                             "disable_web_page_preview": self.disable_preview})
        return bool(res and res.get("ok"))

    def poll_callbacks(self, timeout: int = 0) -> int:
        if not (self.token and self.db):
            return 0
        handled = 0
        res = self._post("getUpdates", {"timeout": timeout, "allowed_updates": ["callback_query"]})
        for upd in (res or {}).get("result") or []:
            # подтверждаем сразу: иначе непонятный апдейт будет приходить вечно
            if upd.get("update_id"):
                self._post("getUpdates", {"offset": upd["update_id"] + 1})
            cq = upd.get("callback_query") or {}
            data = cq.get("data") or ""
            action, _, pid = data.partition(":")
            if not pid.isdigit():
                continue
            status = {"take": "taken", "skip": "skipped"}.get(action)
            if status:
                self.db.set_pair_status(int(pid), status)
                handled += 1
            self._post("answerCallbackQuery", {"callback_query_id": cq.get("id"),
                                               "text": status or "ok"})
        return handled

    def console(self, text: str) -> None:
        print(text.replace("<b>", "").replace("</b>", ""))
        print("-" * 60)
