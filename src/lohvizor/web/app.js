const $ = (s, r = document) => r.querySelector(s);
const el = (t, cls, text) => { const n = document.createElement(t); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; };
const rub = (v) => v == null ? "–" : cash(v); // в валюте выбранной страны, как и в «Поиске»
/* сумма хранится в рублях, а показывается и вписывается в валюте страны */
function setMoney(id, v) {
  const i = $(id), k = home.rates[home.cur] || 1, n = v / k;
  // в чужой валюте хватает трёх значащих цифр: 583 000 сум, а не 583 480
  i.dataset.rub = v; i.value = i.dataset.shown = String(k === 1 ? n : Number(n.toPrecision(3)));
}
function getMoney(id) {
  const i = $(id);
  return i.dataset.shown === i.value ? Number(i.dataset.rub) || 0 : (Number(i.value) || 0) * (home.rates[home.cur] || 1);
}
function refreshMoney(change) {
  const ids = ["#in-profit", "#in-ship"], was = ids.map((id) => $(id).dataset.rub === undefined ? Number($(id).value) || 0 : getMoney(id));
  const cur = home.cur, rate = home.rates[cur] || 1;
  change();
  const k = rate / (home.rates[home.cur] || 1), turn = (v) => Number((v * k).toPrecision(4));
  if (cur !== home.cur) { // вписанные суммы переводим вместе с ценами: 5 000 000 сум не должны стать 5 000 000 ₽
    ["#home-budget", "#home-gain", "#cat-gain"].forEach((id) => { if ($(id).value) $(id).value = turn(Number($(id).value)); });
    if (home.last) ["budget", "gain"].forEach((f) => { if (home.last[f]) home.last[f] = turn(home.last[f]); });
  }
  ids.forEach((id, n) => setMoney(id, was[n]));
  document.querySelectorAll(".cur-sign").forEach((x) => { x.textContent = curSign(); });
}
const uzs = (v, cur) => cur === "UZS" ? Math.round(v).toLocaleString(LOCALE) + " сум"
  : Math.round(v).toLocaleString(LOCALE) + " " + (cur || "");
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
const cssUrl = (v) => "url(" + JSON.stringify(String(v)) + ")";
const pct = (v) => (v * 100).toFixed(0) + "%";

const state = { dir: "olx2avito", category: null, city: 4, sources: [], routes: [], probeWait: 60000 };
const jobTimers = {};

/* последняя ошибка: её предложим отправить автору (report.js) */
const trouble = { last: "" };
function oops(why) { trouble.last = String(why || "").slice(0, 2000); document.dispatchEvent(new Event("oops")); }
const PHONE = document.documentElement.classList.contains("phone");
const OFFLINE = PHONE ? "Lot(h)vizor не отвечает. Закрой приложение и открой снова" : "Lot(h)vizor не отвечает: программа выключена или компьютер засыпал. Запусти её снова с ярлыка";
async function api(path, opts = {}) {
  let r;
  try { r = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts }); }
  catch (e) { throw new Error(tr(OFFLINE)); } // вместо непонятного «Failed to fetch»
  if (!r.ok) {
    const text = await r.text();
    let why = text; try { const d = JSON.parse(text).detail; why = typeof d === "string" ? d : (Array.isArray(d) ? d.map((x) => String(x.msg || "").replace(/^Value error, /, "")).filter(Boolean).join("; ") : "") || "что-то не так с запросом"; } catch (e) { /* не JSON */ }
    if (r.status >= 500) oops(why);
    throw new Error(why.slice(0, 200));
  }
  return r.headers.get("content-type")?.includes("json") ? r.json() : r.text();
}

/* ---------- вкладки ---------- */
document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => {
  const v = t.dataset.view; document.body.classList.toggle("pro", v === "market" || t.classList.contains("sub"));
  document.querySelectorAll(".tab").forEach((x) => { x.classList.toggle("active", x === t); if (x === t) x.setAttribute("aria-current", "page"); else x.removeAttribute("aria-current"); });
  document.querySelectorAll(".view").forEach((s) => s.classList.toggle("active", s.id === "view-" + v));
  if (v === "feed") loadFeed();
  if (v === "market") loadCats();
  if (v === "routes") loadRoutes();
  if (v === "saved") loadSaved();
  if (v === "stock") loadStock();
  if (v === "shops") loadShops();
  if (v === "markets") loadMarkets();
  if (v === "sites") loadSites();
}));

/* ---------- состояние ---------- */
async function refreshState() {
  try {
    const s = await api("/api/state");
    applyState(s);
    $("#cnt-all").textContent = s.counts.listings ?? 0;
    $("#cnt-src").textContent = s.counts.sources ?? 0;
    $("#cnt-pairs").textContent = s.counts.pairs ?? 0;
    const b = $("#avito-badge");
    b.classList.toggle("ok", s.avito.ok === true);
    b.classList.toggle("bad", s.avito.ok === false);
    const ch = s.avito.channel === "relay" || s.avito.relay?.enabled ? "· relay" : "";
    b.textContent = s.avito.ok === true ? "Avito: живой " + ch
      : s.avito.ok === false ? "Avito: блок" : "Avito: не проверен";
    b.title = s.avito.ok === true ? "канал: " + s.avito.channel + " · сбоев relay: " + (s.avito.relay?.fail ?? 0)
      : (s.avito.note || "");
  } catch (e) {
    console.warn(e);
    const b = $("#bot-badge"); // программа не отвечает: видно сразу, а не после нажатия кнопки
    if (e.message === tr(OFFLINE)) { b.textContent = tr("Lot(h)vizor не отвечает"); b.className = "badge bad"; b.title = e.message; }
  }
}

/* ---------- сделки ---------- */
const srcTitle = (key) => state.sources.find((s) => s.key === key)?.title || key;
const dirTitle = (dir) => dir.split("2").map(srcTitle).join(" → ");
function pickDir(buy, sell, keep = true) { // одна пара площадок на «Сбор» и «Сделки», помнится до следующего раза
  $("#dir-buy").value = $("#scan-buy").value = buy; $("#dir-sell").value = $("#scan-sell").value = sell;
  state.dir = buy + "2" + sell;
  $("#scan-city").hidden = ![buy, sell].includes("olx"); // список городов есть только у OLX.uz
  $("#dir-swap").disabled = !!state.sources.find((s) => s.key === buy)?.retail;
  if (keep) try { localStorage.setItem("route", JSON.stringify([buy, sell])); } catch (e) { /* хранилище закрыто */ }
}
function savedPair() {
  try {
    // «pair» прошлых версий записывался сам, поэтому OLX.uz и Avito оттуда не выбор человека
    const old = localStorage.getItem("pair"), pair = JSON.parse(localStorage.getItem("route") || (old === '["olx","avito"]' ? null : old));
    if (Array.isArray(pair) && pair.length === 2 && pair.every((k, i) => state.sources.some((s) => s.key === k && !(i && s.retail)))) return pair;
  } catch (e) { /* испорченная запись */ }
  const own = home.country && home.country !== "UZ" && state.sources.find((s) => s.country === home.country && !s.shop);
  return own ? [own.key, own.key] : ["olx", "avito"];
}
function setDir(buy, sell) {
  pickDir(buy, sell);
  loadDeals();
}
$("#dir-buy").onchange = $("#dir-sell").onchange = () => setDir($("#dir-buy").value, $("#dir-sell").value);
$("#scan-buy").onchange = $("#scan-sell").onchange = () => pickDir($("#scan-buy").value, $("#scan-sell").value);
$("#dir-swap").onclick = () => setDir($("#dir-sell").value, $("#dir-buy").value);

function card(it) {
  const t = $("#tpl-card").content.firstElementChild.cloneNode(true);
  const buy = it.buy || {}, sell = it.sell || {};
  $(".dir-tag", t).textContent = it.direction === "local" ? "рынок УЗ" : dirTitle(it.direction);
  const sc = $(".score-tag", t);
  sc.textContent = "схожесть " + pct(it.score || 0);

  const a = $(".title a", t);
  a.textContent = buy.title || sell.title || "–";
  if (/^https?:/.test(buy.url || "")) a.href = buy.url; else a.removeAttribute("href");

  $(".meta", t).textContent = [buy.city, buy.condition, buy.seller].filter(Boolean).join(" · ");

  const prices = $(".prices", t);
  const pin = el("div", "price in"); pin.innerHTML = rub(buy.price_rub) + "<small>вход · " + esc(uzs(buy.price || buy.price_rub, buy.currency)) + "</small>";
  const pout = el("div", "price out"); pout.innerHTML = rub(sell.price_rub) + "<small>выход" + " · " + esc(sell.city || "–") + "</small>";
  const pm = el("div", "price margin"); pm.innerHTML = pct(it.margin) + "<small>маржа · " + rub(it.profit_rub) + " профит</small>";
  prices.append(pin, pout, pm);

  const d = it.deal || {};
  $(".breakdown", t).textContent =
    "пошлина " + rub(d.duty_rub) + " · доставка " + rub(d.shipping_rub) +
    " · сборы " + rub(d.fees_rub) + " · резерв " + rub(d.reserve_rub) + (d.route ? " · " + d.route + (d.days ? ", " + d.days + " дн." : "") : "") +
    (it.below_local > 0.02 ? " · дешевле рынка на " + pct(it.below_local) : "");

  const foot = $(".foot", t);
  const bWork = el("button", "mini primary", "В работу");
  const STATUS = { work: "в работе", bought: "куплено", sold: "продано", dropped: "отказ" };
  if (STATUS[buy.status]) { bWork.textContent = STATUS[buy.status]; bWork.disabled = true; }
  bWork.onclick = async () => {
    bWork.disabled = true;
    try {
      await api("/api/listing/" + encodeURIComponent(buy.uid) + "/status", { method: "POST", body: JSON.stringify({ status: "work" }) });
      bWork.textContent = STATUS.work;
    } catch (e) { bWork.disabled = false; bWork.textContent = "не сохранилось, ещё раз"; }
  };
  const bOpen = el("button", "mini ghost", "Открыть");
  bOpen.onclick = () => openOut(buy.url);
  const bRef = el("button", "mini ghost", "Похожие");
  bRef.onclick = () => showComparables(buy.uid, t);
  foot.append(bWork, bOpen, bRef);

  const th = $(".thumb", t);
  if ((buy.images || [])[0]) th.style.backgroundImage = cssUrl(buy.images[0]);
  return t;
}

async function showComparables(uid, host) {
  const shut = () => { const old = host.nextElementSibling, was = !!old?.classList.contains("comp"); if (was) old.remove(); return was; };
  if (shut()) return; // второе нажатие закрывает
  const d = await api("/api/listing/" + encodeURIComponent(uid));
  shut();
  const box = el("div", "card comp");
  const inside = el("div", "card-main");
  inside.append(el("h3", "title", "Похожие (" + d.comparables.length + ") на других площадках"));
  if ((d.history || []).length > 1) inside.append(el("div", "meta", "Цена менялась: " + d.history.map((h) =>
    uzs(h.price, h.currency) + " (" + new Date(h.ts * 1000).toLocaleDateString(LOCALE) + ")").join(" → ")));
  const f = d.seller_facts;
  if (f && f.count) {
    const facts = [many(f.count, "объявление", "объявления", "объявлений"),
      many(f.towns, "город", "города", "городов"), many(f.sites, "площадка", "площадки", "площадок")];
    if (f.same_photo) facts.push("фото повторяется ещё в " + f.same_photo);
    if (f.since) facts.push("в базе с " + new Date(f.since * 1000).toLocaleDateString(LOCALE));
    inside.append(el("div", "meta", "Продавец: " + facts.join(" · ")));
    if (f.dealer) inside.append(el("div", "meta warn", "Похоже на перекупщика: столько разного в стольких городах. Торгуйся смелее и сверяй фото."));
  }
  if (!d.comparables.length) inside.append(el("div", "meta", "в базе похожих нет, сначала найди товар во вкладке «Поиск»"));
  d.comparables.forEach((c) => {
    const line = el("div", "meta");
    line.textContent = srcTitle(c.source) + ": " + c.title + ", " + rub(c.price_rub) + (c.city ? " · " + c.city : "");
    inside.append(line);
  });
  box.append(inside);
  host.after(box);
}

/* одна и та же площадка с обеих сторон: перепродажа внутри неё, по уже собранным объявлениям */
async function loadLocalDeals(key, box) {
  const d = await api("/api/flips?" + new URLSearchParams({ source: key, q: $("#in-q")?.value.trim() || "" }));
  if (state.dir !== key + "2" + key) return; // пока считалось, выбрали другую пару
  const least = (Number($("#in-margin").value) || 0) / 100, gain = getMoney("#in-profit");
  const pass = d.flips.filter((x) => { const deal = net(x.deal); return deal.margin >= least && deal.profit_rub >= gain; });
  box.innerHTML = "";
  if (pass.length) live(box, ["shipping", "fees", "reserve"], () => [flipBlock([{ ...d, flips: pass }])]);
  if ((d.repairs || []).length) box.append(repairBlock([d]));
  if (pass.length) return;
  box.append(el("div", "empty", d.flips.length ? "Нашлось " + many(d.flips.length, "объявление", "объявления", "объявлений") + " дешевле рынка, но они не проходят пороги. Снизь маржу или профит."
    : d.count ? "Дешевле рынка ничего нет. Впиши товар выше, и я соберу свежие объявления." : "Объявлений с этой площадки ещё нет. Впиши товар выше, и я их соберу."));
}
async function loadDeals() {
  const box = $("#deals"), [buy, sell] = savedPair(), same = buy === sell && state.dir === buy + "2" + sell;
  $("#btn-csv").hidden = same;
  if (same) {
    box.innerHTML = '<div class="empty">считаю…</div>'; $("#marketline").innerHTML = "";
    try { await loadLocalDeals(buy, box); } catch (e) { box.innerHTML = '<div class="empty">' + esc(e.message) + "</div>"; }
    return;
  }
  box.innerHTML = '<div class="empty">считаю…</div>';
  const p = new URLSearchParams({
    direction: state.dir, min_margin: ($("#in-margin").value || 30) / 100,
    min_profit: getMoney("#in-profit"), limit: 60,
  });
  if (state.category) p.set("category", state.category);
  const q = $("#in-q")?.value.trim(); if (q) p.set("q", q);
  try {
    const d = await api("/api/analysis?" + p);
    const m = $("#marketline");
    m.innerHTML = "";
    const add = (k, v) => { const s = el("span"); s.innerHTML = k + " <b>" + v + "</b>"; m.append(s); };
    add("рынок:", d.market.count + " объявл.");
    if (d.median_local) add("медиана местная:", rub(d.median_local));
    add("проверено:", d.checked); add("проходит пороги:", d.passed);
    add("живых пар:", d.live);
    add("макс. маржа:", pct(d.best_margin)); add("суммарный профит:", rub(d.total_profit));
    box.innerHTML = "";
    if (!d.items.length) { box.innerHTML = '<div class="empty">нет связок под пороги: снизь маржу или профит, смени раздел/запрос</div>'; return; }
    d.items.forEach((it) => box.append(card(it)));
  } catch (e) { box.innerHTML = '<div class="empty">' + esc(e.message) + "</div>"; }
}

/* новый товар сначала собираем с площадок, прежний просто пересчитываем */
let dealGot = "", dealBusy = false;
$("#deal-form").onsubmit = async (e) => {
  e.preventDefault();
  const q = $("#deal-q").value.trim(), pair = [...new Set([$("#dir-buy").value, $("#dir-sell").value])], want = q + "|" + pair, note = $("#deal-status");
  if (dealBusy) return;
  $("#in-q").value = q; note.textContent = "";
  if (q.length === 1) { note.textContent = "Напиши товар подробнее"; return; }
  if (q && want !== dealGot) {
    dealBusy = true; $("#btn-analyze").disabled = true; note.classList.add("busy"); note.textContent = "Собираю объявления, это займёт до минуты…"; $("#deals").innerHTML = "";
    try {
      const jid = (await api("/api/scan", { method: "POST", body: JSON.stringify({ query: q, sources: pair, city_id: state.city, pages: 5, whole: true }) })).job;
      const j = await watchJob(jid, (x) => { if (x.log.length) note.textContent = tr(x.log.slice(-1)[0]); });
      const got = j.result.sources, silent = pair.filter((k) => got[k].error && !got[k].found).map(srcTitle);
      note.textContent = silent.length ? "Не ответили: " + silent.join(", ") + ". Показываю собранное раньше." : "";
      if (!silent.length) dealGot = want;
    } catch (err) { note.textContent = "Не получилось: " + err.message; }
    note.classList.remove("busy"); dealBusy = false; $("#btn-analyze").disabled = false; refreshState();
  }
  loadDeals();
};
$("#btn-csv").onclick = () => {
  const p = new URLSearchParams({ direction: state.dir, min_margin: ($("#in-margin").value || 30) / 100, min_profit: getMoney("#in-profit") });
  if (state.category) p.set("category", state.category);
  const q = $("#in-q")?.value.trim(); if (q) p.set("q", q);
  openOut(location.origin + "/api/export.csv?" + p);
};

/* ---------- разделы ---------- */
const catSource = () => $("#cat-source").value;
function catNote(at) { $("#cats-note").textContent = at ? "разделы от " + new Date(at * 1000).toLocaleString(LOCALE) : ""; }
const hasCats = (key) => /^olx/.test(key); // разделы одним списком отдают только сайты OLX
function fillCatSources() {
  const sel = $("#cat-source"), olx = state.sources.filter((s) => !s.retail).sort((a, b) => hasCats(b.key) - hasCats(a.key));
  sel.replaceChildren(...olx.map((s) => { const o = el("option", null, s.title); o.value = s.key; return o; }));
  const mine = olx.find((s) => s.key === saved("catSource")) || olx.find((s) => s.country === home.country) || olx[0];
  if (mine) sel.value = mine.key;
  ownFirst();
}
$("#cat-source").onchange = () => {
  saved("catSource", catSource()); $("#cat-city").value = "";
  catPick = home.redrawCat = catShown = null; $("#cat-panel").innerHTML = '<p class="muted">' + tr("Выбери раздел слева или напиши, что искать.") + "</p>";
  loadCats();
};
$("#cat-city").onfocus = () => cityHints($("#cat-cities"), [catSource()]);
/* сменили город: прежние находки не из него. Собранное пересчитываем сразу, а новый скан только по кнопке */
$("#cat-city").onchange = () => {
  if (!catShown || catShown.city === $("#cat-city").value.trim()) return;
  if (catShown.known) openKnown(); else catReady("Город изменился. Нажми «Сканировать», и я соберу объявления заново.");
};
$("#cat-city").onkeydown = (e) => { if (e.key === "Enter") (catShown?.known ? openKnown : openCat)(); };
$("#cat-gain").onchange = () => { saved("catGainRub", catLeast() || ""); home.redrawCat?.(); };
const catLeast = () => inRub(Number($("#cat-gain").value) || 0);

async function loadCats() {
  if (!$("#cat-gain").value && saved("catGainRub")) $("#cat-gain").value = Number((saved("catGainRub") / (home.rates[home.cur] || 1)).toPrecision(4));
  if (!$("#cat-source").options.length) fillCatSources();
  const box = $("#cats"), key = catSource();
  if (!key) return;
  $("#btn-refresh-cats").hidden = !hasCats(key);
  if (!hasCats(key)) { catNote(0); box.replaceChildren(el("p", "muted cats-wait", "Списка разделов у этой площадки нет. Напиши, что искать, и нажми «Сканировать».")); return; }
  let d = await api("/api/sections?source=" + key).catch(() => ({ at: 0, tree: [] }));
  if (key !== catSource()) return; // пока грузилось, выбрали другую площадку: её список не затираем
  if (!d.tree.length) { // первый раз список берётся сам: это один запрос
    box.innerHTML = '<p class="muted cats-wait">загружаю разделы…</p>';
    if (!await refreshCats(key)) return;
    d = await api("/api/sections?source=" + key);
  }
  if (key !== catSource()) return;
  catNote(d.at);
  box.innerHTML = "";
  d.tree.forEach((c) => {
    const g = el("details", "cat-group");
    g.append(el("summary", "cat", c.name));
    [{ ...c, name: "Весь раздел" }, ...c.children].forEach((s) => {
      const b = el("button", "cat sub", s.name);
      b.onclick = () => {
        box.querySelectorAll(".cat").forEach((x) => x.classList.remove("on"));
        b.classList.add("on");
        catPick = { id: s.id, name: s.id === c.id ? c.name : s.name }; catReady("Если нужен один город, впиши его выше. Потом нажми «Сканировать».");
      };
      g.append(b);
    });
    box.append(g);
  });
}
async function refreshCats(key) {
  const note = $("#cats-note"); note.textContent = "загружаю разделы…";
  try { await watchJob((await api("/api/sections/refresh?source=" + key, { method: "POST" })).job, () => {}); return true; }
  catch (e) {
    if (key !== catSource()) return false;
    note.textContent = "Не получилось: " + e.message;
    if (!$("#cats .cat")) $("#cats").innerHTML = '<p class="muted cats-wait">Разделы не загрузились. Нажми «Обновить разделы».</p>';
    return false;
  }
}
$("#btn-refresh-cats").onclick = async () => { if (await refreshCats(catSource())) loadCats(); };

let catShown = null; // что показано справа: с каким городом и из собранного ли раньше
let catRun = 0, catPick = null; // выбранный раздел: повторный скан с другим уточнением идёт по нему же
$("#btn-cat").onclick = () => openCat(catSource());
/* без нового похода на сайт: что выгодного лежит в уже собранных объявлениях площадки */
$("#btn-known").onclick = () => openKnown();
async function openKnown() {
  home.redrawCat = null;
  const city = $("#cat-city").value.trim();
  catShown = { city, known: true };
  catBusy(false);
  const box = $("#cat-panel"), run = ++catRun, title = el("h2", null, "Из уже собранного: " + [srcTitle(catSource()), city].filter(Boolean).join(", "));
  box.replaceChildren(title, el("p", "muted", "считаю…"));
  try {
    const d = await api("/api/flips?" + new URLSearchParams({ source: catSource(), q: $("#cat-q").value.trim(), city }));
    if (run !== catRun) return; // пока считалось, нажали другое
    home.redrawCat = () => {
      box.replaceChildren(title);
      const worth = d.flips.filter((x) => net(x.deal).profit_rub >= catLeast());
      if (worth.length) live(box, ["shipping", "fees", "reserve"], () => [flipBlock([{ ...d, flips: worth }])]);
      else box.append(el("p", null, d.count ? "Дешевле рынка ничего нет. Впиши товар выше, и я соберу свежие объявления." : city ? "Объявлений нет. Попробуй другой город или раздел." : "Объявлений с этой площадки ещё нет. Впиши товар выше, и я их соберу."));
      if ((d.repairs || []).length) box.append(repairBlock([d]));
    };
    home.redrawCat();
  } catch (e) { if (run === catRun) box.replaceChildren(title, el("p", "note", "Не получилось: " + e.message)); }
}
$("#cat-q").onkeydown = (e) => { if (e.key === "Enter") openCat(catSource()); };
const catName = () => [catPick?.name, $("#cat-q").value.trim()].filter(Boolean).join(": ");
function catReady(hint) { // раздел выбран, но сканируем только по кнопке: сперва дай вписать город
  catBusy(false); catRun++; home.redrawCat = catShown = null;
  $("#cat-panel").replaceChildren(el("h2", null, catName()), el("p", "muted", hint));
}
let catJob = "";
function catBusy(on) { if (catJob) haltJob(catJob); catJob = ""; $("#btn-cat").hidden = on; $("#btn-cat-halt").hidden = !on; } // прежний скан больше не нужен
$("#btn-cat-halt").onclick = () => { catBusy(false); catReady("Остановил. Нажми «Сканировать», чтобы начать заново."); };
async function openCat(key = catSource()) {
  home.redrawCat = catShown = null;
  const q = $("#cat-q").value.trim(), id = catPick?.id || null, name = catName();
  if (!name) { $("#cat-panel").replaceChildren(el("p", "note", "Выбери раздел или напиши, что искать.")); return; }
  const city = $("#cat-city").value.trim();
  catShown = { city };
  const box = $("#cat-panel"), run = ++catRun, title = el("h2", null, name + (city ? ", " + city : "")), line = el("p", "muted", "собираю объявления…");
  catBusy(true);
  box.replaceChildren(title, line);
  let d;
  try {
    const jid = (await api("/api/section", { method: "POST", body: JSON.stringify({
      source: key, category_id: id, q, city, pages: Math.min(10, Math.max(1, Number($("#in-pages").value) || 5)) }) })).job;
    if (run !== catRun) { haltJob(jid); return; } // остановили или открыли другое раньше, чем программа ответила
    catJob = jid;
    d = (await watchJob(jid, (j) => { if (run === catRun && j.log.length) line.textContent = j.log.slice(-1)[0]; })).result;
  } catch (e) { if (run === catRun) { catBusy(false); line.textContent = "Не получилось: " + e.message; } return; }
  if (run !== catRun) return; // уже открыли другой раздел
  catBusy(false);
  if (!d.count) { line.textContent = "Объявлений нет. Попробуй другой город или раздел."; return; }
  saved("catGainRub", catLeast() || "");
  home.redrawCat = () => {
    const least = catLeast();
    box.replaceChildren(title, line);
    line.textContent = "Собрал " + many(d.count, "объявление", "объявления", "объявлений") + ".";
    const worth = d.flips.filter((x) => net(x.deal).profit_rub >= least);
    if (worth.length < d.flips.length) line.textContent += " " + tr("Скрыл находок с меньшей прибылью: {}.".replace("{}", d.flips.length - worth.length));
    if (worth.length) live(box, ["shipping", "fees", "reserve"], () => [flipBlock([{ ...d, flips: worth }])]);
    else if (!d.flips.length) box.append(el("p", null, d.models > 5 ? "Дешевле рынка сейчас ничего нет. Возьми больше страниц или повтори позже: собранные цены запоминаются, и каждый скан точнее прошлого."
      : "Прибыль здесь не посчитать: в названиях почти нет моделей. Уточни, что искать, например «клавиатура»."));
    if ((d.repairs || []).length) box.append(repairBlock([d]));
    const grid = el("div", "lots cards"); d.items.forEach((x) => grid.append(lotCard(x)));
    box.append(el("h2", null, d.fresh === false ? "Самые новые из найденных" : "Свежие объявления"), viewSwitch(), grid);
  };
  home.redrawCat();
}

/* ---------- поиск ---------- */
$("#btn-scan").onclick = async () => {
  const q = $("#in-q").value.trim();
  if (!q) { $("#scan-log").textContent = "впиши запрос"; return; }
  const log = $("#scan-log"); log.textContent = "";
  const pair = [...new Set([$("#scan-buy").value, $("#scan-sell").value])]; // одна площадка: перепродажа внутри неё
  let j;
  try {
    const jid = (await api("/api/scan", { method: "POST", body: JSON.stringify({
      query: q, sources: pair, city_id: Number($("#in-city-q").value), pages: Number($("#in-pages-q").value),
    }) })).job;
    j = await watchJob(jid, (st) => { log.textContent = st.log.map(tr).join("\n"); log.scrollTop = log.scrollHeight; });
  } catch (e) { log.textContent += (log.textContent ? "\n" : "") + "ОШИБКА: " + e.message; return; }
  log.textContent = j.log.map(tr).join("\n");
  state.category = null; $("#deal-q").value = q;
  document.querySelector('.tab[data-view="deals"]').click();
  loadDeals();
  refreshState();
};

/* ---------- объявления ---------- */
let feedRun = 0;
async function loadFeed() {
  const box = $("#feed"), run = ++feedRun;
  box.innerHTML = '<div class="empty">загружаю…</div>';
  const mine = state.sources.filter((s) => s.country === home.country).map((s) => s.key).join(","), pick = $("#in-feed-src").value;
  const p = new URLSearchParams({ q: $("#in-feed-q").value.trim(), sort: $("#in-sort").value, source: pick === "mine" ? mine : pick, limit: 60 });
  if (state.category) p.set("category", state.category);
  const rows = await api("/api/listings?" + p);
  if (run !== feedRun) return; // пока грузилось, спросили другое
  box.innerHTML = "";
  if (!rows.length) { box.innerHTML = '<div class="empty">' + tr(p.get("q") ? "Среди собранного такого нет. Напиши короче или найди это в «Поиске»." : "С этих площадок ещё ничего не собрано.") + "</div>"; return; }
  rows.forEach((r) => {
    const t = $("#tpl-card").content.firstElementChild.cloneNode(true);
    $(".dir-tag", t).textContent = srcTitle(r.source);
    $(".score-tag", t).textContent = r.currency || "";
    const a = $(".title a", t); a.textContent = r.title; if (/^https?:/.test(r.url || "")) a.href = r.url; // не javascript:
    $(".meta", t).textContent = [r.city, { new: "новое", used: "б/у" }[r.cond], r.seller].filter(Boolean).join(" · ");
    const pin = el("div", "price in");
    pin.innerHTML = (r.currency === shownCur() ? esc(plain(r.price, r.currency)) : rub(r.price_rub)) + (r.currency === shownCur() ? "" : "<small>" + esc(uzs(r.price, r.currency)) + "</small>");
    $(".prices", t).append(pin);
    const foot = $(".foot", t);
    const b = el("button", "mini ghost", "Открыть"); b.onclick = () => openOut(r.url);
    const s = el("button", "mini ghost", "Похожие"); s.onclick = () => showComparables(r.uid, t);
    foot.append(b, s);
    if ((r.images || [])[0]) $(".thumb", t).style.backgroundImage = cssUrl(r.images[0]);
    box.append(t);
  });
}
$("#btn-feed").onclick = loadFeed;
$("#in-feed-src").onchange = $("#in-sort").onchange = loadFeed;
["feed", "routes", "sites"].forEach((v) => {
  $("#btn-open-" + v).onclick = () => { $("#drawer").classList.remove("open"); document.querySelector('.tab[data-view="' + v + '"]').click(); scrollTo(0, 0); };
});

/* ---------- задания ---------- */
function watchJob(jid, onTick) {
  return new Promise((res, rej) => {
    const tick = async () => {
      try {
        const j = await api("/api/job/" + jid);
        onTick && onTick(j);
        if (j.state === "running") jobTimers[jid] = setTimeout(tick, 900);
        else { delete jobTimers[jid]; j.state === "error" ? (oops(j.error), rej(new Error(j.error))) : res(j); }
      } catch (e) { rej(e); }
    };
    tick();
  });
}

/* ---------- настройки ---------- */
const percent = (v) => +((v ?? 0) * 100).toFixed(4); // 0.07 * 100 в браузере это 7.000000000000001
async function openSettings() {
  const s = await api("/api/settings");
  const e = state.econ = s.econ || {}, d = e.duty || {};
  $("#in-proxies").value = (s.proxies || []).join("\n");
  setMoney("#in-ship", e.shipping_rub ?? 0);
  $("#in-fees").value = percent(e.fees_pct);
  $("#in-res").value = percent(e.reserve_pct);
  $("#in-lim-rf").value = d.rf?.free_limit_eur ?? 0;
  $("#in-rate-rf").value = percent(d.rf?.rate);
  $("#in-lim-uz").value = d.uz?.free_limit_usd ?? 0;
  $("#in-rate-uz").value = percent(d.uz?.rate);
  $("#in-score").value = (s.match || {}).min_score ?? 0.55;
  const w = (s.match || {}).price_window || [0.45, 3.2];
  $("#in-win-lo").value = w[0]; $("#in-win-hi").value = w[1];
  $("#drawer").classList.add("open");
}
/* своя цифра, вписанная здесь, важнее среднего; нетронутые поля остаются средними */
function autoCosts() {
  const e = state.econ || {}, d = e.duty || {};
  if (!Array.isArray(e.auto)) return {};
  const now = (id) => Number($(id).value) || 0, same = (a, b) => Math.abs(a - (b || 0)) < 1e-6;
  const kept = { shipping: same(getMoney("#in-ship"), e.shipping_rub), fees: same(now("#in-fees") / 100, e.fees_pct), reserve: same(now("#in-res") / 100, e.reserve_pct),
    duty: same(now("#in-lim-rf"), d.rf?.free_limit_eur) && same(now("#in-rate-rf") / 100, d.rf?.rate) && same(now("#in-lim-uz"), d.uz?.free_limit_usd) && same(now("#in-rate-uz") / 100, d.uz?.rate) };
  return { auto: e.auto.filter((k) => kept[k] !== false) };
}

$("#btn-settings").onclick = openSettings;
$("#btn-close-drawer").onclick = () => $("#drawer").classList.remove("open");
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#drawer").classList.remove("open"); });

const SETTING_FIELDS = ["#in-ship", "#in-fees", "#in-res", "#in-lim-rf", "#in-rate-rf", "#in-lim-uz", "#in-rate-uz", "#in-score", "#in-win-lo", "#in-win-hi"];
$("#btn-save").onclick = async () => {
  // текст вместо числа браузер отдаёт как пустое поле: нулём его не считаем
  const wrong = SETTING_FIELDS.map((id) => $(id)).find((i) => i.value.trim() === "" || !Number.isFinite(Number(i.value)));
  if (wrong) { $("#save-note").textContent = "Не сохранилось, впиши число: " + tr(wrong.closest(".fld").querySelector("span").textContent); wrong.focus(); return; }
  const body = {
    proxies: $("#in-proxies").value.split("\n").map((x) => x.trim()).filter(Boolean),
    econ: {
      ...autoCosts(),
      shipping_rub: getMoney("#in-ship"),
      fees_pct: (Number($("#in-fees").value) || 0) / 100,
      reserve_pct: (Number($("#in-res").value) || 0) / 100,
      duty: {
        rf: { free_limit_eur: Number($("#in-lim-rf").value) || 0, rate: (Number($("#in-rate-rf").value) || 0) / 100 },
        uz: { free_limit_usd: Number($("#in-lim-uz").value) || 0, rate: (Number($("#in-rate-uz").value) || 0) / 100 },
      },
    },
    match: { min_score: Number($("#in-score").value),
      price_window: [Number($("#in-win-lo").value), Number($("#in-win-hi").value)] },
  };
  try { await api("/api/settings", { method: "POST", body: JSON.stringify(body) }); }
  catch (e) { $("#save-note").textContent = "Не сохранилось: " + e.message; return; }
  $("#save-note").textContent = "сохранено"; costs.loaded = false; // расходы на главной возьмутся заново
  refreshState();
};

$("#btn-probe").onclick = async () => {
  const note = $("#probe-note"), b = $("#btn-probe"); let timer;
  b.disabled = true; note.textContent = "пробую, это займёт до минуты…";
  try {
    const late = new Promise((_, no) => { timer = setTimeout(() => no(new Error(tr("нет ответа, попробуй позже"))), state.probeWait); });
    const r = await Promise.race([api("/api/probe/avito", { method: "POST" }), late]);
    note.textContent = r.ok ? "Avito отвечает, объявлений: " + r.items.length : "Avito: " + r.error;
  } catch (e) { note.textContent = "Avito: " + e.message; }
  clearTimeout(timer); b.disabled = false;
  refreshState();
};

/* ---------- площадки и сравнение ---------- */

async function loadSources() {
  state.sources = await api("/api/sources");
  state.sources.forEach((s) => {
    // в сетевой магазин свою вещь не продать
    ["#dir-buy", "#scan-buy", "#in-feed-src", "#pair-buy", ...(s.retail ? [] : ["#dir-sell", "#scan-sell", "#pair-sell"])].forEach((q) => { const o = el("option", null, s.title); o.value = s.key; $(q).append(o); });
  });
  pickDir(...savedPair(), false);
}

function table(head, rows) {
  const wrap = el("div", "tablewrap"), t = el("table"), h = el("tr");
  head.forEach((x) => h.append(el("th", null, x)));
  t.append(h);
  rows.forEach((cells) => {
    const tr = el("tr");
    cells.forEach((c) => { const td = el("td", c?.cls || null); td.append(c?.node || String(c?.text ?? c)); if (c?.span) td.colSpan = c.span; tr.append(td); });
    t.append(tr);
  });
  wrap.append(t);
  return wrap;
}

/* ---------- маршруты ---------- */
const ROUTE_FIELDS = [["fixed", "За посылку"], ["per_kg", "За кг"], ["percent", "% от цены", 100], ["min", "Минимум"],
  ["weight_kg", "Вес по умолчанию, кг"], ["days", "Дней в пути"], ["duty_limit", "Без пошлины до"], ["duty_rate", "Пошлина, %", 100]];
const CURRENCIES = () => Object.keys(home.rates);

function placeSelect(value) {
  const s = el("select"), add = (v, t) => { const o = el("option", null, t); o.value = v; s.append(o); };
  add("*", "любая площадка");
  [...new Set(state.sources.map((x) => x.country))].forEach((c) => add(c, countryName(c)));
  state.sources.forEach((x) => add(x.key, "только " + x.title));
  s.value = value; return s;
}
function currencySelect(value) {
  const s = el("select"); CURRENCIES().forEach((c) => s.append(el("option", null, c))); s.value = value; return s;
}
function routeCard(r) {
  const c = el("article", "card"), g = el("div", "card-main route"); c.append(g);
  const more = el("details", "more"), mg = el("div", "route"); more.append(el("summary", null, "Пошлина, срок и другое"), mg);
  const put = (name, title, input, cls, to = g) => { const l = el("label", "fld " + (cls || "")); input.dataset.f = name; l.append(el("span", null, title), input); to.append(l); };
  const name = el("input"); name.value = r.name || ""; name.placeholder = "Карго Азиз"; name.maxLength = 60;
  put("name", "Кто возит", name, "wide");
  put("from", "Откуда", placeSelect(r.from || "UZ")); put("to", "Куда", placeSelect(r.to || "RU"));
  put("currency", "В какой валюте", currencySelect(r.currency || "RUB"));
  ROUTE_FIELDS.forEach(([f, title, k]) => { const i = el("input"); i.type = "number"; i.min = 0; i.step = "any"; i.value = +((r[f] || 0) * (k || 1)).toFixed(4); put(f, title, i, "", f === "fixed" || f === "per_kg" ? g : mg); });
  put("duty_currency", "Валюта лимита", currencySelect(r.duty_currency || "EUR"), "", mg);
  const on = el("label", "check"), box = el("input"); box.type = "checkbox"; box.checked = r.enabled !== false; box.dataset.f = "enabled"; on.append(box, "учитывать"); mg.append(on); g.append(more);
  const del = el("button", "mini ghost", "Удалить"); del.onclick = () => { c.remove(); $("#route-note").textContent = "не сохранено"; }; g.append(del);
  return c;
}
async function loadRoutes() {
  const box = $("#routes");
  if (box.childElementCount) return; // не затираем несохранённое
  const s = await api("/api/settings");
  (s.routes || []).forEach((r) => box.append(routeCard(r)));
}
$("#route-add").onclick = () => { $("#routes").append(routeCard({})); $("#routes").lastChild.querySelector("input").focus(); };
$("#route-save").onclick = async () => {
  const note = $("#route-note");
  const routes = [...document.querySelectorAll("#routes .card")].map((c) => {
    const v = (f) => c.querySelector('[data-f="' + f + '"]');
    const r = { name: v("name").value.trim(), from: v("from").value, to: v("to").value, currency: v("currency").value,
      duty_currency: v("duty_currency").value, enabled: v("enabled").checked };
    ROUTE_FIELDS.forEach(([f, , k]) => { r[f] = (Number(v(f).value) || 0) / (k || 1); });
    r.days = Math.round(r.days);
    return r;
  });
  if (routes.some((r) => !r.name)) { note.textContent = "впиши, кто возит, в каждом маршруте"; return; }
  try { await api("/api/settings", { method: "POST", body: JSON.stringify({ routes }) }); note.textContent = "сохранено"; }
  catch (e) { note.textContent = "не сохранилось: " + e.message; }
};

/* ---------- города ---------- */
const CITIES = [[4, "Ташкент"], [161, "Самарканд"], [104, "Бухара"], [94, "Андижан"], [187, "Фергана"], [189, "Коканд"],
  [114, "Джизак"], [153, "Наманган"], [147, "Навои"], [132, "Карши"], [172, "Термез"], [182, "Гулистан"], [121, "Нукус"], [195, "Ургенч"]];
function fillCities() {
  document.querySelectorAll("#in-city-q").forEach((sel) => {
    sel.innerHTML = "";
    CITIES.forEach(([id, name]) => { const o = el("option", null, name); o.value = id; sel.append(o); });
    sel.value = String(state.city);
    sel.onchange = () => { state.city = Number(sel.value); };
  });
}

/* ---------- старт ---------- */
fillCities();
refreshState();
const stateTimer = setInterval(refreshState, 15000);

/* шапка бывает в одну и в две строки: вкладки прилипают ровно под ней */
function stick() {
  const top = $(".top").offsetHeight, root = document.documentElement.style;
  root.setProperty("--head", top + "px"); root.setProperty("--tabs", top + $(".tabs").offsetHeight + "px");
}
if (window.ResizeObserver) { const seen = new ResizeObserver(stick); seen.observe($(".top")); seen.observe($(".tabs")); }

$("#mammoth").dataset.look = 4;
/* мамонт смотрит за курсором */
document.addEventListener("pointermove", (e) => {
  document.querySelectorAll(".mammoth").forEach((who) => {
    const r = who.getBoundingClientRect(), dx = e.clientX - r.left - r.width / 2, dy = e.clientY - r.top - r.height / 2, far = Math.hypot(dx, dy) || 1;
    if (r.width) $(".pupil", who).style.transform = "translate(" + (dx / far * who.dataset.look).toFixed(1) + "px," + (dy / far * who.dataset.look).toFixed(1) + "px)";
  });
}, { passive: true });
