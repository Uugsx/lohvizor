/* Цены в магазинах: товар по ссылке и скидки по словам */
const inCur = (v, cur) => plain(v, cur || "RUB");
let shopAt = 0; // когда последний раз обходил скидки
function shopForm(fields, label, send) {
  const f = el("form", "own-form"), note = el("p", "note"), go = el("button", "btn", label), wrap = el("div");
  note.setAttribute("role", "status");
  fields.forEach(({ title, input, type, id, hint, need }) => {
    const l = el("label", "fld" + (type === "number" ? "" : " grow")); input.type = type; input.id = id; input.required = !!need;
    if (type === "number") { input.min = 0; input.step = "any"; } else input.maxLength = type === "url" ? 1000 : 100;
    if (hint) input.placeholder = hint;
    l.append(el("span", null, title), input); f.append(l);
  });
  f.append(go);
  f.onsubmit = async (ev) => {
    ev.preventDefault(); go.disabled = true; note.textContent = "Смотрю…";
    try { await send(); note.textContent = ""; await loadShops(); }
    catch (e) { note.textContent = "Не получилось: " + e.message; }
    go.disabled = false;
  };
  wrap.append(f, note); return wrap;
}
function dropButton(path) {
  return button("quiet", "Убрать", async (ev) => {
    ev.target.disabled = true;
    try { await api(path, { method: "DELETE" }); await loadShops(); } catch (e) { ev.target.disabled = false; ev.target.textContent = "Ещё раз"; }
  });
}
function shopRow(x) {
  const r = el("div", "saved-row"), t = el("div"), facts = [x.shop];
  if (x.price < x.first) facts.push("было " + inCur(x.first, x.currency));
  if (x.low < x.price) facts.push("самая низкая " + inCur(x.low, x.currency));
  if (x.target) facts.push("жду " + inCur(x.target, x.currency));
  if (!x.in_stock) facts.push("нет в наличии");
  t.append(outLink("saved-link", x.title, x.url), el("p", "muted", facts.join(" · ")));
  if (x.error) t.append(el("p", "note", "Последняя проверка не удалась: " + x.error));
  const price = el("strong", "shop-price", inCur(x.price, x.currency)); if (x.price < x.first) price.classList.add("down");
  r.append(t, price, dropButton("/api/shops/" + x.id)); return r;
}
/* «2 ч назад»: время последнего обхода скидок */
function sinceText(ts) {
  if (!ts) return "";
  const h = Math.floor((Date.now() / 1000 - ts) / 3600);
  if (h < 1) return " · меньше часа назад";
  return h < 24 ? " · " + many(h, "час", "часа", "часов") + " назад" : " · " + many(Math.floor(h / 24), "день", "дня", "дней") + " назад";
}
function wordBlock(w, scanned) {
  const box = el("div", "shop-word"), head = el("div", "saved-row"), t = el("div");
  t.append(el("strong", null, w.words), el("p", "muted", [w.max_rub ? "до " + inCur(w.max_rub) : "любая цена", w.found.length ? "найдено: " + w.found.length : "пока ничего"].join(" · ")));
  if (!w.found.length) t.append(el("p", "muted", "Обошёл " + scanned + " свежих скидок" + sinceText(shopAt) + " · проверяю каждые полчаса, пока программа включена"));
  head.append(t, dropButton("/api/shops/words/" + w.id)); box.append(head);
  const deals = (list) => w[list].forEach((x) => {
    const r = el("div", "shop-deal"), facts = [x.store];
    if (x.old_price) facts.push("было " + inCur(x.old_price));
    r.append(outLink("saved-link", x.title, x.url), el("span", null, x.price ? inCur(x.price) : "цена по ссылке"), el("span", "muted", facts.filter(Boolean).join(" · ")));
    box.append(r);
  });
  deals("found");
  if (!w.found.length && w.near.length) {
    box.append(el("p", "muted", "Похожее, но совпало не целиком:"));
    deals("near");
  }
  return box;
}
async function loadShops() {
  const box = $("#shops"); let d;
  try { d = await api("/api/shops"); } catch (e) { box.replaceChildren(el("p", null, "Не загрузилось: " + e.message)); return; }
  const url = el("input"), target = el("input"), words = el("input"), max = el("input"), out = [];
  const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body) });
  out.push(el("h2", null, "Цена товара по ссылке"),
    el("p", null, PHONE_LOOKS ? "Вставь ссылку на товар в магазине. Проверяю цену каждые 6 часов и присылаю уведомление, даже если приложение закрыто." : "Вставь ссылку на товар в магазине. Проверяю цену каждые 6 часов, пока программа включена."),
    shopForm([{ title: "Ссылка на товар", input: url, type: "url", id: "shop-url", hint: "https://", need: true },
      { title: "Сообщить, когда станет не дороже", input: target, type: "number", id: "shop-target", hint: "любое снижение" }], "Следить",
    () => post("/api/shops", { url: url.value.trim(), target: Number(target.value) || null })));
  d.items.forEach((x) => out.push(shopRow(x)));
  if (d.items.length) {
    const note = el("span", "muted"), go = button("quiet", "Проверить сейчас", async () => {
      go.disabled = true; note.textContent = "Смотрю…";
      try { await watchJob((await post("/api/shops/check", {})).job); await loadShops(); } catch (e) { note.textContent = "Не получилось: " + e.message; go.disabled = false; }
    });
    out.push(go, note);
  }
  // Pepper.ru про российские магазины: в другой стране он ни к чему, если слова уже не заведены
  if (!home.country || home.country === "RU" || d.words.length) out.push(el("h2", null, "Скидки по словам"),
    el("p", null, "Ловлю новые скидки на Pepper.ru: туда люди выкладывают находки из Ozon, Wildberries, Яндекс Маркета и других магазинов."),
    shopForm([{ title: "Товар", input: words, type: "text", id: "shop-words", hint: "наушники akg", need: true },
      { title: "Не дороже, ₽", input: max, type: "number", id: "shop-max", hint: "любая цена" }], "Ловить",
    () => post("/api/shops/words", { words: words.value.trim(), max_rub: Number(max.value) || null })));
  shopAt = d.deals_at;
  d.words.forEach((w) => out.push(wordBlock(w, d.deals)));
  if (d.items.length || d.words.length) out.push(notesBox());
  if (!home.bot.ready && !PHONE) out.push(el("p", "note", "Бот не подключён, поэтому новое увидишь только здесь. Подключить его можно в «Сохранённом»."));
  box.replaceChildren(...out);
}

/* ---------- магазины сети ---------- */
let marketBusy = false;
async function loadMarkets() {
  const box = $("#markets");
  if (marketBusy) return;
  marketBusy = true;
  try { if (!state.sources.length) await loadSources(); }
  catch (e) { marketBusy = false; box.replaceChildren(el("p", "note", "Не получилось: " + e.message)); return; } // вкладку могли открыть ссылкой до загрузки списка площадок
  const all = state.sources.filter((s) => s.shop), own = all.filter((s) => s.country === home.country);
  if (home.country && !own.length) {
    marketBusy = false;
    box.replaceChildren(el("p", null, "В этой стране магазинов пока нет. Чужие можно отметить в «Поиске», в списке «Другие страны»."));
    return;
  }
  const shops = home.country ? own : all, form = el("form", "own-form"), q = el("input", null), go = el("button", "btn primary", "Найти");
  const note = el("p", "note"), out = el("div");
  note.setAttribute("role", "status");
  q.id = "market-q"; q.maxLength = 100; q.required = true; q.placeholder = "playstation 5";
  const l = el("label", "fld grow"); l.append(el("span", null, "Товар"), q);
  form.append(l, go);
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const keys = shops.filter((x) => $("#markets .chips input[value='" + x.key + "']").checked).map((x) => x.key);
    if (!keys.length) { note.textContent = "Включи хотя бы один магазин."; return; }
    note.textContent = "";
    out.replaceChildren(el("p", "muted", "Ищу в магазинах…"));
    const words = q.value.trim();
    try {
      // магазины ходят в сеть через compare: база наполняется, дальше читаем уже её
      const { job: jid } = await api("/api/compare", { method: "POST", body: JSON.stringify({ query: words, sources: keys }) });
      const done = await watchJob(jid, (j) => { out.firstChild.textContent = j.log[j.log.length - 1] || "Ищу в магазинах…"; });
      // берём готовые карточки из задания: по названию магазины не фильтруются, у них русские заголовки
      const rows = (done.result.markets || []).filter((m) => keys.includes(m.source));
      const found = rows.flatMap((m) => m.items || []);
      const lost = rows.some((m) => m.error || m.closed) && missing({ markets: rows.filter((m) => m.error || m.closed) });
      if (lost) note.textContent = lost.textContent;
      found.sort((a, b) => (a.price_rub ?? Infinity) - (b.price_rub ?? Infinity));
      drawMarketList(shops, found, out, keys);
    } catch (e) { out.replaceChildren(el("p", "note", "Не получилось: " + e.message)); }
  };
  const where = el("p", own.length ? null : "note",
    own.length ? "Показаны магазины выбранной страны." : "Страна не выбрана, поэтому показаны все.");
  const head = el("p", null, "Интернет-магазины ищутся иначе, чем доски объявлений: у них нет города, а часть закрыта для чужих стран. Включённые магазины участвуют и в обычном поиске.");
  const chips = el("div", "chips");
  shops.forEach((s) => {
    // без класса board: иначе список магазинов уезжает в площадки при смене режима
    const lab = el("label", "chip"), i = el("input"); i.type = "checkbox"; i.value = s.key; i.checked = !!s.enabled;
    i.onchange = async () => {
      const on = shops.filter((x) => $("#markets .chips input[value='" + x.key + "']").checked).map((x) => x.key);
      // шлём весь набор: доски остаются включёнными, меняются только магазины
      const all = state.sources.filter((x) => !x.shop && x.enabled).map((x) => x.key).concat(on);
      try {
        await api("/api/settings", { method: "POST", body: JSON.stringify({ sources: all }) });
        s.enabled = i.checked;
      } catch (e) { note.textContent = "Не сохранилось: " + e.message; }
    };
    lab.append(i, el("span", null, s.title), el("small", null, s.keyless ? countryName(s.country) + " · нужен ключ" : countryName(s.country)));
    chips.append(lab);
  });
  // ни один не отмечен — «Найти» сразу отвечает отказом: отмечаем хотя бы первый магазин страны
  if (shops.length && !shops.some((s) => s.enabled)) chips.querySelector("input").checked = true;
  head.className = "muted"; box.replaceChildren(...(own.length ? [] : [where]), form, chips, note, out, head);
  out.append(el("p", "muted", "Напиши товар и нажми «Найти»."));
  marketBusy = false;
}
function drawMarketList(shops, items, out, keys) {
  if (!items.length) {
    // без ключа магазин отвечает пусто, а не ошибкой: иначе человек ищет поломку у себя
    const mute = (keys || []).filter((k) => (shops.find((s) => s.key === k) || {}).keyless);
    const why = mute.length === keys?.length && mute.length ? (PHONE ? " Этот магазин в приложении для телефона не работает." : " Этому магазину нужен ключ: впиши EBAY_OAUTH_TOKEN в файл .env рядом с config.yaml и перезапусти программу.") : " Магазин мог не пустить: посмотри его состояние в «Настройках», «Проверить площадки».";
    out.replaceChildren(el("p", "muted", "Пусто." + why)); return;
  }
  out.replaceChildren(...items.map((x) => {
    const r = el("div", "saved-row"), t = el("div"), a = outLink("saved-link", x.title, x.url);
    t.append(a, el("div", "muted", (shops.find((s) => s.key === x.source) || { title: x.source }).title + " · " + inCur(x.price, x.currency) + (stockNote(x) ? " · " + stockNote(x) : "")));
    r.append(t); return r;
  }));
}
