/* Цены в магазинах: товар по ссылке и скидки по словам */
const inCur = (v, cur) => plain(v, cur || "RUB");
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
function wordBlock(w) {
  const box = el("div", "shop-word"), head = el("div", "saved-row"), t = el("div");
  t.append(el("strong", null, w.words), el("p", "muted", [w.max_rub ? "до " + inCur(w.max_rub) : "любая цена", w.found.length ? "найдено: " + w.found.length : "пока ничего"].join(" · ")));
  head.append(t, dropButton("/api/shops/words/" + w.id)); box.append(head);
  w.found.forEach((x) => {
    const r = el("div", "shop-deal"), facts = [x.store];
    if (x.old_price) facts.push("было " + inCur(x.old_price));
    r.append(outLink("saved-link", x.title, x.url), el("span", null, x.price ? inCur(x.price) : "цена по ссылке"), el("span", "muted", facts.filter(Boolean).join(" · ")));
    box.append(r);
  });
  return box;
}
async function loadShops() {
  const box = $("#shops"); let d;
  try { d = await api("/api/shops"); } catch (e) { box.replaceChildren(el("p", null, "Не загрузилось: " + e.message)); return; }
  const url = el("input"), target = el("input"), words = el("input"), max = el("input"), out = [];
  const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body) });
  out.push(el("h2", null, "Цена товара по ссылке"),
    el("p", null, "Вставь ссылку на товар в магазине. Проверяю цену каждые 6 часов, пока программа включена."),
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
  out.push(el("h2", null, "Скидки по словам"),
    el("p", null, "Ловлю новые скидки на Pepper.ru: туда люди выкладывают находки из Ozon, Wildberries, Яндекс Маркета и других магазинов."),
    shopForm([{ title: "Товар", input: words, type: "text", id: "shop-words", hint: "наушники akg", need: true },
      { title: "Не дороже, ₽", input: max, type: "number", id: "shop-max", hint: "любая цена" }], "Ловить",
    () => post("/api/shops/words", { words: words.value.trim(), max_rub: Number(max.value) || null })));
  d.words.forEach((w) => out.push(wordBlock(w)));
  if (!home.bot.ready) out.push(el("p", "note", "Бот не подключён, поэтому новое увидишь только здесь. Подключить его можно в «Сохранённом»."));
  box.replaceChildren(...out);
}
