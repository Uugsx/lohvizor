/* Обмен: кто готов меняться, подходит ли ему моя вещь, кто кому доплачивает и выгодно ли это */
const swaps = { data: null, side: "", sort: "fit", max: "", job: "", run: 0, home: "", cur: "", rest: null };
const SWAP_LEVEL = { exact: "хочет именно твою вещь", fits: "твоя вещь подходит", any: "рассмотрит варианты", close: "хочет похожее", other: "хочет другое" };
const SWAP_SIDE = { you: "просит доплату с тебя", them: "доплатит сам", both: "доплата в любую сторону", even: "без доплаты" };
const swapSites = () => state.sources.filter((s) => !s.retail && !s.keyless && s.country === home.country).sort((a, b) => /^(olx|avito|lalafo)/.test(b.key) - /^(olx|avito|lalafo)/.test(a.key));
const swapKeys = () => [...document.querySelectorAll("#swap-sites input:checked")].map((i) => i.value);

async function loadSwap() {
  if (swaps.home !== home.country) { // страну сменили: свои площадки и свой город, прежние обмены уже не про неё
    if (swaps.job) $("#swap-halt").click();
    swaps.home = home.country; swaps.data = null; $("#swap-body").innerHTML = ""; $("#swap-city").value = "";
    $("#swap-sites").replaceChildren(...swapSites().map((s, n) => { const l = el("label", "check"), i = el("input"); i.type = "checkbox"; i.value = s.key; i.checked = n < 4; l.append(i, el("span", null, s.title)); return l; }));
  }
  if (swaps.cur && swaps.cur !== home.cur) { // суммы вписаны в прежней валюте
    const k = (home.rates[swaps.cur] || 1) / (home.rates[home.cur] || 1), turn = (v) => (Number(v) > 0 ? Number((v * k).toPrecision(3)) : "");
    $("#swap-worth").value = turn($("#swap-worth").value); swaps.max = turn(swaps.max);
  }
  swaps.cur = home.cur; drawSwaps();
  $("#swap-worth-name").textContent = "Моя вещь стоит, " + curSign();
  $("#swap-status").textContent = swapSites().length ? "" : "Сначала выбери свою страну вверху.";
  $("#swap-go").disabled = !swapSites().length;
  swapRecent();
  try { // купленное со склада чаще всего и меняют
    const rows = (await api("/api/stock")).rows || [];
    $("#swap-things").replaceChildren(...[...new Set([...rows.filter((r) => r.status === "bought").map((r) => r.title || r.name), ...swapPast().map((p) => p[0])].filter(Boolean))].map((t) => { const o = el("option"); o.value = t; return o; }));
  } catch (e) { /* подсказок нет: вещь можно вписать руками */ }
}
function swapPast() { try { return JSON.parse(saved("swaps") || "[]").filter((p) => Array.isArray(p) && typeof p[0] === "string"); } catch (e) { return []; } }
function swapRecent() {
  const box = $("#swap-recent"), list = swapPast(); box.hidden = !list.length;
  box.replaceChildren(el("span", null, "Недавно:"), ...list.map(([mine, want, more]) => button("", want ? mine + " → " + want : mine + " → что угодно", () => { swapRecall(mine, want, more); findSwaps(); })));
}
function swapRecall(mine, want, more) { // прошлый обмен возвращаем целиком: город, площадки и своя оценка
  $("#swap-mine").value = mine; $("#swap-want").value = want || "";
  if (!more || more.home !== home.country) return; // записан в другой стране: её города и площадки тут не подходят
  const k = (home.rates[more.cur] || 1) / (home.rates[home.cur] || 1);
  $("#swap-city").value = more.city || ""; $("#swap-worth").value = more.worth ? Number((more.worth * k).toPrecision(more.cur === home.cur ? 15 : 3)) : "";
  const boxes = [...document.querySelectorAll("#swap-sites input")];
  if (boxes.some((i) => more.keys.includes(i.value))) boxes.forEach((i) => { i.checked = more.keys.includes(i.value); });
}
function swapBusy(on) { $("#swap-go").hidden = on; $("#swap-halt").hidden = !on; }

async function findSwaps() {
  const mine = $("#swap-mine").value.trim(), want = $("#swap-want").value.trim(), line = $("#swap-status"), keys = swapKeys(), worth = Number($("#swap-worth").value);
  if (swaps.job) return;
  if (mine.length < 2) { line.textContent = "Напиши, что отдаёшь: например, iPhone 13 128"; $("#swap-mine").focus(); return; }
  if (!keys.length) { line.textContent = "Отметь хотя бы одну площадку"; $("#swap-more").open = true; return; }
  if (worth < 0) { line.textContent = "Цена не бывает меньше нуля."; $("#swap-worth").focus(); return; }
  const city = $("#swap-city").value.trim(), more = { home: home.country, cur: home.cur, city, keys, worth: worth || "" };
  const run = ++swaps.run; swaps.job = "wait"; swapBusy(true); swaps.data = null; swaps.side = ""; swaps.max = "";
  $("#swap-body").replaceChildren(skeleton()); line.textContent = "Ищу обмены и узнаю цены, это займёт до минуты…";
  try {
    const jid = (await api("/api/swap", { method: "POST", body: JSON.stringify({ mine, want, sources: keys, city, mine_rub: worth > 0 ? inRub(worth) : null }) })).job;
    if (run !== swaps.run) { haltJob(jid); return; }
    swaps.job = jid;
    const r = (await watchJob(jid, (j) => { if (run === swaps.run && j.log.length) line.textContent = j.log.slice(-1)[0]; })).result;
    if (run !== swaps.run) return;
    line.textContent = ""; swaps.data = { ...r, keys };
    saved("swaps", JSON.stringify([[mine, want, more], ...swapPast().filter((p) => p[0].toLowerCase() !== mine.toLowerCase() || (p[1] || "").toLowerCase() !== want.toLowerCase())].slice(0, 5)));
    swapRecent(); drawSwaps();
  } catch (e) {
    if (run !== swaps.run) return;
    $("#swap-body").innerHTML = ""; line.textContent = "Не получилось: " + e.message;
  }
  swaps.job = ""; swapBusy(false);
}

/* ---------- расчёт на карточке ---------- */
const swapVerdict = (d) => d.kind === "unknown" ? "Цены нет, договаривайтесь" : d.guess ? (d.kind === "even" ? "По рынку выходит поровну" : (d.kind === "pay" ? "По рынку с тебя около " : "По рынку тебе около ") + cash(Math.abs(d.pay_rub))) : d.kind === "even" ? "Ключ в ключ" : (d.kind === "pay" ? "Доплатишь " : "Тебе доплатят ") + (d.named ? "" : "около ") + cash(Math.abs(d.pay_rub));
function swapGain(x) {
  const d = x.deal, small = Math.abs(d.gain_rub) < 0.03 * Math.max(d.value_rub, 1);
  if (d.kind === "unknown") return null;
  if (d.guess) return el("span", "muted", "своей цены продавец не назвал, считаю по обычной"); // честный ли обмен, без его цены не сказать
  if (!x.known) return el("span", "muted", "обычной цены не знаю, считаю по цене продавца");
  return small ? el("span", "muted", "обмен честный: по рынку выходит поровну") : d.gain_rub > 0 ? el("span", "swap-plus", "выгода " + cash(d.gain_rub)) : el("span", "swap-minus", "теряешь " + cash(-d.gain_rub));
}
function swapLetter(x) { // продавцу пишем на языке его страны
  const d = x.deal, mine = swaps.data.mine.title, theirs = x.lot.title, cur = x.lot.currency || src(x.lot.source).currency, form = swaps.data.letter || [];
  const sum = home.rates[cur] ? plain(roundSum(Math.abs(d.pay_rub), cur), cur) : cash(Math.abs(d.pay_rub)); // в деньгах продавца, а не в тех, что показаны на странице
  if (form.length) return [form[0].replace("{theirs}", () => theirs).replace("{mine}", () => mine), { pay: form[1], get: form[2], even: form[3] }[d.kind], form[4]].filter(Boolean).join(" ").replace("{sum}", () => sum);
  return "Здравствуйте! Интересует обмен: мой " + mine + " на ваш " + theirs + "." + (d.kind === "pay" ? " Доплачу " + sum + "." : d.kind === "get" ? " С вашей доплатой " + sum + "." : d.kind === "even" ? " Предлагаю без доплат." : "") + " Пришлю фото, всё расскажу.";
}
function copyButton(label, text) {
  const b = button("quiet", label, async () => {
    try { await navigator.clipboard.writeText(text()); b.textContent = "Скопировано"; }
    catch (e) { const t = el("textarea", "swap-text"); t.value = text(); t.rows = 4; b.after(t); t.focus(); t.select(); }
    setTimeout(() => { b.textContent = label; }, 2500);
  });
  return b;
}
function swapCard(x) {
  const c = lotCard(x.lot), d = x.deal, box = el("div", "swap-deal " + d.kind), tags = el("p", "swap-tags");
  box.append(el("strong", null, swapVerdict(d))); const gain = swapGain(x); if (gain) box.append(gain);
  if (x.known) box.append(el("span", "muted", "обычно стоит " + cash(d.value_rub)));
  if (x.level) tags.append(el("span", "tag" + (/exact|fits/.test(x.level) ? " good" : ""), SWAP_LEVEL[x.level]));
  if (!x.same) tags.append(el("span", "tag", "другая версия"));
  if (SWAP_SIDE[x.side]) tags.append(el("span", "tag", SWAP_SIDE[x.side]));
  if (d.odd) tags.append(el("span", "tag warn", "слишком выгодно, проверь"));
  if (d.clash) tags.append(el("span", "tag warn", x.side === "them" ? "ждёт вещь дороже твоей" : "хочет доплату, хотя его вещь дешевле"));
  if (d.far) tags.append(el("span", "tag warn", "большая разница в цене"));
  if (tags.children.length) box.append(tags);
  if (x.wants) { const p = el("p", "muted"); p.append(el("span", null, "Хочет:"), " ", el("q", "lot-meta", x.wants)); box.append(p); }
  else if (x.quote) box.append(el("q", "muted lot-meta", x.quote));
  $(".lot-title", c).before(box); $(".lot-actions", c).append(copyButton("Текст продавцу", () => swapLetter(x)));
  return c;
}

/* ---------- выдача ---------- */
/* предел доплаты: пусто это любая, а 0 значит «не доплачиваю» */
const swapTop = () => (String(swaps.max).trim() === "" ? Infinity : inRub(Math.max(0, Number(swaps.max) || 0)));
const swapFits = (x) => !isGone(x.lot) && x.deal.pay_rub <= swapTop();
const SWAP_GROUPS = ["ready", "other", "silent", "shops", "crumbs"], SWAP_CRUMB = 0.03;
function swapPick(rows) {
  const d = (x) => x.deal, when2 = (x) => when(x.lot), fit = rows.filter((x) => swapFits(x) && (!swaps.side || d(x).kind === swaps.side));
  const by = { gain: (a, b) => d(a).odd - d(b).odd || d(b).gain_rub - d(a).gain_rub, pay: (a, b) => d(a).pay_rub - d(b).pay_rub, new: (a, b) => when2(b) - when2(a) }[swaps.sort];
  return by ? [...fit].sort((a, b) => (d(a).kind === "unknown") - (d(b).kind === "unknown") || by(a, b)) : fit;
}
function swapWorth(data) { // своя вещь: сколько стоит, откуда число и поле, чтобы поправить
  const box = el("form", "swap-worth"), m = data.mine, i = el("input"), ok = el("button", "btn", "Пересчитать"), text = el("div");
  text.append(el("span", "muted lot-meta", m.title), el("strong", null, m.rub ? cash(m.rub) : "Цена неизвестна"));
  text.append(el("span", "muted", m.own ? "твоя оценка" : m.usual ? "обычная цена, объявлений: " + m.usual.count : "похожих объявлений мало: впиши цену сам, и я посчитаю доплаты"));
  if (m.odd) text.append(el("span", "swap-minus", "обычно такая вещь стоит около " + cash(m.usual.rub) + ", проверь нули"));
  i.type = "number"; i.min = 1; i.step = "any"; i.required = true; i.placeholder = "Своя цена, " + curSign(); i.setAttribute("aria-label", i.placeholder);
  box.append(text, i, ok);
  box.onsubmit = async (ev) => {
    ev.preventDefault(); ok.disabled = true;
    try {
      const sum = inRub(i.value), all = SWAP_GROUPS.flatMap((g) => data[g] || []);
      const rows = await api("/api/swap/recount", { method: "POST", body: JSON.stringify({ mine_rub: sum, rows: all.map((x) => ({ ask_rub: x.deal.ask_rub, value_rub: x.deal.value_rub, side: x.side, amount_rub: x.amount_rub })) }) });
      rows.forEach((d, n) => { all[n].deal = d; });
      SWAP_GROUPS.forEach((g) => { data[g] = []; }); // с новой оценкой мелочь может стать ровней, и наоборот
      all.forEach((x) => data[x.deal.kind !== "unknown" && x.deal.value_rub < SWAP_CRUMB * sum ? "crumbs" : x.group].push(x));
      data.mine = { ...m, rub: sum, own: true, odd: !!m.usual && (sum > m.usual.rub * 5 || sum < m.usual.rub / 5) }; $("#swap-status").textContent = ""; drawSwaps();
    } catch (e) { ok.disabled = false; $("#swap-status").textContent = "Не получилось: " + e.message; }
  };
  return box;
}
function swapTools(data, redraw) {
  const box = el("div", "swap-tools"), sides = el("div", "modes"), counts = [];
  const recount = () => {
    counts.forEach(([k, node]) => { node.textContent = data.ready.filter((x) => swapFits(x) && (!k || x.deal.kind === k)).length; });
    const head = $("#swap-ready"); if (head) head.textContent = "Готовы меняться: " + swapPick(data.ready).length;
  }; // те же, что под заголовком
  [["", "Все"], ["even", "Ключ в ключ"], ["get", "Мне доплатят"], ["pay", "Доплачу я"]].forEach(([k, name]) => {
    const b = button("", null, () => { swaps.side = k; sides.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); redraw(); });
    const small = el("small"); counts.push([k, small]); b.append(el("span", null, name), " ", small); b.setAttribute("aria-pressed", String(swaps.side === k)); sides.append(b);
  });
  recount(); box.recount = swaps.recount = recount;
  const top = el("label", "fld"), i = el("input"); i.type = "number"; i.min = 0; i.step = "any"; i.placeholder = "любая"; i.value = swaps.max; i.oninput = () => { swaps.max = i.value; redraw(); };
  top.append(el("span", null, "Доплачу не больше, " + curSign()), i);
  box.append(sides, top, selectBox("Сначала", { fit: "кому подходит моя вещь", gain: "где выгоднее", pay: "где меньше доплата", new: "свежие" }, swaps.sort, (v) => { swaps.sort = v; redraw(); }));
  return box;
}
function swapWatch(data) {
  if (PHONE && !PHONE_LOOKS) return el("div");
  const box = el("div", "watch"), text = el("div", "watch-text"), note = el("p", null, PHONE ? "Приложение пришлёт уведомление, когда появится человек, которому нужна твоя вещь." : "Бот напишет в Telegram, когда появится человек, которому нужна твоя вещь."); text.append(el("strong", null, "Поймать обмен первым"), note);
  if (!home.bot.ready) { box.append(text, connectBox()); return box; }
  const go = button("btn", "Следить за обменами", async () => {
    go.disabled = true;
    try {
      for (const query of data.want.length ? data.want : [data.word + " " + data.mine.title]) await api("/api/watch", { method: "POST", body: JSON.stringify({ query, sources: data.keys, city: data.city, swap: data.mine.title }) });
      go.textContent = "Слежу"; if (PHONE && !window.Phone.notes()) window.Phone.askNotes(); if (!home.bot.running) note.textContent = "Сохранил, но бот сейчас не запущен. Перезапусти программу с ярлыка.";
    } catch (e) { go.disabled = false; note.textContent = "Не получилось: " + e.message; }
  });
  box.append(text, go); return box;
}
function swapAdvert(data) { // своё объявление об обмене: чтобы находили и тебя
  const box = el("details", "repair"), t = el("textarea", "swap-text"), want = [...data.want, ...(data.skipped || [])].join(", "), ru = RUSSIAN_LANDS.includes(home.country); t.rows = 5; t.setAttribute("aria-label", "Текст объявления об обмене");
  t.value = ru ? "Обмен: " + data.mine.title + (want ? " на " + want : "") + ".\n" + (want ? "Другие варианты тоже предлагайте. " : "Предлагайте ваши варианты. ") + "Доплата в любую сторону, договоримся.\nСостояние хорошее, всё работает, проверка при встрече."
    : "Trade: " + data.mine.title + (want ? " for " + want : "") + ".\nOpen to other offers, cash can go either way.\nGood condition, everything works, you can check it when we meet.";
  box.append(el("summary", null, "Выложить своё объявление об обмене"), el("p", "muted", "Готовый текст, поправь под себя. С ним найдут и тебя."), t, copyButton("Скопировать текст", () => t.value));
  return box;
}
const swapSafety = () => { const d = el("details", "repair"), ul = el("ul"); d.append(el("summary", null, "Как не попасться на обмене"), ul);
  ["Меняйся при встрече, вещь на вещь. Первым ничего не отправляй.", "Телефон: владелец при тебе выходит из iCloud или Google, проверь IMEI и звонок.", "Доплату отдавай после проверки, ссылки «на оплату» не открывай.", "Коробка, чек и номера на вещи должны совпадать."].forEach((t) => ul.append(el("li", null, t))); return d; };

function drawSwaps() {
  const data = swaps.data, body = $("#swap-body"); if (!data) return;
  const list = el("div"), dead = data.sources.filter((s) => s.error && !s.count).map((s) => srcTitle(s.source));
  body.replaceChildren(swapWorth(data));
  if (dead.length) body.append(el("p", "note", "Не ответили: " + dead.join(", ")));
  if (data.city && data.city_known === false) body.append(el("p", "note", "Города «" + data.city + "» не знаю, искал как есть. Проверь, нет ли опечатки."));
  if ((data.skipped || []).length) body.append(el("p", "note", "Ищу не больше трёх желаний сразу. Не искал: " + data.skipped.join(", ")));
  const draw = () => {
    list.innerHTML = "";
    const ready = swapPick(data.ready), quiet = swapPick(data.silent), shop = swapPick(data.shops), other = swapPick(data.other || []);
    const head = el("h2", null, "Готовы меняться: " + ready.length); head.id = "swap-ready"; list.append(head); if (ready.length + quiet.length + shop.length + other.length) list.append(viewSwitch());
    if (ready.length) { const g = el("div", "lots cards rich"); g.append(...ready.map(swapCard)); list.append(g); }
    else list.append(el("p", null, !data.ready.length && data.want.length && !quiet.length ? "Ничего не нашлось. Попробуй другое название или больше площадок." : data.ready.length ? "По этим условиям никого. Ослабь фильтр." : data.want.length ? "Прямо про обмен никто не написал. Ниже те, кому можно предложить, или оставь «Что хочу» пустым." : "Пока никто не ищет такую вещь. Впиши, что хочешь взамен, или включи слежение."));
    if (quiet.length) { const d = el("details", "repair"), g = el("div", "lots cards rich"); d.open = !ready.length; g.append(...quiet.map(swapCard)); d.append(el("summary", null, "Про обмен не пишут, но можно предложить: " + quiet.length), g); list.append(d); }
    if (shop.length) { const d = el("details", "repair"), g = el("div", "lots cards rich"); g.append(...shop.map(swapCard)); d.append(el("summary", null, "Магазины, берут вещь в зачёт: " + shop.length), el("p", "muted", "Обычно оценивают дешевле рынка: узнай их цену до встречи."), g); list.append(d); }
    if (other.length) { const d = el("details", "repair"), g = el("div", "lots cards rich"); g.append(...other.map(swapCard)); d.append(el("summary", null, "Меняются, но хотят другое: " + other.length), g); list.append(d); }
    const small = (data.crumbs || []).length;
    const skipped = [data.refused && "против обмена: " + data.refused, data.elsewhere && "хотят другое: " + data.elsewhere, data.stale && "висят дольше двух месяцев: " + data.stale, small && "намного дешевле твоей вещи: " + small].filter(Boolean);
    if (skipped.length) { const p = el("p", "muted swap-hidden"); p.append(el("span", null, "Не показал:"), ...skipped.flatMap((s) => [" ", el("span", null, s)])); list.append(p); }
  };
  let tools = null;
  if (data.ready.length + data.silent.length) body.append(tools = swapTools(data, () => { draw(); tools.recount(); }));
  draw(); body.append(list, swapWatch(data), swapAdvert(data), swapSafety());
}

document.addEventListener("lothidden", () => { if (swaps.data && swaps.recount) swaps.recount(); });
$("#swap-form").onsubmit = (e) => { e.preventDefault(); findSwaps(); };
$("#swap-halt").onclick = () => { if (swaps.job && swaps.job !== "wait") haltJob(swaps.job); swaps.run += 1; swaps.job = ""; swapBusy(false); $("#swap-body").innerHTML = ""; $("#swap-status").textContent = "Остановил."; };
$("#swap-flip").onclick = () => { // отдать можно одну вещь: остальные желания помним и вернём вторым нажатием
  const a = $("#swap-mine"), b = $("#swap-want"), mine = a.value.trim(), list = b.value.split(/[,;]/).map((x) => x.trim()).filter(Boolean);
  if (!list.length) { $("#swap-status").textContent = "Впиши, что хочешь: пока менять местами нечего."; b.focus(); return; }
  const back = swaps.rest && swaps.rest.first === mine && swaps.rest.mine === list.join(", ") ? swaps.rest.others : [];
  swaps.rest = { first: list[0], mine, others: list.slice(1) }; $("#swap-status").textContent = "";
  a.value = list[0]; b.value = [mine, ...back].filter(Boolean).join(", ");
};
$("#swap-city").onfocus = () => cityHints($("#swap-towns"), swapKeys());
document.querySelector('.tab[data-view="swap"]').addEventListener("click", loadSwap);
