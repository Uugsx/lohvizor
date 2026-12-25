/* Простой экран: поиск, сохранённое, слежение. Опытный режим живёт в app.js. */
const HERE = { "Asia/Tashkent": "UZ", "Asia/Samarkand": "UZ", "Asia/Bishkek": "KG", "Asia/Yerevan": "AM", "Asia/Dushanbe": "TJ",
  "Europe/Kiev": "UA", "Europe/Kyiv": "UA", "Europe/Warsaw": "PL", "Europe/Bucharest": "RO", "Europe/Sofia": "BG",
  "Europe/Lisbon": "PT", "Atlantic/Madeira": "PT", "Atlantic/Azores": "PT", "Europe/Berlin": "DE", "Europe/Busingen": "DE" };
["Almaty", "Qyzylorda", "Qostanay", "Aqtobe", "Aqtau", "Atyrau", "Oral"].forEach((c) => { HERE["Asia/" + c] = "KZ"; });
["Europe/Moscow", "Europe/Kaliningrad", "Europe/Samara", "Europe/Saratov", "Europe/Ulyanovsk", "Europe/Volgograd", "Europe/Astrakhan",
  "Europe/Kirov", "Asia/Yekaterinburg", "Asia/Omsk", "Asia/Novosibirsk", "Asia/Barnaul", "Asia/Tomsk", "Asia/Novokuznetsk",
  "Asia/Krasnoyarsk", "Asia/Irkutsk", "Asia/Chita", "Asia/Yakutsk", "Asia/Vladivostok", "Asia/Magadan", "Asia/Sakhalin",
  "Asia/Kamchatka", "Asia/Khandyga", "Asia/Ust-Nera", "Asia/Srednekolymsk", "Asia/Anadyr"].forEach((z) => { HERE[z] = "RU"; });
const zones = (code, area, names) => names.split(" ").forEach((n) => { HERE[area + "/" + n] = code; });
zones("US", "America", "New_York Chicago Denver Los_Angeles Phoenix Anchorage Detroit Boise Juneau Indiana/Indianapolis Kentucky/Louisville"); HERE["Pacific/Honolulu"] = "US";
zones("CA", "America", "Toronto Vancouver Edmonton Winnipeg Halifax St_Johns Regina Montreal Moncton Whitehorse"); HERE["America/Havana"] = "CU";
Object.entries({ London: "GB", Dublin: "IE", Paris: "FR", Amsterdam: "NL", Brussels: "BE", Vienna: "AT", Stockholm: "SE", Oslo: "NO", Copenhagen: "DK", Helsinki: "FI",
  Budapest: "HU", Zagreb: "HR", Ljubljana: "SI", Athens: "GR", Rome: "IT", Madrid: "ES", Vilnius: "LT", Prague: "CZ", Bratislava: "SK" }).forEach(([k, v]) => { HERE["Europe/" + k] = v; });
Object.entries({ Tbilisi: "GE", Riyadh: "SA", Ho_Chi_Minh: "VN", Saigon: "VN", Kuala_Lumpur: "MY", Kuching: "MY", Tokyo: "JP" }).forEach(([k, v]) => { HERE["Asia/" + k] = v; });
Object.assign(HERE, { "Africa/Casablanca": "MA", "Africa/Tunis": "TN", "Atlantic/Canary": "ES" });
const NEAR = { US: ["CA", "GB", "JP"], CA: ["US"], CU: ["US"], GB: ["IE", "FR", "DE"], IE: ["GB", "FR"], FR: ["BE", "DE", "IT", "ES"], NL: ["BE", "DE"], BE: ["NL", "FR", "DE"], AT: ["DE", "HU", "SI"],
  SE: ["NO", "DK", "FI"], NO: ["SE", "DK"], DK: ["SE", "NO", "DE"], FI: ["SE", "LT"], HU: ["AT", "SK", "HR"], HR: ["SI", "HU", "AT"], SI: ["HR", "AT", "IT"], GR: ["BG", "IT"], IT: ["FR", "AT", "SI"],
  ES: ["PT", "FR"], LT: ["PL", "FI"], CZ: ["SK", "PL", "DE"], SK: ["CZ", "HU", "PL"], GE: ["AM", "RU"], SA: ["US", "GB"], MA: ["FR", "ES"], TN: ["FR", "IT"], VN: ["JP", "MY"], MY: ["VN", "JP"], JP: ["US", "VN"],
   UZ: ["KZ", "KG", "TJ", "RU"], RU: ["KZ", "UZ", "KG", "AM"], KZ: ["RU", "UZ", "KG"], KG: ["KZ", "UZ", "RU"], TJ: ["UZ", "KG", "RU"],
  AM: ["RU"], UA: ["PL", "RO"], PL: ["DE", "UA"], DE: ["PL"], RO: ["BG", "DE"], BG: ["RO", "DE"], PT: ["DE"] };
const SIGN = { RUB: "₽", UZS: "сум", KZT: "₸", UAH: "грн", PLN: "zł", RON: "lei", EUR: "€", KGS: "сом", AMD: "֏", TJS: "сомони", USD: "$", TRY: "₺", GBP: "£", JPY: "¥" };
const CUR_SIGN = new Proxy(SIGN, { get: (map, c) => (LANG === "en" && /[а-я]/.test(map[c] || "") ? c : map[c] || c) });
/* валюта показа без курса: суммы остаются рублями, и подписаны они тоже должны быть рублями */
const shownCur = () => (home.rates[home.cur] ? home.cur : "RUB");
const curSign = () => CUR_SIGN[shownCur()] || shownCur();
const home = { country: "", cur: "RUB", rates: {}, bot: {}, pref: "", mode: "buy", sort: "profit", order: "cheap", link: "", filter: null, touched: false, busy: false, last: null, run: 0 };

const src = (key) => state.sources.find((s) => s.key === key) || { title: key, country: "", currency: "" };
const place = (key) => countryName(src(key).country);
const plain = (v, cur) => (Math.round(v).toLocaleString(LOCALE) + " " + (CUR_SIGN[cur] || cur)).replace(/ /g, "\u00a0");
/* рубли из расчётов -> валюта пользователя, до трёх значащих цифр хвост не нужен */
function roundSum(v, cur = home.cur) {
  const rate = home.rates[cur];
  if (!rate) return Math.round(v);
  const x = v / rate, step = Math.pow(10, Math.max(0, Math.floor(Math.log10(Math.abs(x) || 1)) - 2));
  return Math.round(x / step) * step;
}
const cash = (v) => (v == null ? "?" : plain(roundSum(v), shownCur()));
const many = (n, one, few, lots) => { const a = n % 100, b = n % 10; return n + " " + (a > 10 && a < 20 ? lots : b === 1 ? one : b > 1 && b < 5 ? few : lots); };
const button = (cls, text, fn) => { const b = el("button", cls, text); b.type = "button"; b.onclick = fn; return b; };
const outLink = (cls, text, url) => { const a = el("a", cls, text); if (/^https?:/.test(url || "")) a.href = url; a.target = "_blank"; a.rel = "noopener"; return a; };
/* щелчок по ссылке, а не window.open: из своего окна программы так она уходит в обычный браузер */
const openOut = (url) => { const a = outLink("", "", url); if (a.href) a.click(); };

/* хранилище браузера может быть закрыто: тогда выбор просто не запомнится */
function saved(key, value) {
  try { if (value === undefined) return localStorage.getItem(key) || ""; localStorage.setItem(key, value); } catch (e) { return ""; }
  return value;
}

/* ---------- страна и площадки ---------- */
/* страну или режим сменили посреди поиска: старый ответ не нужен, а «Найти» снова свободна */
function dropSearch(why = "Условия поменялись, нажми «Найти» ещё раз.") {
  home.run += 1;
  if (!home.busy) return;
  showBusy(false); haltJob(home.job);
  $("#home-status").textContent = why; $("#home-result").innerHTML = "";
}
/* пока ищем, на месте «Найти» стоит «Остановить» */
function showBusy(on) {
  const go = $("#home-go"), halt = $("#home-halt"), focused = document.activeElement === (on ? go : halt);
  home.busy = on; go.disabled = go.hidden = on; halt.hidden = !on; $("#home-status").classList.toggle("busy", on);
  if (on) home.job = "";
  if (focused) (on ? halt : go).focus();
}
const haltJob = (jid) => { if (jid) api("/api/job/" + jid + "/stop", { method: "POST" }).catch(() => {}); }; // уже закончилось: и ладно
$("#home-halt").onclick = () => { dropSearch("Поиск остановлен."); home.last = null; $("#howto").hidden = false; };
/* страну сменил человек: площадки, города, суммы и находки прежней страны больше ни к чему */
function forgetCountry() {
  home.touched = home.touchedShops = false; home.last = null; home.link = ""; $("#home-status").textContent = ""; dropSearch();
  $("#home-result").innerHTML = ""; $("#howto").hidden = false;
  Object.keys(towns).forEach((k) => delete towns[k]);
  ["#home-city", "#home-budget", "#home-gain", "#home-margin", "#pair-buy", "#pair-sell", "#cat-city"].forEach((s) => { $(s).value = ""; }); $("#in-feed-src").value = "mine";
  try { ["route", "pair", "catSource"].forEach((k) => localStorage.removeItem(k)); } catch (e) { /* хранилище закрыто */ }
  if (new URLSearchParams(location.hash.slice(1)).get("q")) history.replaceState(null, "", location.pathname);
}
function setCountry(code) {
  if (home.country && home.country !== code) $("#home-city").value = "";
  home.country = code;
  refreshMoney(() => { home.cur = home.pref || state.sources.find((s) => s.country === code)?.currency || "RUB"; });
  $("#home-country").value = code;
  $("#country-hint").hidden = !!code; $("#avito-badge").hidden = !!code && code !== "RU"; // состояние Avito нужно только России
  renderRates();
  if (!home.touched) { pickBoards(); showTowns(); }
  pickShops(); ownFirst();
  const was = state.dir; pickDir(...savedPair(), false); if (state.dir !== was) loadDeals(); // без своей пары берём площадку страны
  if ($("#view-markets").classList.contains("active")) loadMarkets(); // список магазинов страны другой
  if ($("#view-shops").classList.contains("active")) loadShops();
  if ($("#view-swap").classList.contains("active")) loadSwap();
  if (home.last) renderHome(home.last);
}
function pickBoards() {
  const want = home.mode !== "resell" ? [home.country] : [home.country, ...(NEAR[home.country] || [])];
  document.querySelectorAll(".board").forEach((l) => {
    if (l.classList.contains("shop")) return; // магазины раскладывает pickShops
    const i = l.firstChild; i.checked = want.includes(src(i.value).country);
    $(i.checked || (!home.country && !NEAR[src(i.value).country]) ? "#boards" : "#boards-more").append(l);
  });
  $("#boards-all").open = !home.country; sortMore();
}
function sortMore() {
  const more = $("#boards-more"); more.append(...[...more.children].sort((a, b) => a.textContent.localeCompare(b.textContent, LANG)));
}
/* в списках площадок сначала своя страна, остальные отдельной группой */
function ownFirst() {
  ["#dir-buy", "#dir-sell", "#scan-buy", "#scan-sell", "#pair-buy", "#pair-sell", "#in-feed-src", "#cat-source"].forEach((q) => {
    const sel = $(q), was = sel.value, order = state.sources.map((s) => s.key);
    const all = [...sel.options].filter((o) => src(o.value).country).sort((a, b) => order.indexOf(a.value) - order.indexOf(b.value));
    const own = all.filter((o) => src(o.value).country === home.country);
    sel.querySelectorAll("optgroup").forEach((g) => g.remove());
    const group = (label, list) => { if (!list.length) return; const g = el("optgroup"); g.label = tr(label); g.append(...list); sel.append(g); };
    if (own.length) { group("Моя страна", own); group("Другие страны", all.filter((o) => !own.includes(o))); } else sel.append(...all);
    sel.value = was;
  });
}
/* магазин за границей выбранной страны не ищет: у него своя выдача и своя валюта */
function pickShops() {
  const boxes = [...document.querySelectorAll(".board.shop input")], own = boxes.filter((i) => src(i.value).country === home.country);
  boxes.forEach((i) => {
    // чужой магазин лежит в «Других странах», а не среди своих; пока страна не выбрана, все вместе
    const near = !home.country || own.includes(i), l = i.closest("label"), s = src(i.value), names = [s.title, countryName(s.country)];
    if (!near) names.reverse();
    l.children[1].textContent = names[0]; l.children[2].textContent = names[1];
    $(near ? "#boards-shops" : "#boards-more").append(l);
    if (!home.touchedShops) i.checked = own.includes(i) && !s.keyless;
  });
  $("#boards-shop").hidden = !$("#boards-shops").children.length; sortMore();
}
/* перепродажа между странами: у каждой выбранной страны свой город */
const towns = {};
function showTowns() {
  // у магазинов города нет: страну из-за них в поля городов не тянем
  const boards = chosen().filter((k) => !src(k).shop);
  const box = $("#towns"), codes = home.mode === "resell" ? [...new Set(boards.map((k) => src(k).country))] : [];
  box.hidden = !codes.length;
  box.replaceChildren(...codes.map((code) => {
    const l = el("label", "fld"), i = el("input"), list = el("datalist");
    list.id = "towns-" + code; i.setAttribute("list", list.id); i.maxLength = 100; i.autocomplete = "off";
    i.placeholder = "вся страна"; i.value = towns[code] || ""; i.dataset.town = code;
    i.oninput = () => { towns[code] = i.value.trim(); };
    i.onfocus = () => cityHints(list, chosen().filter((k) => src(k).country === code));
    l.append(el("span", null, "Город: " + countryName(code)), i, list);
    return l;
  }));
}
async function cityHints(list, keys) {
  try { const names = await api("/api/cities?sources=" + keys.join(",")); list.replaceChildren(...names.map((n) => { const o = el("option"); o.value = n; return o; })); }
  catch (e) { /* подсказок нет: город можно вписать руками */ }
}
const chosen = () => [...document.querySelectorAll(".board input:checked")].map((i) => i.value);

function setMode(mode) {
  dropSearch();
  home.mode = mode; home.touched = false; $("#city-box").hidden = mode === "resell"; $("#flip-terms").hidden = mode === "buy"; $("#budget-box").hidden = mode !== "flip"; $("#pair-terms").hidden = mode !== "resell"; // между странами город не важен
  document.querySelectorAll("#modes button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
  $("#mode-note").textContent = mode === "buy" ? "Покажу самые дешёвые объявления и обычную цену, чтобы не переплатить."
    : mode === "flip" ? "Впиши товар и бюджет. Найду то, что продают дешевле обычного, и посчитаю, сколько останется, если продать по обычной цене."
    : "Сравню цены в разных странах и покажу разницу. Доставку, пошлину и другие расходы можно вычесть по желанию.";
  pickBoards(); showTowns();
  $("#home-result").innerHTML = ""; home.last = null; home.link = ""; $("#howto").hidden = false;
  if (mode === "resell") usePair();
}
/* пара площадок выбрана: ищем только на них, и галочки это показывают */
function usePair() {
  const pair = ["#pair-buy", "#pair-sell"].map((s) => $(s).value), both = pair[0] && pair[1];
  if (!pair[0] && !pair[1]) return;
  document.querySelectorAll(".board input").forEach((i) => { i.checked = pair.includes(i.value) || (!both && i.checked); });
  home.touched = true; showTowns();
}
$("#pair-buy").onchange = $("#pair-sell").onchange = () => {
  if ($("#pair-buy").value || $("#pair-sell").value) usePair(); else { home.touched = false; pickBoards(); showTowns(); }
};

/* ---------- поиск ---------- */
async function runSearch(order) {
  const q = $("#home-q").value.trim(), keys = chosen(), note = $("#home-status");
  if (home.busy) return;
  if (q.length < 2) { note.textContent = "Напиши, что ищем: например, iPhone 13 128"; $("#home-q").focus(); return; }
  if (!keys.length) { note.textContent = "Выбери, в какой стране искать"; return; }
  if (home.mode === "resell" && keys.length < 2) { note.textContent = $("#pair-buy").value && $("#pair-buy").value === $("#pair-sell").value ? "Одна и та же площадка: для этого есть «Перепродать у себя»." : "Для перепродажи отметь хотя бы две площадки"; return; }
  const minus = home.mode === "buy" ? null : ["#home-gain", "#home-margin", ...(home.mode === "flip" ? ["#home-budget"] : [])].find((s) => Number($(s).value) < 0);
  if (minus) { note.textContent = "Бюджет и прибыль не бывают меньше нуля."; $(minus).focus(); return; }
  if ($("#home-city").dataset.auto) { $("#home-city").value = ""; delete $("#home-city").dataset.auto; } // его взяли из прошлого запроса, а не вписали
  home.run += 1; const run = home.run; // страну или режим сменят посреди поиска: старый ответ не показываем
  // условия запоминаем сейчас: пока идёт поиск, поля можно успеть поменять
  const terms = { mode: home.mode, keys, stop: $("#home-stop").value.trim(),
    ...(home.mode === "flip" ? { budget: Number($("#home-budget").value) || 0, gain: Number($("#home-gain").value) || 0, margin: Number($("#home-margin").value) || 0 } : {}),
    ...(home.mode === "resell" ? { gain: Number($("#home-gain").value) || 0, margin: Number($("#home-margin").value) || 0, buy: $("#pair-buy").value, sell: $("#pair-sell").value } : {}) };
  const curWas = home.cur, rateWas = home.rates[home.cur] || 1;
  home.order = SORTS[order] ? order : "cheap";
  showBusy(true); $("#howto").hidden = true;
  if (home.mode !== "flip") home.sort = "profit";
  $("#home-result").replaceChildren(button("quiet", "Остановить", () => $("#home-halt").click()), skeleton()); note.textContent = home.mode === "flip" ? "Ищу и сравниваю цены, это займёт до минуты…" : "Ищу, это займёт 5–20 секунд…";
  note.scrollIntoView({ behavior: PHONE || matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); // иначе не видно, что поиск пошёл
  try {
    const jid = (await api("/api/compare", { method: "POST", body: JSON.stringify({ query: q, sources: keys, deep: home.mode === "flip", budget_rub: home.mode === "flip" && Number($("#home-budget").value) > 0 ? inRub($("#home-budget").value) : null,
      stop: $("#home-stop").value.split(",").map((x) => x.trim()).filter(Boolean),
      city: home.mode !== "resell" ? $("#home-city").value.trim() : "", towns: home.mode === "resell" ? Object.fromEntries(Object.entries(towns).filter(([, t]) => t)) : {}, weight: Number($("#home-weight").value) || null, accessories: $("#home-acc").checked }) })).job;
    if (run !== home.run) { haltJob(jid); return; } // остановили раньше, чем программа ответила
    home.job = jid;
    const j = await watchJob(jid, (x) => { if (!x.log.length || run !== home.run) return; const last = x.log.slice(-1)[0], n = x.log.filter((t) => /ответила/.test(t)).length; note.textContent = /^узнаю/.test(last) ? last : "Ищу… ответили: " + n + " из " + keys.length; });
    if (run !== home.run) return;
    note.textContent = "";
    if (curWas !== home.cur) ["budget", "gain"].forEach((f) => { if (terms[f]) terms[f] = Number((terms[f] * rateWas / (home.rates[home.cur] || 1)).toPrecision(4)); }); // валюту показа сменили
    terms.stop = [terms.stop, ...(j.result.minus || [])].filter(Boolean).join(", ");
    home.last = { ...j.result, ...terms }; home.asked = q;
    renderHome(home.last);
    remember(q);
    writeHash();
  } catch (e) {
    if (run !== home.run) return;
    $("#home-result").innerHTML = ""; note.textContent = "Не получилось: " + e.message + ". Попробуй ещё раз."; }
  showBusy(false);
}

/* «сегодня», «3 дня назад»: дата с площадки, если она её отдаёт */
/* дата публикации в мс: ISO у OLX, миллисекунды у Avito, секунды у части площадок */
function stamp(v) {
  const s = String(v || "").trim();
  if (/^\d{9,}$/.test(s)) { const n = Number(s); return n > 1e11 ? n : n * 1000; }
  return Date.parse(s) || 0;
}
function ago(lot) {
  const t = stamp(lot.published_at);
  if (!t) return "";
  // по календарю, а не по 24 часам: вчерашнее в 23:00 утром уже «вчера». Дата без времени это день площадки, а не полночь по Гринвичу
  const only = /^(\d{4})-(\d\d)-(\d\d)$/.exec(String(lot.published_at).trim()), day = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((day(new Date()) - (only ? new Date(only[1], only[2] - 1, only[3]).getTime() : day(new Date(t)))) / 864e5);
  if (days < 0) return days === -1 ? "сегодня" : "";
  if (days > 365) return "больше года назад";
  return days === 0 ? "сегодня" : days === 1 ? "вчера" : many(days, "день", "дня", "дней") + " назад";
}

/* ---------- недавние запросы ---------- */
function recent() { try { return JSON.parse(saved("recent") || "[]").filter((x) => typeof x === "string"); } catch (e) { return []; } }
function remember(q) {
  saved("recent", JSON.stringify([q, ...recent().filter((x) => x.toLowerCase() !== q.toLowerCase())].slice(0, 6)));
  showRecent();
}
function showRecent() {
  const box = $("#recent"), list = recent();
  box.hidden = !list.length;
  box.replaceChildren(el("span", null, "Недавно:"), ...list.map((q) => button("", q, () => { $("#home-q").value = q; if (home.busy) dropSearch(""); runSearch(); })),
    button("clear", "очистить", () => { saved("recent", "[]"); showRecent(); }));
}

/* «Не показывать»: объявление или продавец целиком. Программа помнит и в следующих поисках */
const gone = new Set();
const keysOf = (lot) => ["uid:" + lot.uid, lot.seller_id ? "seller:" + lot.source + ":" + lot.seller_id : ""].filter(Boolean);
const isGone = (lot) => keysOf(lot).some((k) => gone.has(k));
function hideBox(lot, card) {
  const box = el("details", "hide"), list = el("div", "hide-list"), note = el("span", "muted");
  const go = (whole) => async () => {
    note.textContent = "";
    let key;
    try { key = (await api("/api/hidden", { method: "POST", body: JSON.stringify({ uid: lot.uid, whole_seller: whole }) })).key; }
    catch (e) { note.textContent = "Не получилось: " + e.message; return; }
    gone.add(key);
    const stub = el("article", "lot hidden-lot"), b = el("div", "lot-body");
    b.append(el("p", null, whole ? "Продавец скрыт" : "Объявление скрыто"), el("p", "muted", "Больше не покажу. Список скрытого в «Сохранённом»."),
      button("quiet", "Вернуть", async (ev) => {
        ev.target.disabled = true;
        try { await api("/api/hidden/restore", { method: "POST", body: JSON.stringify({ key }) }); gone.delete(key); box.open = false; stub.replaceWith(card); others(); }
        catch (e) { ev.target.disabled = false; ev.target.textContent = "Ещё раз"; }
      }));
    stub.append(b); card.replaceWith(stub); others();
  };
  const others = () => document.querySelectorAll("article.lot").forEach((n) => { if (n.lot) n.hidden = isGone(n.lot); }, document.dispatchEvent(new Event("lothidden")));
  list.append(button("quiet", "Только это объявление", go(false)));
  if (lot.seller_id) list.append(button("quiet", "Все объявления продавца", go(true)));
  else list.append(el("span", "muted", "Продавца площадка не назвала, скрыть можно только объявление."));
  list.append(note); box.append(el("summary", null, "Не показывать"), list);
  return box;
}
/* магазины не всегда пишут в поиске, есть ли товар: тогда честно просим проверить */
const stockNote = (lot) => !src(lot.source).retail ? "" : lot.mark === "В наличии" ? "в наличии" : "наличие уточни на сайте";
/* у карточек на экране ищем такие же снимки в чужих объявлениях, пачками и после отрисовки */
const looks = { queue: [], timer: 0, known: {} };
function askLooks(card) { looks.queue.push(card); clearTimeout(looks.timer); looks.timer = setTimeout(showLooks, 900); }
async function showLooks() {
  const cards = looks.queue.filter((c) => c.isConnected && (c.lot.images || []).length && !src(c.lot.source).retail).slice(0, 60); looks.queue = [];
  const ask = [...new Set(cards.map((c) => c.lot.uid))].filter((u) => !(u in looks.known));
  if (ask.length) {
    try { const found = await api("/api/photos", { method: "POST", body: JSON.stringify({ uids: ask }) }); ask.forEach((u) => { looks.known[u] = found[u] || null; }); }
    catch (e) { return; } // без сравнения снимков карточка всё равно полезна
  }
  cards.forEach((c) => {
    const twin = looks.known[c.lot.uid]; if (!twin || c.querySelector(".twin")) return;
    const row = el("p", "twin"), link = outLink("", twin.title, twin.url);
    row.append(el("span", "tag warn", twin.catalog ? "фото из каталога, попроси живое" : "такое же фото у другого продавца"), link);
    $(".lot-title", c).after(row);
  });
}
/* вид объявлений: плиткой или списком. Выбор один на все вкладки и запоминается */
function setView(key) {
  document.documentElement.classList.toggle("as-list", key === "list");
  document.querySelectorAll(".lots-view button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.kind === (key === "list" ? "list" : "grid")));
}
function viewSwitch() {
  const box = el("div", "modes lots-view"), list = document.documentElement.classList.contains("as-list");
  box.setAttribute("role", "group"); box.setAttribute("aria-label", "Вид объявлений");
  [["grid", "Плитка"], ["list", "Список"]].forEach(([key, name]) => {
    const b = button("", name, () => { saved("view", key); setView(key); });
    b.dataset.kind = key; b.setAttribute("aria-pressed", (key === "list") === list); box.append(b);
  });
  return box;
}
setView(saved("view"));
/* на телефоне шапка занимала полэкрана: редкое убрано в «Ещё», поиск сразу под рукой */
if (PHONE) $("#more-menu .rates-box").prepend($("#home-cur").parentElement, $("#lang"), $("#rates"));
function lotCard(lot, typical) {
  const c = el("article", "lot"); c.lot = lot; askLooks(c);
  const pic = outLink("lot-pic", "", lot.url); pic.tabIndex = -1; pic.setAttribute("aria-hidden", "true");
  if ((lot.images || [])[0]) pic.style.backgroundImage = cssUrl(lot.images[0]); else pic.textContent = "без фото";
  const b = el("div", "lot-body");
  b.append(el("strong", "lot-price", lot.price_rub ? cash(lot.price_rub) : "Без цены"));
  const own = src(lot.source).currency;
  if (own !== home.cur && lot.price) b.append(el("span", "lot-own", plain(lot.price, lot.currency)));
  if (lot.copy) b.append(el("span", "tag warn", "похоже на копию"));
  else if (typical) {
    const less = 1 - lot.price_rub / typical;
    if (less > 0.4) b.append(el("span", "tag warn", "пахнет разводом: слишком дёшево, проверь"));
    else if (less >= 0.05) b.append(el("span", "tag good", innerWidth < 600 ? "на " + pct(less) + " дешевле" : "дешевле обычного на " + pct(less)));
    else if (less <= -0.25) b.append(el("span", "tag steep", "цена для мамонта: дороже обычного на " + pct(-less)));
  }
  b.append(el("p", "lot-title", lot.title), el("p", "lot-place", [src(lot.source).title, lot.city].filter(Boolean).join(", ")));
  const stock = stockNote(lot); if (stock) b.append(el("p", "lot-marks", stock));
  if (lot.mark && !src(lot.source).retail) b.append(el("span", "tag" + (/ниже|Отличная/.test(lot.mark) ? " good" : ""), "Avito: " + { "Цена ниже рыночной": "цена ниже рыночной", "Отличная цена": "отличная цена", "Хорошая цена": "хорошая цена", "Рыночная цена": "рыночная цена" }[lot.mark]));
  const marks = [{ new: "новое", used: "б/у" }[lot.cond], lot.is_business ? "магазин" : "", ago(lot)].filter(Boolean);
  if (marks.length) b.append(el("p", "lot-marks", marks.join(" · ")));
  if ((lot.flags || []).length) b.append(flagTags(lot));
  const row = el("div", "lot-actions");
  const save = button("quiet", "Сохранить", async () => {
    save.disabled = true;
    try { await api("/api/listing/" + encodeURIComponent(lot.uid) + "/status", { method: "POST", body: JSON.stringify({ status: "work" }) }); save.textContent = "Сохранено"; }
    catch (e) { save.disabled = false; save.textContent = "Ещё раз"; }
  });
  const alike = button("quiet", "Похожие", () => showComparables(lot.uid, c));
  row.append(outLink("btn", "Открыть", lot.url), save, alike);
  b.append(row, hideBox(lot, c)); c.append(pic, b);
  return c;
}

/* подключение бота без терминала */
function connectBox() {
  const box = el("div", "connect"), go = button("btn", "Подключить Telegram", () => {
    const steps = el("ol"), f = el("form", "saved-act"), i = el("input"), ok = el("button", "btn", "Подключить"), msg = el("p", "note");
    msg.setAttribute("role", "status");
    const first = el("li"); first.append("Открой ", outLink("saved-link", "@BotFather", "https://t.me/BotFather"), " в Telegram и отправь ему /newbot.");
    steps.append(first, el("li", null, "Придумай боту имя и адрес латиницей с «bot» на конце."), el("li", null, "Скопируй сюда токен, который он пришлёт. Токен останется на твоём компьютере."));
    i.type = "password"; i.autocomplete = "off"; i.placeholder = "123456:ABC…"; i.setAttribute("aria-label", "Токен бота"); i.required = true;
    f.append(i, ok); box.replaceChildren(steps, f, msg); i.focus();
    f.onsubmit = async (ev) => {
      ev.preventDefault(); ok.disabled = true; msg.textContent = "Проверяю…";
      try {
        const r = await api("/api/bot/connect", { method: "POST", body: JSON.stringify({ token: i.value.trim() }) });
        i.value = ""; f.remove(); steps.remove();
        msg.replaceChildren("Последний шаг: ", outLink("saved-link", "открой бота", r.url), " и нажми «Старт». Жду 5 минут…");
        const check = async () => {
          const s = await api("/api/bot/connect").catch(() => ({ state: "wait" }));
          if (s.state === "wait") { setTimeout(check, 2000); return; }
          if (s.state === "done") { msg.textContent = "Бот подключён."; await refreshState(); home.bot.running = true;
            if (home.last) renderHome(home.last); if ($("#view-saved").classList.contains("active")) loadSaved(); }
          else msg.textContent = "Не дождался. Обнови страницу и попробуй ещё раз.";
        };
        check();
      } catch (e) { ok.disabled = false; msg.textContent = /не похоже на токен/.test(e.message) ? e.message : "Не вышло: " + e.message; }
    };
  });
  box.append(go);
  return box;
}

/* на телефоне вместо бота следит само приложение и присылает уведомления. Старая сборка без них: слежения нет */
const PHONE_LOOKS = PHONE && !!window.Phone?.notes;
function notesBox() { // уведомления выключены: иначе человек ждал бы их зря
  const box = el("div"); if (!PHONE_LOOKS || window.Phone.notes()) return box;
  box.append(el("p", "note", "Уведомления выключены, поэтому о новом не узнаешь."), button("btn", "Разрешить уведомления", () => window.Phone.askNotes()));
  const again = () => { // вернулись из запроса или настроек телефона
    if (box.isConnected && !window.Phone.notes()) return;
    box.innerHTML = ""; removeEventListener("focus", again);
  };
  addEventListener("focus", again);
  return box;
}
function watchBox(d) {
  if (PHONE && !PHONE_LOOKS) return el("div");
  const PLAIN = PHONE ? "Приложение пришлёт уведомление, когда появится новое объявление или снизится цена. Проверяет примерно раз в 15 минут, даже если закрыто." : "Бот напишет в Telegram, когда появится новое объявление или снизится цена." + (d.markets.some((m) => m.count) ? " Цена, состояние и продавец берутся из фильтров выше." : ""); // без находок и фильтров на странице нет
  const HUNT = PHONE ? "Приложение само посчитает, за сколько это уйдёт на той же площадке, и пришлёт только то, что приносит нужную прибыль. Сломанное и заблокированное пропустит." : "Бот сам посчитает, за сколько это уйдёт на той же площадке, и пришлёт только то, что приносит нужную прибыль. Сломанное и заблокированное пропустит.";
  const box = el("div", "watch"), text = el("div", "watch-text"), note = el("p", null, PLAIN), f = home.filter || {};
  const cur = home.rates[home.cur] ? home.cur : "RUB", name = "«" + d.query + (d.city ? ", " + d.city : "") + "»";
  text.append(el("strong", null, "Не нашёл подходящее?"), note);
  if (!home.bot.ready) { box.append(text, connectBox()); return box; }
  const shopsOnly = d.keys.every((k) => src(k).retail); // в магазин свою вещь не продать: охота там никогда бы не сработала
  const hunting = el("input"), sums = el("div", "hunt"), label = el("label", "check"); hunting.type = "checkbox"; hunting.id = "hunt-on";
  label.append(hunting, el("span", null, "Охота: только то, что выгодно перепродать"));
  const sum = (id, title, value, hint) => {
    const l = el("label"), i = el("input"); i.type = "number"; i.min = 0; i.step = "any"; i.id = id; i.value = value; i.placeholder = hint;
    l.append(el("span", null, title), i, el("span", "muted", CUR_SIGN[cur] || cur)); sums.append(l); return i;
  };
  const budget = sum("hunt-max", "Бюджет до", f.max || "", "любой"), gain = sum("hunt-gain", "Прибыль от", d.gain || "", "");
  if (!shopsOnly) text.append(label, sums);
  let list = [];
  const same = (a, b) => (a || "").trim().toLowerCase() === (b || "").trim().toLowerCase();
  const go = button("btn", "", async () => {
    const hunt = hunting.checked;
    if (hunt && !(Number(gain.value) > 0)) { note.textContent = "Напиши, какая прибыль тебя устроит."; gain.focus(); return; }
    go.disabled = true;
    try {
      const r = await api("/api/watch", { method: "POST", body: JSON.stringify({ query: d.query, sources: d.keys, stop: d.stop, city: d.city || "",
        price_min: Number(f.min) || null, price_max: Number(hunt ? budget.value : f.max) || null, price_cur: cur, condition: f.cond || "", private_only: f.seller === "private",
        gain: hunt ? Number(gain.value) : null }) });
      go.textContent = r.existed ? "Условия обновлены" : hunt ? "Охочусь" : "Слежу";
      if (PHONE && !window.Phone.notes()) window.Phone.askNotes();
      if (!home.bot.running) note.textContent = "Сохранил, но бот сейчас не запущен. Перезапусти программу с ярлыка.";
    } catch (e) { go.disabled = false; note.textContent = "Не получилось: " + e.message; }
  });
  const draw = () => { // за этим запросом уже следят: кнопка обновит условия, а не создаст второе слежение
    const hunt = hunting.checked, old = list.find((w) => !w.swap && !!w.gain === hunt && same(w.query, d.query) && w.sources.join(",") === d.keys.join(",")
      && same(w.city, d.city) && same(w.stop, d.stop));
    sums.hidden = !hunt; go.disabled = false;
    go.textContent = old ? (hunt ? "Обновить условия охоты" : "Обновить условия слежения") : hunt ? "Охотиться за " + name : "Следить за " + name;
    note.textContent = old && !hunt ? "Уже слежу за этим запросом. Нажми, и цена, состояние и продавец возьмутся из фильтров выше." : hunt ? HUNT : PLAIN;
    if (old && hunt && !gain.value && old.price_cur === cur) { gain.value = old.gain; if (!budget.value && old.price_max) budget.value = old.price_max; }
  };
  hunting.checked = d.mode === "flip" && !shopsOnly; hunting.onchange = draw; draw();
  box.append(text, go);
  api("/api/watch").then((rows) => { list = rows; if (!go.disabled) draw(); })
    .catch(() => {}); // не узнали: остаётся обычная кнопка, сервер всё равно не создаст дубль
  return box;
}

/* самое дешёвое из показанных: скрытое пользователем не предлагаем */
const cheapest = (lots) => { // копии, сломанные и заблокированные идут, только если других нет
  const all = lots.filter((l) => l.price_rub && !isGone(l)).sort((a, b) => a.price_rub - b.price_rub);
  return all.find((l) => !l.copy && !(l.flags || []).some((f) => f.level === "bad")) || all[0];
};
/* цена открывает само объявление, площадка оставляет в списке ниже только свои */
function priceTable(d) {
  const rows = d.markets.filter((m) => m.count).sort((a, b) => a.median_rub - b.median_rub);
  const name = (m) => place(m.source) + ", " + m.title + (m.town && m.city ? ", " + m.town : "");
  // рядом с ценой видно, куда нажать: отдельная подсказка под таблицей никому не помогала
  const low = (m) => {
    const lot = cheapest(m.items || []); if (!lot) return cash(m.min_rub);
    const cell = el("span", "cell-act"), open = outLink("cell-link", "открыть", lot.url); open.setAttribute("aria-label", "Открыть самое дешёвое: " + name(m));
    cell.append(el("span", null, cash(lot.price_rub)), open); return { node: cell };
  };
  const all = (m) => d.mode === "resell" ? m.count : { node: button("cell-link", "показать " + m.count, () => home.only?.(m.source)) }; // там список только одной страны
  const box = el("div", "by-place");
  box.append(table(["Где", "Обычная цена", "Дешевле всего", "Объявлений"], rows.map((m, i) =>
    [name(m), { text: cash(m.median_rub), cls: i ? "" : "best" }, low(m), all(m)])));
  return box;
}
function missing(d) {
  const bad = d.markets.filter((m) => m.error && !m.count && !m.closed && !m.old_at).map((m) => m.title), none = d.markets.filter((m) => !m.error && !m.count && !m.others && !m.unpriced).map((m) => m.title);
  const parts = [];
  if (none.length) parts.push("Ничего не нашлось: " + none.join(", ") + ".");
  const norate = d.markets.filter((m) => m.unpriced).map((m) => m.title + " (" + m.no_rate + ")");
  if (bad.length) parts.push("Не ответили: " + bad.join(", ") + ". Попробуй позже.");
  const shut = d.markets.filter((m) => m.closed).map((m) => m.title);
  if (shut.length) parts.push("Не пускают программы: " + shut.join(", ") + ". Эти сайты можно смотреть только самому в браузере.");
  const part = d.markets.filter((m) => m.partial).map((m) => m.title);
  if (part.length) parts.push("Дешёвые объявления пришли не все: " + part.join(", ") + ". Повтори поиск через минуту.");
  const old = d.markets.filter((m) => m.old_at).map((m) => m.title + " (" + new Date(m.old_at * 1000).toLocaleDateString(LOCALE) + ")");
  if (old.length) parts.push((bad.length ? "Вместо неответивших показываю собранное раньше: " : "Показываю собранное раньше: ") + old.join(", ") + ".");
  const all = d.markets.filter((m) => m.count && !m.city).map((m) => m.title);
  if (all.length) parts.push("Показаны по всей стране, город там не указан: " + all.join(", ") + ".");
  if (!parts.length && !norate.length) return null;
  const box = el("div");
  if (parts.length) box.append(el("p", "muted", parts.join(" ")));
  if (norate.length) box.append(el("p", "muted", "Нет курса валюты, цены не пересчитать: " + norate.join(", ") + ". Повтори поиск через несколько минут."));
  return box;
}

/* ---------- расходы: по умолчанию чистая разница цен, остальное включает пользователь ---------- */
const COSTS = [["shipping", "Доставка"], ["duty", "Пошлина"], ["fees", "Размещение и реклама"], ["reserve", "Запас на торг и брак"]];
const AVERAGE = { fees: 0.05, reserve: 0.06 }; // те же средние, что в auto.py
const costs = { on: [], own: {}, loaded: false }; // own: свои цифры, пустое поле значит среднее
function loadCosts(econ) {
  if (costs.loaded) return; // страница открыта: выбранное на ней новее
  const own = {}, mine = { shipping: econ.shipping_rub, duty: econ.duty_pct, fees: econ.fees_pct, reserve: econ.reserve_pct };
  if (Array.isArray(econ.auto)) Object.entries(mine).forEach(([k, v]) => { if (!econ.auto.includes(k) && v != null) own[k] = v; });
  Object.assign(costs, { on: Array.isArray(econ.count) ? econ.count : [], own, loaded: true });
}
let costsTimer = 0;
function saveCosts() { // те же расходы потом учитывают «Сделки» и бот
  clearTimeout(costsTimer);
  costsTimer = setTimeout(() => api("/api/settings", { method: "POST", body: JSON.stringify({ econ: { count: costs.on,
    auto: COSTS.map(([k]) => k).filter((k) => costs.own[k] == null), ...(costs.own.shipping != null && { shipping_rub: costs.own.shipping }),
    ...(costs.own.duty != null && { duty_pct: costs.own.duty }), ...(costs.own.fees != null && { fees_pct: costs.own.fees }),
    ...(costs.own.reserve != null && { reserve_pct: costs.own.reserve }) } }) }).catch(() => {}), 500);
}
function net(d) { // пересчёт сделки по включённым расходам
  const use = (k) => costs.on.includes(k), out = { ...d };
  const own = costs.own, abroad = "auto_shipping" in d; // у перепродажи на месте доставки и пошлины нет
  // перепродажа на месте: маршрута нет, но везти к себе всё равно стоит — берём среднее с сервера
  out.shipping_rub = !use("shipping") ? 0 : d.route || abroad ? own.shipping ?? (abroad ? d.auto_shipping ?? 0 : d.shipping_rub) : own.shipping ?? d.usual_shipping ?? d.shipping_rub ?? 0;
  out.duty_rub = use("duty") && abroad ? (d.route ? d.duty_rub : own.duty != null ? d.buy_rub * own.duty : d.auto_duty ?? 0) : 0;
  out.no_duty = use("duty") && abroad && !d.route && own.duty == null && d.auto_duty == null;
  out.fees_rub = use("fees") ? d.sell_rub * (own.fees ?? AVERAGE.fees) : 0;
  out.reserve_rub = use("reserve") ? d.sell_rub * (own.reserve ?? AVERAGE.reserve) : 0;
  out.profit_rub = d.sell_rub - d.buy_rub - out.shipping_rub - out.duty_rub - out.fees_rub - out.reserve_rub;
  out.margin = d.buy_rub ? out.profit_rub / d.buy_rub : 0;
  out.clean = !(out.shipping_rub || out.duty_rub || out.fees_rub || out.reserve_rub);
  return out;
}
/* остаток считаем из тех же округлённых сумм, что видит человек: иначе «продать» минус «купить» не сходится с «Разница» */
function left(d) {
  const sum = roundSum(d.sell_rub) - [d.buy_rub, d.shipping_rub, d.duty_rub, d.fees_rub, d.reserve_rub].reduce((n, v) => n + roundSum(v || 0), 0);
  return sum > 0 === d.profit_rub > 0 ? plain(sum, shownCur()) : cash(d.profit_rub);
}
const leftText = (d) => (d.clean ? "Разница " : "Останется около ") + left(d) + " (+" + pct(d.margin) + ")";
function calcList(d) {
  const dl = el("dl", "calc");
  [["Покупка", -d.buy_rub], ["Продажа", d.sell_rub], ["Доставка", -d.shipping_rub], ["Пошлина", -d.duty_rub], ["Размещение и реклама", -d.fees_rub],
    ["Запас на торг и брак", -d.reserve_rub], [d.clean ? "Разница" : "Останется", d.profit_rub]]
    .filter(([, v]) => v).forEach(([k, v]) => dl.append(el("dt", null, k), el("dd", null, v === d.profit_rub ? left(d) : cash(v))));
  return dl;
}
function costsPanel(names, redraw) {
  const box = el("fieldset", "costs"); box.append(el("legend", null, "Что вычесть из разницы"));
  COSTS.filter(([k]) => names.includes(k)).forEach(([key, title]) => {
    const row = el("div", "cost"), l = el("label", "check"), tick = el("input"); tick.type = "checkbox"; tick.checked = costs.on.includes(key);
    tick.dataset.cost = key;
    l.append(tick, el("span", null, title)); row.append(l);
    tick.onchange = () => { costs.on = tick.checked ? [...costs.on, key] : costs.on.filter((k) => k !== key); saveCosts(); redraw(); };
    {
      const rate = key === "shipping" ? home.rates[home.cur] || 1 : 0.01, n = el("input"); n.type = "number"; n.min = 0; n.step = "any";
      n.value = costs.own[key] == null ? "" : Math.round(costs.own[key] / rate * 100) / 100;
      n.placeholder = AVERAGE[key] ? "авто " + AVERAGE[key] * 100 : "авто"; n.setAttribute("aria-label", title); n.disabled = !tick.checked;
      n.onchange = () => { if (n.value === "") delete costs.own[key]; else costs.own[key] = Math.max(0, Number(n.value) || 0) * rate; saveCosts(); redraw(); };
      row.append(n, el("span", "muted", key === "shipping" ? CUR_SIGN[home.rates[home.cur] ? home.cur : "RUB"] : "%"));
    }
    box.append(row);
  });
  box.append(el("p", "muted", "Пустое поле: возьму среднее. Впиши своё число, если знаешь точнее."));
  return box;
}

function resellCard(x, first) {
  const d = x.deal, c = el("article", "deal" + (first ? " best" : ""));
  c.append(el("p", "deal-way", place(x.buy) + " → " + place(x.sell)));
  c.append(el("p", "deal-sum", leftText(d)));
  c.append(el("p", null, "Купить на " + src(x.buy).title + " примерно за " + cash(d.buy_rub) + ", продать на " + src(x.sell).title + " примерно за " + cash(d.sell_rub) + "."));
  const size = (x.memory || "").replace("g", " ГБ").replace("t", " ТБ").replace("m", " МБ");
  if (size) c.append(el("p", "muted", "Сравнил одинаковые: " + size + "."));
  if (x.doubtful || d.margin >= 1) c.append(el("p", "tag warn", "Слишком выгодно. Открой объявления и проверь, что это один и тот же товар."));
  if (home.last?.weight_guess && d.shipping_rub) c.append(el("p", "muted", "Вес посылки прикинул: " + String(home.last.weight_guess).replace(".", LANG === "ru" ? "," : ".") + " кг. Знаешь точнее, впиши в «Вес с упаковкой»."));
  if (d.route && d.shipping_rub) c.append(el("p", "muted", "Везёт: " + d.route + (d.days ? ", " + d.days + " дн." : "")));
  if (d.no_duty) c.append(el("p", "note", "Пошлину этой страны программа не знает. Впиши свой процент."));
  const more = el("details"); more.append(el("summary", null, "Как посчитано"), calcList(d)); c.append(more);
  return c;
}

/* расчёт перепродажи на той же площадке: выручка по похожим, минус размещение и торг */
const TRUST = { high: ["good", "Оценка надёжная"], medium: ["", "Оценка примерная"], low: ["warn", "Оценка слабая"] };
const WHY = { cheap: "цена слишком низкая", flags: "есть замечания в описании", few: "мало похожих", spread: "цены сильно разные", site: "Avito считает эту цену обычной" };
function flagTags(lot) { // что продавец сам написал о состоянии, с его словами
  const box = el("div", "flags");
  (lot.flags || []).forEach((f) => { const t = el("span", "tag " + (f.level === "bad" ? "bad" : "warn"), f.label); t.title = f.quote; box.append(t); });
  return box;
}
function flipNote(d, lot) {
  const box = el("div", "flip");
  box.append(el("strong", "flip-sum", leftText(d)));
  box.append(el("span", null, "Продать примерно за " + cash(d.sell_rub) + " на " + src(lot.source).title));
  box.append(el("span", "muted", d.city ? "по " + d.like + " похожим в городе " + d.city : "по " + d.like + " похожим по всей стране"));
  if (d.cut) box.append(el("span", "muted", (d.cut === "gone" ? "Похожие просят " + cash(d.before_rub) + ", но уходят дешевле." : "Снизил с " + cash(d.before_rub) + ": обычно ты продаёшь дешевле прогноза.")));
  if (d.pace && (d.pace.days || d.pace.over)) box.append(el("span", "muted", d.pace.days ? "Такие уходят примерно за " + many(d.pace.days, "день", "дня", "дней") : "Такие висят дольше " + many(d.pace.over, "дня", "дней", "дней")));
  if (!d.exact) box.append(el("span", "muted", "Цену взял по середине рынка, точный вариант в названии не указан."));
  box.append(el("span", "muted", d.shipping_rub ? (costs.own.shipping != null ? "Вычел доставку " : "Вычел среднюю доставку ") + cash(d.shipping_rub) + "." : "Доставку не вычел."));
  if (TRUST[d.trust]) {
    const row = el("div", "flags"); row.append(el("span", "tag " + TRUST[d.trust][0], TRUST[d.trust][1])); box.append(row);
    const known = d.why.filter((k) => WHY[k]); // про память уже сказано строкой выше
    if (known.length) { const why = el("span", "muted"); known.forEach((k, i) => { if (i) why.append(", "); why.append(el("span", null, WHY[k])); }); box.append(why); }
  }
  if (lot) box.append(offerLine(lot, d));
  const more = el("details"); more.append(el("summary", null, "Как посчитано"), calcList(d)); box.append(more);
  return box;
}
/* торг: чтобы осталось 15%, цену первого предложения берём чуть ниже предела. Те же числа, что в flip.py */
const WISH = 0.15, OPENING = 0.93;
function offerLine(lot, d) {
  const top = Math.min(d.buy_rub, (d.sell_rub - d.fees_rub - d.reserve_rub - d.shipping_rub) / (1 + WISH)), rate = home.rates[lot.currency] || 1;
  const own = (v) => { const x = v / rate, step = Math.pow(10, Math.max(0, Math.floor(Math.log10(x || 1)) - 2)); return plain(Math.floor(x / step) * step, lot.currency); };
  const start = own(top * OPENING), box = el("div", "offer");
  box.append(el("span", null, top < d.buy_rub * 0.995 ? "Торгуйся: начни с " + start + ", выше " + own(top) + " не бери" : "Торгуйся: начни с " + start + ", но выгодно и за полную цену"));
  const text = src(lot.source).country && !["RU", "UZ", "KZ", "KG", "TJ", "UA", "AM", "GE"].includes(src(lot.source).country)
    ? "Hello! Is “" + lot.title + "” still available? I can pick it up today for " + start + "." : "Здравствуйте! «" + lot.title + "» ещё продаётся? Готов забрать сегодня за " + start + ".";
  const copy = button("quiet", "Скопировать сообщение", async () => {
    try { await navigator.clipboard.writeText(text); copy.textContent = "Скопировано"; } catch (e) { copy.replaceWith(el("span", "muted", text)); }
  });
  box.append(copy);
  return box;
}
/* сломанное: сколько остаётся после ремонта, цену ремонта пишет пользователь */
function repairBlock(found) {
  const list = found.flatMap((m) => m.repairs || []), box = el("details", "repair"), cost = el("input"), grid = el("div", "lots cards rich"), l = el("label", "fld");
  cost.type = "number"; cost.min = 0; cost.step = "any"; cost.placeholder = "0"; cost.id = "repair-cost"; cost.value = saved("repair");
  l.append(el("span", null, "Цена ремонта, " + curSign()), cost);
  const draw = () => {
    const spend = (Number(cost.value) || 0) * (home.rates[home.cur] || 1);
    const pass = list.map((x) => ({ ...x, left: x.deal.sell_rub - x.deal.buy_rub - spend })).filter((x) => x.left > 0).sort((a, b) => b.left - a.left).slice(0, 12);
    grid.replaceChildren(...pass.map((x) => {
      const card = lotCard(x.lot), n = el("div", "flip");
      n.append(el("strong", "flip-sum", (spend ? "Останется " : "На ремонт и прибыль ") + cash(x.left)), el("span", null, "Исправный стоит примерно " + cash(x.deal.sell_rub)));
      const why = (x.lot.flags || []).find((f) => f.kind === "broken"); if (why) n.append(el("span", "muted quote", "«" + why.quote + "»"));
      $(".lot-actions", card).before(n); return card;
    }));
    if (!pass.length) grid.append(el("p", null, "С такой ценой ремонта ничего не остаётся."));
  };
  cost.oninput = () => { saved("repair", cost.value); draw(); }; draw();
  box.append(el("summary", null, "Сломанное под ремонт: " + list.length), el("p", "muted", "Продавец сам написал о поломке. Заблокированное и копии сюда не попадают."), l, grid);
  return box;
}
/* блок, который пересчитывается сразу, как меняют расходы */
function live(box, names, draw) {
  const out = el("div"), redraw = () => out.replaceChildren(...draw());
  box.append(costsPanel(names, () => { // включённая галочка открывает своё поле
    box.querySelectorAll(".cost").forEach((r) => { const n = r.querySelector("input[type=number]"); if (n) n.disabled = !r.querySelector("input").checked; });
    redraw();
  }), out);
  redraw();
}
const BEST = 12; // столько находок показываем в подборке
const FLIP_SORTS = { profit: "Сначала большая прибыль", diff: "Сначала большая разница", cheap: "Сначала дешёвые",
  dear: "Сначала дорогие", fresh: "Сначала свежие" };
const flipBy = (a, b) => ({ profit: () => b.deal.profit_rub - a.deal.profit_rub,
  diff: () => b.deal.sell_rub - b.deal.buy_rub - (a.deal.sell_rub - a.deal.buy_rub),
  cheap: () => a.deal.buy_rub - b.deal.buy_rub, dear: () => b.deal.buy_rub - a.deal.buy_rub,
  fresh: () => when(b.lot) - when(a.lot) }[home.sort] || 0)();
function flipList(found, terms) { // выгодное с учётом включённых расходов и заданной прибыли
  const least = inRub(terms.gain || 0);
  return found.flatMap((m) => m.flips || []).filter((x) => !isGone(x.lot)).map((x) => ({ ...x, deal: net(x.deal) })).filter((x) => x.deal.margin >= 0.05 && x.deal.profit_rub >= least && x.deal.margin * 100 >= (terms.margin || 0)).sort((a, b) => !!a.deal.odd - !!b.deal.odd || (a.deal.trust === "low") - (b.deal.trust === "low") || flipBy(a, b));
}
/* почему объявление попало или не попало в подборку */
const NOT_PICKED = { flag: "Не в подборке: смотри красную пометку", model: "Не в подборке: модель не указана, сравнить не с чем",
  few: "Не в подборке: похожих не нашлось, сравнить не с чем", stub: "Не в подборке: цена условная, уточни у продавца" };
function pickNote(found, terms) {
  const at = new Map(flipList(found, terms).map((x, i) => [x.lot.uid, i]));
  const deals = new Map(found.flatMap((m) => m.flips || []).map((x) => [x.lot.uid, x.deal])), why = Object.assign({}, ...found.map((m) => m.reasons || {}));
  return (lot) => {
    const r = why[lot.uid], deal = deals.get(lot.uid);
    if (at.has(lot.uid)) return at.get(lot.uid) < BEST ? "Есть в подборке выше" : "Выгодно, но в подборке только лучшие";
    if (deal) return deal.profit_rub >= inRub(terms.gain || 0) && deal.margin * 100 >= 5 && deal.margin * 100 < (terms.margin || 0) ? "Не в подборке: процент прибыли меньше, чем ты задал" : deal.profit_rub < inRub(terms.gain || 0) ? "Не в подборке: прибыль меньше, чем ты задал" : "Не в подборке: с твоими расходами прибыли не хватает";
    if (!r) return "";
    if (r.why === "ok") return "Выгодно, но в подборке только лучшие";
    if (r.why === "few" && (r.prices || []).length) return "Не в подборке: похожих мало, их цены: " + r.prices.map(cash).join(", ");
    return r.why === "dear" ? "Не в подборке: такие продают примерно за " + cash(r.sell_rub) : NOT_PICKED[r.why] || "";
  };
}
function flipBlock(found, terms = {}) {
  const fit = flipList(found, terms), near = !fit.length && (terms.gain || terms.margin) ? flipList(found, { ...terms, gain: 0, margin: 0 }) : [];
  const list = fit.length ? fit : near; // до заданной прибыли не хватило: показываем ближайшее, а не пустоту
  // без расходов выгода была бы: дело не в бюджете, и советовать его поднять незачем
  const eaten = list.length || !costs.on.includes("shipping") ? [] : found.flatMap((m) => m.flips || []).filter((x) => !isGone(x.lot) && net(x.deal).shipping_rub > 0 && x.deal.sell_rub >= x.deal.buy_rub * 1.05
    && x.deal.sell_rub - x.deal.buy_rub >= inRub(terms.gain || 0) && x.deal.sell_rub - x.deal.buy_rub >= x.deal.buy_rub * (terms.margin || 0) / 100);
  const box = el("div");
  box.append(el("h2", null, fit.length ? "Что купить, чтобы перепродать" : near.length ? terms.margin ? "Такой прибыли сейчас нет" : "С прибылью от " + cash(inRub(terms.gain)) + " ничего нет" : "Сейчас перепродавать нечего"));
  if (near.length) box.append(el("p", null, "Вот что ближе всего. Самая большая прибыль здесь: " + cash(Math.max(...near.map((x) => x.deal.profit_rub))) + "."));
  if (!list.length) {
    if (found.length && found.every((m) => src(m.source).retail)) box.append(el("p", null, "Цены нашлись только в магазинах, а свою вещь там не продать. Отметь доску объявлений, например Avito, или повтори поиск позже."));
    else if (eaten.length) box.append(el("p", null, "Дешевле обычного нашлось: " + eaten.length + ". Но расходы съедают всю разницу, доставка здесь около " + cash(net(eaten[0].deal).shipping_rub) + ". Забираешь сам или везёшь дешевле: сними галочку или впиши своё число выше."));
    else if (terms.budget || terms.gain || terms.margin) box.append(el("p", null, "С таким бюджетом и прибылью ничего нет. Подними бюджет, снизь прибыль или попробуй другой товар."));
    else box.append(el("p", null, found.some((m) => m.count > 5) ? PHONE ? "Заметно дешевле рынка сейчас никто не продаёт. Загляни позже." : "Заметно дешевле рынка сейчас никто не продаёт. Поставь слежение ниже: бот напишет, когда появится."
      : "Объявлений мало, рыночную цену не посчитать. Убери город или напиши запрос короче."));
    return box;
  }
  box.append(selectBox("Порядок", FLIP_SORTS, home.sort, (v) => { home.sort = v; writeHash(); box.replaceWith(flipBlock(found, terms)); }));
  const grid = el("div", "lots cards rich"); box.append(viewSwitch());
  list.slice(0, BEST).forEach((x) => {
    const card = lotCard(x.lot);
    if (x.deal.doubtful) $(".lot-price", card).after(el("span", "tag warn", x.deal.odd ? "очень дёшево, проверь перед покупкой" : "подозрительно дёшево, проверь"));
    $(".lot-actions", card).before(flipNote(x.deal, x.lot)); grid.append(card);
  });
  box.append(grid, el("p", "muted flip-warn", "Это оценка по ценам из объявлений, а не по сделкам. Перед покупкой проверь состояние, блокировку и документы."));
  return box;
}

/* серые карточки, пока площадки отвечают: видно, что работа идёт */
function skeleton() {
  const g = el("div", "lots skeleton"); g.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 8; i++) { const c = el("div", "lot"); c.append(el("div", "lot-pic"), el("div", "lot-body")); g.append(c); }
  return g;
}

/* ---------- разброс цен ---------- */
/* столбики по ценам: видно, где основная масса и насколько дёшево самое дешёвое */
function spread(pool, mid) {
  const prices = pool.map((l) => l.price_rub).filter(Boolean).sort((a, b) => a - b);
  const lo = prices[0], hi = prices[prices.length - 1];
  const wrap = el("figure", "spread");
  if (!(hi > lo)) return wrap;
  const N = 14, step = (hi - lo) / N, bins = Array(N).fill(0);
  prices.forEach((p) => { bins[Math.min(N - 1, Math.floor((p - lo) / step))] += 1; });
  const top = Math.max(...bins);
  const NS = "http://www.w3.org/2000/svg", svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 " + N * 20 + " 64"); svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("role", "img"); svg.setAttribute("aria-label", "Разброс цен");
  bins.forEach((n, i) => {
    const r = document.createElementNS(NS, "rect"), h = n ? Math.max(3, (n / top) * 60) : 0;
    r.setAttribute("x", i * 20 + 2); r.setAttribute("y", 62 - h); r.setAttribute("width", 16); r.setAttribute("height", h); r.setAttribute("rx", 2);
    const from = lo + i * step, cheapBin = mid && from + step < mid * 0.95;
    r.setAttribute("class", cheapBin ? "bar cheap" : "bar");
    const t = document.createElementNS(NS, "title"); t.textContent = cash(from) + " – " + cash(from + step) + ": " + n; r.append(t);
    svg.append(r);
  });
  if (mid && mid > lo && mid < hi) {
    const x = ((mid - lo) / (hi - lo)) * N * 20, ln = document.createElementNS(NS, "line");
    ln.setAttribute("x1", x); ln.setAttribute("x2", x); ln.setAttribute("y1", 0); ln.setAttribute("y2", 64); ln.setAttribute("class", "mid");
    svg.append(ln);
  }
  const cap = el("figcaption");
  cap.append(el("span", null, cash(lo)), el("span", "mid-cap", mid ? "обычная цена " + cash(mid) : ""), el("span", null, cash(hi)));
  wrap.append(svg, cap);
  return wrap;
}

/* ---------- фильтры по найденному ---------- */
const PAGE = 12;
const SORTS = { cheap: "Сначала дешёвые", dear: "Сначала дорогие", fresh: "Сначала свежие", typical: "Ближе к обычной цене" };
const when = (l) => stamp(l.published_at) || (l.first_seen || 0) * 1000;
function selectBox(label, options, value, onchange) {
  const f = el("label", "fld"), s = el("select");
  Object.entries(options).forEach(([k, v]) => { const o = el("option", null, v); o.value = k; s.append(o); });
  s.value = value; s.onchange = () => onchange(s.value);
  f.append(el("span", null, label), s); return f;
}
/* с чего начинаются фильтры: только то, что назвали в самом запросе и в бюджете */
function startFilter(d) {
  const f = { min: "", max: d.budget || "", cond: d.condition || "", seller: "", photo: false, sort: home.order, src: "", shown: PAGE };
  if (d.price) { // «iphone 13 до 5 млн сум»: цену из запроса сразу ставим в фильтр, в валюте страницы
    const k = (home.rates[d.price.cur] || 0) / (home.rates[home.cur] || 1), round = (v) => String(Math.round(v * k));
    if (k && d.price.min) f.min = round(d.price.min);
    if (k && d.price.max) f.max = round(d.price.max);
  }
  return f;
}
function lotsBlock(d, pool, typical, markets) {
  home.only = null;
  const f = home.filter = startFilter(d);
  const box = el("div", "lotsbox"), bar = el("div", "filters"), info = el("p", "muted filters-info"), grid = el("div", "lots cards"), more = el("div", "more-row");
  const sign = curSign();
  const num = (label, key) => {
    const w = el("label", "fld"), i = el("input"); i.type = "number"; i.min = 0; i.step = "any"; i.placeholder = sign; i.inputMode = "decimal";
    i.oninput = () => { f[key] = i.value; f.shown = PAGE; draw(); };
    i.value = f[key];
    w.append(el("span", null, label), i); return w;
  };
  const hasCond = pool.some((l) => l.cond), hasSeller = pool.some((l) => l.is_business) && pool.some((l) => !l.is_business);
  bar.append(num("Цена от", "min"), num("до", "max"));
  if (hasCond || f.cond) bar.append(selectBox("Состояние", { "": "любое", new: "новое", used: "б/у" }, f.cond, (v) => { f.cond = v; f.shown = PAGE; draw(); }));
  if (hasSeller) bar.append(selectBox("Продавец", { "": "любой", private: "частное лицо", business: "магазин" }, "", (v) => { f.seller = v; f.shown = PAGE; draw(); }));
  if (markets.length > 1) {
    const opts = { "": "все" }; markets.forEach((m) => { opts[m.source] = m.title; });
    const pick = selectBox("Площадка", opts, "", (v) => { f.src = v; f.shown = PAGE; draw(); });
    bar.append(pick);
    home.only = (key) => { // из таблицы цен: та же площадка в фильтре и сразу к списку
      $("select", pick).value = f.src = key; f.shown = PAGE; draw();
      bar.scrollIntoView({ behavior: "smooth", block: "start" });
    };
  }
  bar.append(selectBox("Порядок", SORTS, f.sort, (v) => { f.sort = home.order = v; writeHash(); draw(); }));
  const photo = el("label", "check"), pi = el("input"); pi.type = "checkbox"; pi.onchange = () => { f.photo = pi.checked; f.shown = PAGE; draw(); };
  photo.append(pi, el("span", null, "только с фото")); bar.append(photo);
  const csv = button("quiet", "Скачать таблицей", () => download(d, picked()));

  const rate = () => home.rates[home.cur] || 1;
  function picked() {
    let lo = f.min === "" ? 0 : Number(f.min) * rate(), hi = f.max === "" ? Infinity : Number(f.max) * rate();
    if (lo > hi && hi > 0) [lo, hi] = [hi, lo]; // «от 50 000 до 10 000»: понимаем как бот, от меньшего к большему
    const out = pool.filter((l) => !isGone(l) && l.price_rub >= lo && l.price_rub <= hi && (!f.cond || !l.cond || l.cond === f.cond)
      && (!f.seller || (f.seller === "business") === !!l.is_business) && (!f.photo || (l.images || []).length) && (!f.src || l.source === f.src));
    const by = { cheap: (a, b) => a.price_rub - b.price_rub, dear: (a, b) => b.price_rub - a.price_rub, fresh: (a, b) => when(b) - when(a),
      typical: (a, b) => Math.abs(a.price_rub - (typical[a.source] || 0)) - Math.abs(b.price_rub - (typical[b.source] || 0)) }[f.sort];
    return out.sort(by);
  }
  function draw() {
    const list = picked(), show = list.slice(0, f.shown), all = pool.filter((l) => !isGone(l)).length; // скрытые руками не «не подошли»
    const note = d.mode === "flip" ? pickNote(markets, d) : () => "";
    grid.replaceChildren(...show.map((l) => {
      const card = lotCard(l, d.mode === "flip" && d.mixed ? 0 : typical[l.source]), text = note(l); // средняя по разным моделям одной вещи не мерка
      if (f.cond && !l.cond) $(".lot-actions", card).before(el("p", "lot-why", "Состояние не указано, спроси у продавца."));
      if (text) $(".lot-actions", card).before(el("p", "lot-why", text));
      return card;
    }));
    info.textContent = !all ? (d.budget ? "В этот бюджет ничего не укладывается." : "Показывать нечего.") : list.length === all ? "Показано " + show.length + " из " + all
      : list.length ? "Подходит " + list.length + " из " + all + ", показано " + show.length : "Под эти условия ничего не подходит. Ослабь фильтр.";
    more.replaceChildren(...(list.length > f.shown ? [button("btn", "Показать ещё", () => { f.shown += PAGE; draw(); })] : []));
  }
  const head = el("div", "filters-head"); head.append(info, viewSwitch(), csv);
  box.append(bar, head, grid, more); draw(); home.relist = draw;
  return box;
}

/* выгрузка того, что видно после фильтров: открывается в Excel и Numbers */
function download(d, list) {
  const cell = (v) => { const t = String(v ?? ""); return /[";\n]/.test(t) || /^[=+\-@]/.test(t) ? '"' + (/^[=+\-@]/.test(t) ? "'" : "") + t.replace(/"/g, '""') + '"' : t; };
  const rate = home.rates[home.cur] || 1, num = (v) => LANG === "ru" ? String(v ?? "").replace(".", ",") : v; // русский Excel ждёт запятую
  const marks = (l) => [l.copy ? tr("похоже на копию") : "", ...(l.flags || []).map((f) => tr(f.label))].filter(Boolean).join(", ");
  const rows = [["Название", "Цена, " + shownCur(), "Цена на площадке", "Валюта", "Площадка", "Город", "Состояние", "Пометки", "Ссылка"].map(tr)]
    .concat(list.map((l) => [l.title, Math.round(l.price_rub / rate), num(l.price), l.currency === "UYE" ? tr("у.е.") : l.currency, src(l.source).title, l.city,
      tr({ new: "новое", used: "б/у" }[l.cond] || ""), marks(l), l.url]));
  const blob = new Blob(["\ufeff" + rows.map((r) => r.map(cell).join(";")).join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = el("a"); a.href = URL.createObjectURL(blob); a.download = "lohvizor-" + d.query.replace(/[^\p{L}\p{N}]+/gu, "-").slice(0, 40) + ".csv";
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

const yearsNote = (d) => el("p", "note", "Тут машины " + d.years[0] + "-" + d.years[1] + " годов вместе. Допиши год, и обычная цена станет точнее.");
/* телефон с крупным шрифтом: цена шире экрана растягивала всю страницу */
function fitPrice() {
  const price = $("#home-result .answer strong"); if (!price) return;
  for (let size = 42; size > 16 && price.offsetWidth > price.parentElement.clientWidth; size -= 2) price.style.fontSize = size + "px"; // системное увеличение шрифта в расчёт не попадает, поэтому меряем
}
function renderHome(d) {
  if (d.mixed) d.links = []; // разные модели вместе: разница их средних цен не прибыль
  const box = $("#home-result"); box.innerHTML = "";
  // рядом с оригиналом в выдаче попадаются копии: помечаем их, чтобы цена не читалась как оригинальная
  d.markets.forEach((m) => (m.items || []).forEach((i) => { i.copy = !!m.copy_rub && (i.price_rub || 0) <= m.copy_rub; }));
  if (d.city && !$("#home-city").value.trim()) { $("#home-city").value = d.city; $("#home-city").dataset.auto = "1"; } // город взят из запроса: на следующий поиск не остаётся
  const found = d.markets.filter((m) => m.count), total = found.reduce((n, m) => n + m.count, 0), lost = missing(d);
  home.filter = startFilter(d); // от прошлого поиска ничего не остаётся
  if (!total) {
    const e = el("div", "nothing"), silent = d.markets.length && d.markets.every((m) => m.error || m.closed); // никто не ответил: запрос тут ни при чём
    const mute = d.markets.filter((m) => m.error && !m.closed && !m.old_at && !src(m.source).shop).map((m) => m.title); // промолчала доска объявлений, а не один из магазинов
    if (silent && d.markets.every((m) => m.closed)) e.append(el("h2", null, "Сюда программы не пускают"), // повтор не поможет, и обещать его нельзя
      el("p", null, d.markets.map((m) => m.title).join(", ") + ": смотреть можно только самому в браузере. Отметь соседнюю страну или другие площадки."));
    else if (silent) e.append(el("h2", null, "Площадки сейчас не отвечают"), el("p", null, "Повтори поиск через несколько минут или отметь другие площадки."));
    else if (mute.length) e.append(el("h2", null, "Не ответили: " + mute.join(", ")), el("p", null, "Поэтому и пусто: на остальных площадках такого сейчас нет. Повтори поиск через минуту."),
      button("btn", "Повторить поиск", () => runSearch()));
    else if (d.markets.some((m) => m.others)) e.append(el("h2", null, "Самих приставок нет, только игры и аксессуары"),
      el("p", null, d.markets.filter((m) => m.others).map((m) => m.title + ": " + m.others).join(" · ")),
      el("p", null, "Их цены с ценой приставки не сравнить, поэтому они не показаны. Отметь больше стран или площадок. Если нужна игра, напиши её название."));
    else e.append(el("h2", null, "По запросу «" + d.query + "» ничего не нашлось"),
      el("p", null, d.city ? "В городе «" + d.city + "» объявлений нет. Убери город или выбери его из подсказки: так он называется на площадке."
        : /[а-яё]/i.test(d.query) && d.markets.every((m) => !RUSSIAN_LANDS.includes(m.country)) ? "Здесь пишут на местном языке или по-английски. Напиши запрос так же, например «bike» вместо «велосипед»." : "Напиши короче или латиницей, например «iphone 13» вместо полного названия. Или отметь больше стран."));
    if (d.price_left) e.append(el("p", null, "Не понял цену «" + d.price_left + "» и искал её как слова. Напиши так: до 5 млн сум."));
    if (lost) e.append(lost);
    if (d.city && d.cities.length) {
      const near = el("div", "examples"); near.append(el("span", null, "Есть в других местах:"));
      d.cities.forEach((c) => near.append(button("", c, () => { $("#home-city").value = c; delete $("#home-city").dataset.auto; runSearch(); }))); e.append(near);
    }
    box.append(e, watchBox(d)); return;
  }
  if (d.price_unknown) box.append(el("p", "note", "Курса " + d.price_unknown + " нет, поэтому цена из запроса не учтена. Впиши её в фильтр ниже в рублях."));
  const typical = Object.fromEntries(found.map((m) => [m.source, m.median_rub]));
  const early = lost && d.markets.some((m) => m.partial || m.old_at); // показано не всё или старое: об этом говорим до объявлений, а не под ними
  if (early) { lost.querySelectorAll("p").forEach((p) => { p.className = "note"; }); box.append(lost); }
  if (d.mode === "resell") {
    live(box, ["shipping", "duty", "fees", "reserve"], () => {
    const box = el("div");
    const pays = d.links.filter((x) => (!d.buy || x.buy === d.buy) && (!d.sell || x.sell === d.sell)).map((x) => ({ ...x, deal: net(x.deal) })).filter((x) => x.deal.profit_rub > 0);
    const good = pays.filter((x) => x.deal.profit_rub >= inRub(d.gain || 0) && x.deal.margin * 100 >= (d.margin || 0))
      .sort((a, b) => a.doubtful - b.doubtful || b.deal.profit_rub - a.deal.profit_rub).slice(0, 3);
    box.append(el("h2", null, good.length ? "Где выгодно перепродать" : "Сейчас перепродавать невыгодно"));
    if (good.length) {
      const g = el("div", "deals"); good.forEach((x, i) => g.append(resellCard(x, !i))); box.append(g);
      box.append(el("p", "muted", "Это оценка по ценам из объявлений. Продать обычно получается дешевле, поэтому сначала проверь спрос."
        + (costs.on.some((k) => ["shipping", "duty"].includes(k)) && good.some((x) => !x.deal.route) ? " Средние доставка и пошлина примерные: перед сделкой проверь тариф и правила ввоза." : "")));
    } else if (pays.length) box.append(el("p", null, "Выгодное есть, но меньше, чем ты задал. Снизь прибыль или маржу."));
    else if (found.length > 1 && d.mixed) box.append(el("p", null, "Тут разные модели вместе, поэтому прибыль не считаю. Напиши модель, например «jbl flip 6» вместо «колонка»."));
    else if (found.length > 1 && !d.links.length) box.append(el("p", null, "На двух площадках сразу мало объявлений с одинаковой памятью и состоянием, поэтому прибыль не считаю. Допиши память, например «iphone 13 128», или отметь больше площадок."));
    else box.append(el("p", null, found.length < 2 ? "Объявления нашлись только в одной стране, сравнить не с чем." : (costs.on.length ? "Выбранные расходы съедают всю разницу. Сними лишние галочки или попробуй другой товар." : "Цены почти одинаковые, разницы нет. Попробуй другой товар.")));
    return [box];
    });
    box.append(el("h2", null, "Цены по странам"), priceTable(d));
    if ((d.years || []).length) box.append(yearsNote(d));
  } else {
    const best = Math.min(...found.map((m) => m.min_rub));
    const s = el("div", "answer");
    const solid = found.filter((m) => m.count >= 5), low = (solid.length ? solid : found).slice().sort((a, b) => a.median_rub - b.median_rub)[0];
    const abroad = new Set(found.map((m) => m.country)).size > 1; // по двум-трём объявлениям цену не судим
    const vague = d.mode === "flip" && d.mixed; // общая цена по разным моделям здесь только сбивает
    if (!vague) s.append(el("p", null, found.length === 1 ? "Обычно стоит" : abroad ? "Дешевле всего обычно в стране: " + place(low.source) : "Дешевле всего обычно на площадке: " + low.title),
      el("strong", null, cash(low.median_rub)));
    if ((d.years || []).length) s.append(yearsNote(d));
    s.append(el("p", null, "Нашёл " + many(total, "объявление", "объявления", "объявлений") + ", самое дешёвое за " + cash(best) + "."));
    const first = cheapest(found.flatMap((m) => m.items || []));
    if (first) s.append(outLink("cell-link", "Открыть самое дешёвое", first.url));
    if (vague) s.append(el("p", "muted", "Модели разные, поэтому каждую сравниваю только с такой же."));
    else if (d.mixed) s.append(el("p", "note", "Это средняя цена по разным моделям. Напиши модель, и она будет точной."));
    box.append(s); home.usual = low.median_rub;
    if (d.mode === "flip") { home.relist = null; live(box, ["shipping", "fees", "reserve"], () => { home.relist?.(); return [flipBlock(found, d)]; }); if (found.some((m) => (m.repairs || []).length)) box.append(repairBlock(found)); }
    if (found.length > 1) box.append(priceTable(d));
  }
  const top = d.links.map((x) => ({ buy: x.buy, ...net(x.deal) })).sort((a, b) => b.profit_rub - a.profit_rub)[0];
  const from = d.mode === "resell" && top?.profit_rub > 0 ? found.filter((m) => m.source === top.buy) : found;
  const pool = from.flatMap((m) => m.items);
  if (d.mode !== "resell" && pool.length >= 6) box.append(spread(pool, d.mode === "flip" && d.mixed ? 0 : home.usual));
  box.append(el("h2", null, d.mode === "resell" ? "Что можно купить: " + from.map((m) => m.title).join(", ") : d.mode === "flip" ? "Все найденные объявления" : "Объявления"));
  if (d.mode === "flip") box.append(el("p", "muted", "Это просто список с сайта, без расчёта прибыли. Выгодное показано выше."));
  box.append(lotsBlock(d, pool, typical, from));
  if (lost && !early) box.append(lost);
  if (PHONE) requestAnimationFrame(fitPrice);
  if (d.no_color) box.append(el("p", "muted", "Цвет в названии пишут не все. Объявлений без цвета: " + d.no_color + ". Смотри на фото."));
  box.append(watchBox(d));
}

/* ---------- сохранённое ---------- */
function autoBox() {
  const l = el("label", "check auto"), i = el("input"), t = el("span", null, "Включать Lot(h)vizor вместе с компьютером, чтобы бот работал сам");
  i.type = "checkbox"; i.disabled = true; l.append(i, t);
  const note = el("p", "muted", "Бот пишет, пока компьютер включён и не спит. Как сделать, чтобы он работал круглосуточно, написано в «Помощи».");
  api("/api/autostart").then((r) => { i.checked = r.on; i.disabled = false; }).catch((e) => { note.textContent = "Автозапуск недоступен: " + e.message; });
  i.onchange = async () => {
    i.disabled = true;
    try { await api("/api/autostart", { method: "POST", body: JSON.stringify({ on: i.checked }) }); note.textContent = i.checked ? "Включил. После перезагрузки компьютера программа запустится сама." : "Выключил. Теперь запускай программу с ярлыка."; }
    catch (e) { i.checked = !i.checked; note.textContent = "Не получилось: " + e.message; }
    i.disabled = false;
  };
  const box = el("div"); box.append(l, note, digestBox(), newsBox()); return box;
}
function digestBox() {
  const l = el("label", "check auto"), i = el("input");
  i.type = "checkbox"; i.disabled = true; l.append(i, el("span", null, "Присылать утром сводку: выгодное за сутки, что подешевело, что залежалось"));
  api("/api/digest").then((r) => { i.checked = r.on; i.disabled = false; }).catch((e) => console.warn(e));
  i.onchange = async () => {
    i.disabled = true;
    try { await api("/api/digest", { method: "POST", body: JSON.stringify({ on: i.checked }) }); } catch (e) { i.checked = !i.checked; console.warn(e); }
    i.disabled = false;
  };
  return l;
}
function newsBox() {
  const l = el("label", "check auto"), i = el("input");
  i.type = "checkbox"; i.disabled = true; l.append(i, el("span", null, "Сообщать о новых версиях"));
  api("/api/update").then((r) => { i.checked = r.on; i.disabled = false; }).catch((e) => console.warn(e));
  i.onchange = async () => {
    i.disabled = true;
    try { drawUpdate(await api("/api/update", { method: "POST", body: JSON.stringify({ on: i.checked }) })); }
    catch (e) { i.checked = !i.checked; console.warn(e); }
    i.disabled = false;
  };
  return l;
}
/* новая версия: ставится только по кнопке, а где не выйдет, остаётся ссылка на файл */
const NEWS_AGAIN = 6 * 3600 * 1000;
function drawUpdate(u) {
  const box = $("#update"); box.hidden = !u.version || u.hidden;
  if (box.hidden) return;
  const text = el("div"); text.append(el("strong", null, "Вышла версия " + u.version), ...(u.stuck ? [el("p", "note", "Прошлый раз обновление не встало: программа не закрылась за две минуты. Закрой её совсем и попробуй ещё раз.")] : []), el("p", "muted", "У тебя " + u.current + (u.can ? ". Настройки и база сохранятся." : ". Поставь новую поверх, настройки и база сохранятся.")));
  const install = button("btn", "Обновить", async () => {
    const say = (t) => { $("p.muted", text).textContent = t; };
    const links = (hide) => box.querySelectorAll("button, a").forEach((b) => { b.hidden = hide; });
    links(true); say("Качаю…"); if (PHONE) window.Phone.awake(true); // погасший экран оборвал бы скачивание
    try {
      await watchJob((await api("/api/update/install", { method: "POST" })).job, (j) => { if (j.log.length) say(j.log.slice(-1)[0]); });
      if (PHONE) { window.Phone.install(); links(false); say("Телефон спросит, обновить ли приложение. Настройки и база сохранятся."); }
      else say("Ставлю. Окно закроется и откроется само, это займёт до двух минут.");
    } catch (e) { links(false); install.replaceWith(outLink("btn", "Скачать", u.file)); say("Не обновилось: " + e.message); }
    if (PHONE) window.Phone.awake(false);
  });
  box.replaceChildren(text, u.can ? install : outLink("btn", "Скачать", u.file), outLink("quiet", "Что нового", u.page), button("quiet", "Пропустить", async () => {
    box.hidden = true;
    try { await api("/api/update", { method: "POST", body: JSON.stringify({ skip: u.version }) }); } catch (e) { console.warn(e); }
  }));
}
const checkUpdate = () => api("/api/update").then(drawUpdate).catch((e) => console.warn(e)); // нет сети: молчим
$("#btn-check-update").onclick = async (e) => {
  const b = e.currentTarget, note = $("#update-note"); b.disabled = true; note.textContent = "Проверяю…";
  try {
    const u = await api("/api/update", { method: "POST", body: JSON.stringify({ check: true }) });
    drawUpdate(u);
    note.textContent = u.failed ? "Не получилось спросить GitHub. Проверь интернет и попробуй позже." : u.version ? "Вышла версия " + u.version : "У тебя последняя версия: " + u.current;
    if (u.version && !u.failed) { $("#drawer").classList.remove("open"); $("#update").scrollIntoView({ block: "center" }); $("#update .btn")?.focus(); }
  } catch (err) { note.textContent = "Не получилось: " + err.message; }
  b.disabled = false;
};

const STEP = { work: "Присматриваюсь", bought: "Куплено", sold: "Продано" };
async function loadSaved() {
  const box = $("#saved"); box.innerHTML = "";
  let watches, deals, off;
  try { [watches, deals, off] = await Promise.all([api("/api/watch"), api("/api/deals"), api("/api/hidden")]); }
  catch (e) { box.append(el("p", null, "Не загрузилось: " + e.message)); return; }
  if (!PHONE || PHONE_LOOKS) box.append(el("h2", null, PHONE ? "Слежу" : "Бот следит"));
  if (watches.length) box.append(notesBox());
  if (!watches.length && (!PHONE || PHONE_LOOKS)) box.append(el("p", "muted", home.bot.ready ? "Пока ни за чем. Найди товар и нажми «Следить» под результатами." : "Подключи бота, и он будет писать о новых объявлениях."));
  if (!home.bot.ready && !PHONE) box.append(connectBox());
  watches.forEach((w) => {
    const r = el("div", "saved-row"), t = el("div");
    const terms = [w.sources.map(srcTitle).join(", ")];
    const money = (v) => plain(v, w.price_cur);
    if (w.price_min && w.price_max) terms.push(money(w.price_min) + " – " + money(w.price_max));
    else if (w.price_max) terms.push("до " + money(w.price_max)); else if (w.price_min) terms.push("от " + money(w.price_min));
    if (w.swap) terms.unshift("обмен, отдаю: " + w.swap);
    if (w.gain) terms.unshift("охота, прибыль от " + money(w.gain));
    if (w.condition) terms.push({ new: "новое", used: "б/у" }[w.condition]);
    if (w.private_only) terms.push("только частники");
    if (!w.active) terms.push("на паузе");
    t.append(el("strong", null, w.query + (w.city ? ", " + w.city : "")), el("p", "muted", terms.join(" · ")));
    r.append(t, button("quiet", "Не следить", async (ev) => { ev.target.disabled = true; try { await api("/api/watch/" + w.id, { method: "DELETE" }); } catch (e) { console.warn(e); } loadSaved(); }));
    box.append(r);
  });
  if (!PHONE) box.append(autoBox());
  box.append(el("h2", null, "Сохранённые объявления"));
  const mine = deals.filter((d) => d.status === "work");
  if (!mine.length) box.append(el("p", "muted", "Здесь появятся объявления, которые ты сохранишь."));
  mine.forEach((d) => {
    const r = el("div", "saved-row"), t = el("div"), act = el("div", "saved-act");
    const info = [STEP[d.status]];
    if (d.buy_rub) info.push("куплено за " + cash(d.buy_rub)); else if (d.price_rub) info.push("цена " + cash(d.price_rub));
    if (d.sell_rub && d.buy_rub) info.push("продано за " + cash(d.sell_rub) + ", разница " + cash(d.sell_rub - d.buy_rub));
    if (d.first_price && d.price && d.price < d.first_price * 0.98) info.push("подешевело на " + pct(1 - d.price / d.first_price));
    else if (d.first_price && d.price && d.price > d.first_price * 1.02) info.push("подорожало на " + pct(d.price / d.first_price - 1));
    const pic = outLink("saved-pic", "", d.url); pic.tabIndex = -1; pic.setAttribute("aria-hidden", "true");
    if ((d.images || [])[0]) pic.style.backgroundImage = cssUrl(d.images[0]);
    r.append(pic);
    t.append(outLink("saved-link", d.title || d.uid, d.url), el("p", "muted", info.join(", ")));
    const set = async (status, price) => {
      try { await api("/api/listing/" + encodeURIComponent(d.uid) + "/status", { method: "POST", body: JSON.stringify({ status, price_rub: price || null }) }); loadSaved(); }
      catch (e) { t.lastChild.textContent = "Не сохранилось: " + e.message; }
    };
    const next = d.status === "work" ? ["bought", "Купил"] : d.status === "bought" ? ["sold", "Продал"] : null;
    if (next) act.append(button("btn", next[1], () => {
      const f = el("form", "saved-act"), i = el("input"); i.type = "number"; i.min = 1; i.step = "any"; i.required = true;
      i.placeholder = "За сколько, " + curSign(); i.setAttribute("aria-label", i.placeholder);
      const ok = el("button", "btn", "Готово"); f.append(i, ok);
      f.onsubmit = (ev) => { ev.preventDefault(); set(next[0], Number(i.value) * (home.rates[home.cur] || 1)); };
      act.replaceWith(f); i.focus();
    }));
    act.append(button("quiet", "Убрать", () => set("dropped")));
    r.append(t, act); box.append(r);
  });
  if (off.length) {
    const d = el("details", "repair"); d.append(el("summary", null, "Скрытое: " + off.length));
    off.forEach((x) => {
      const r = el("div", "saved-row"), t = el("div");
      t.append(x.url ? outLink("", x.name || "объявление", x.url) : el("strong", null, x.name || (x.kind === "seller" ? "продавец без имени" : "объявление")),
        el("p", "muted", (x.kind === "seller" ? "все объявления продавца" : "одно объявление") + " · " + srcTitle(x.source)));
      r.append(t, button("quiet", "Вернуть", async (ev) => {
        ev.target.disabled = true;
        try { await api("/api/hidden/restore", { method: "POST", body: JSON.stringify({ key: x.key }) }); gone.delete(x.key); r.remove(); }
        catch (e) { ev.target.disabled = false; ev.target.textContent = "Ещё раз"; }
      })); d.append(r);
    });
    box.append(d);
  }
}

/* ---------- шапка ---------- */
/* 1 $ = 12 071 сум, но 1 000 сум = 6,9 ₽: мелкие валюты показываем за 10, 100 или 1000 */
function renderRates() {
  const pick = $("#home-cur");
  const codes = Object.keys(home.rates).sort((a, b) => currencyName(a).localeCompare(currencyName(b), LANG));
  if (pick.options.length < 2) codes.forEach((c) => { const o = el("option", null, currencyName(c)); o.value = c; pick.append(o); });
  pick.title = "Сейчас: " + currencyName(home.cur);
  pick.value = home.pref;
  const t = $("#rates-table"), base = home.rates[home.cur]; t.innerHTML = "";
  codes.filter((c) => c !== home.cur).forEach((c) => {
    const tr = el("tr"), one = home.rates[c] && base ? home.rates[c] / base : 0;
    let n = 1; while (one && one * n < 1 && n < 1e6) n *= 10;
    tr.append(el("th", null, currencyName(c)), el("td", null, n.toLocaleString(LOCALE) + " " + CUR_SIGN[c]),
      el("td", null, one ? "= " + (one * n).toLocaleString(LOCALE, { maximumFractionDigits: one * n < 100 ? 2 : 0 }) + " " + curSign() : "нет курса"));
    t.append(tr);
  });
}
document.addEventListener("click", (e) => { document.querySelectorAll(".rates[open]").forEach((d) => { if (!d.contains(e.target)) d.removeAttribute("open"); }); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") document.querySelectorAll(".rates[open]").forEach((d) => d.removeAttribute("open")); });
function applyState(s) {
  document.querySelectorAll(".app-version").forEach((p) => { p.textContent = "Версия " + s.version; });
  loadCosts(s.econ || {}); refreshMoney(() => { home.rates = s.rub_per || {}; }); home.bot = s.bot || {};
  renderRates();
  const b = $("#bot-badge");
  b.textContent = !home.bot.ready ? "Бот не подключён" : home.bot.running ? "Бот работает" : "Бот остановлен";
  b.className = "badge " + (home.bot.ready && home.bot.running ? "ok" : "");
}
$("#home-cur").onchange = (e) => {
  home.pref = e.target.value;
  refreshMoney(() => { home.cur = home.pref || state.sources.find((s) => s.country === home.country)?.currency || "RUB"; });
  renderRates(); if (home.last) renderHome(home.last);
  if (home.redrawCat) home.redrawCat();
  const at = document.querySelector(".view.active").id, load = { "view-feed": loadFeed, "view-deals": loadDeals, "view-saved": loadSaved, "view-stock": loadStock, "view-shops": loadShops, "view-routes": loadRoutes, "view-demand": loadDemand, "view-swap": loadSwap }[at];
  if (load) load(); // открытая вкладка сразу в новой валюте
  api("/api/settings", { method: "POST", body: JSON.stringify({ cur: home.pref }) }).catch((err) => { $("#home-status").textContent = "Валюта не запомнилась: " + err.message; });
};
$("#lang").onchange = async (e) => {
  saved("lang", e.target.value);
  try { await api("/api/settings", { method: "POST", body: JSON.stringify({ lang: e.target.value }) }); } catch (err) { console.warn(err); }
  location.reload();
};
$("#home-country").onchange = (e) => {
  home.picked = true; if (e.target.value !== home.country) forgetCountry(); setCountry(e.target.value); fillCatSources(); $("#cat-source").onchange(); if ($("#view-feed").classList.contains("active")) loadFeed();
  api("/api/settings", { method: "POST", body: JSON.stringify({ home: e.target.value }) }).catch((err) => { $("#home-status").textContent = "Страна не запомнилась: " + err.message; });
};
$("#home-city").addEventListener("input", (e) => { delete e.target.dataset.auto; });
$("#home-city").onfocus = async () => {
  try { const names = await api("/api/cities?sources=" + chosen().join(",")); $("#city-list").replaceChildren(...names.map((n) => { const o = el("option"); o.value = n; return o; })); }
  catch (e) { console.warn(e); } // без подсказок город можно вписать руками
};
$("#modes").onclick = (e) => { const b = e.target.closest("button"); if (b && !(home.busy && b.dataset.mode === home.mode)) setMode(b.dataset.mode); };
function go() {
  if (PHONE) document.activeElement?.blur(); // клавиатура закрывала ответ
  return runSearch();
}
$("#home-form").onsubmit = (e) => { e.preventDefault(); go(); };
document.addEventListener("keydown", (e) => { // «/» ставит курсор в поиск, как на больших сайтах
  if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "")) return;
  const q = $("#home-q"); if (!q.offsetParent) return;
  e.preventDefault(); q.focus(); q.select();
});
$("#examples").onclick = (e) => { const b = e.target.closest("button"); if (b) { $("#home-q").value = b.textContent; go(); } };
$("#btn-off").onclick = async () => {
  if (!confirm(tr("Выключить Lot(h)vizor? Бот тоже перестанет следить за объявлениями."))) return;
  try {
    await api("/api/shutdown", { method: "POST", headers: { "Content-Type": "application/json", "X-Lohvizor": "1" } });
    clearInterval(stateTimer);
    document.body.innerHTML = '<div class="off"><h1>Lot(h)vizor выключен</h1><p>Окно можно закрыть. Чтобы включить снова, щёлкни по ярлыку Lot(h)vizor.</p></div>';
  } catch (e) { alert(tr("Не получилось выключить: " + e.message)); }
};

/* ---------- старт ---------- */
const TABS = new Set([...document.querySelectorAll(".tab[data-view]")].map((t) => t.dataset.view)); // новая вкладка попадёт сюда сама
/* ссылка на вкладку и на поиск: #q=iphone+13&mode=resell и #markets. И при старте, и по хешмену,
   иначе переход по ссылке внутри открытой страницы ничего не делал */
/* адрес хранит запрос, режим и порядок: ссылку можно открыть заново */
function writeHash() {
  const q = home.last && home.asked; // то, что вписали, вместе с ценой и городом
  if (!q) return;
  const link = new URLSearchParams({ q });
  if (home.mode !== "buy") link.set("mode", home.mode);
  if (home.mode === "flip" ? home.sort !== "profit" : home.order !== "cheap") link.set("sort", home.mode === "flip" ? home.sort : home.order);
  home.link = "#" + link.toString();
  if ($("#view-home").classList.contains("active")) history.replaceState(null, "", home.link); // уже ушли на другую вкладку: её адрес не трогаем
}
/* вкладку выбрал человек: она остаётся в адресе, «Назад» вернёт к прежней, а перезагрузка откроет её же */
let quiet = false;
function tabHash(view) {
  const hash = view === "home" ? home.link : "#" + view;
  if (!quiet && location.hash !== hash) history.pushState(null, "", hash || location.pathname + location.search);
}
function openTab(view) { quiet = true; try { document.querySelector('.tab[data-view="' + view + '"]').click(); } finally { quiet = false; } }
document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => { tabHash(t.dataset.view); if (PHONE) t.scrollIntoView({ inline: "center", block: "nearest" }); }));
function applyHash() {
  const link = new URLSearchParams(location.hash.slice(1)), mode = link.get("mode"), sort = link.get("sort");
  if (home.last && location.hash === home.link) { openTab("home"); return; } // «Назад» к уже найденному: второй раз не ищем
  if (link.get("q")) {  // поиск разбираем первым: «#q=…» не вкладка
    if (FLIP_SORTS[sort]) home.sort = sort;
    const want = ["resell", "flip"].includes(mode) ? mode : "buy"; if (want !== home.mode) setMode(want); // тот же режим: отмеченные площадки остаются
    openTab("home"); // «Назад» из другой вкладки возвращает к поиску
    $("#home-q").value = link.get("q").slice(0, 100); runSearch(want === "flip" ? "" : sort);
  } else if (TABS.has(location.hash.slice(1))) {
    openTab(location.hash.slice(1));
  } else if (!location.hash) openTab("home");
}
window.addEventListener("hashchange", applyHash);
(async () => {
  try {
    $("#lang").value = LANG;
    await languageReady;
    await loadSources();
    const sel = $("#home-country"), codes = [...new Set(state.sources.map((s) => s.country))];
    codes.sort((a, b) => countryName(a).localeCompare(countryName(b), LANG));
    codes.forEach((c) => { const o = el("option", null, countryName(c)); o.value = c; sel.append(o); });
    codes.forEach((c) => state.sources.filter((s) => s.country === c && !s.shop).forEach((s) => {
      const l = el("label", "chip board"), i = el("input"); i.type = "checkbox"; i.value = s.key; i.onchange = () => { home.touched = true; showTowns(); };
      l.append(i, el("span", null, countryName(c)), el("small", null, s.title)); $("#boards-more").append(l);
    }));
    const shops = state.sources.filter((s) => s.shop); // магазины живут отдельной группой: у них нет города
    shops.forEach((s) => {
      const l = el("label", "chip board shop"), i = el("input"); i.type = "checkbox"; i.value = s.key; i.onchange = () => { home.touched = true; home.touchedShops = true; };
      l.append(i, el("span", null, s.title), el("small", null, countryName(s.country))); $("#boards-shops").append(l);
    });
    const s = await api("/api/state"); home.pref = s.cur || ""; applyState(s);
    if (s.lang !== LANG) api("/api/settings", { method: "POST", body: JSON.stringify({ lang: LANG }) }).catch(() => {});
    setMode("buy");
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    $("#country-hint").textContent = (zone === "Europe/Istanbul" ? "Похоже, ты в Турции: её площадки закрыты для программ. " : "Для твоей страны площадок пока нет. ")
      + "Отметь ниже, где искать, или выбери страну справа вверху.";
    // пока грузилось, страну могли уже выбрать руками: её не перебиваем
    setCountry(home.picked ? home.country : s.home || HERE[zone] || "");
    // страну угадали по часам: сервер, сводка и бот должны считать в тех же деньгах, что и страница
    if (!home.picked && !s.home && home.country) api("/api/settings", { method: "POST", body: JSON.stringify({ home: home.country }) }).catch(() => {});
    pickDir(...savedPair(), false); loadDeals();
    showRecent();
    applyHash();
    checkUpdate(); setInterval(checkUpdate, NEWS_AGAIN);
  } catch (e) { $("#home-status").textContent = "Программа не отвечает: " + e.message + (PHONE ? ". Закрой приложение и открой снова." : ". Запусти её с ярлыка и обнови страницу."); }
})();

/* ---------- склад ---------- */
const inRub = (v) => Number(v) * (home.rates[home.cur] || 1);
function sumForm(hint, done) {
  const f = el("form", "saved-act"), i = el("input"), ok = el("button", "btn", "Готово"); i.type = "number"; i.min = 0; i.step = "any"; i.required = true;
  i.placeholder = hint + ", " + curSign(); i.setAttribute("aria-label", i.placeholder); f.append(i, ok);
  f.onsubmit = (ev) => { ev.preventDefault(); done(inRub(i.value)); };
  return f;
}
/* объявление для своей вещи: человек отвечает на четыре вопроса, текст собирается сам и остаётся в его руках */
const RUSSIAN_LANDS = ["RU", "UZ", "KZ", "KG", "TJ", "UA", "AM", "GE"];
async function advertBox(x) {
  const d = await api("/api/stock/" + encodeURIComponent(x.uid) + "/advert"), box = el("div", "advert"), ru = RUSSIAN_LANDS.includes(src(d.source).country);
  const fld = (label, i) => { const l = el("label", "fld"); l.append(el("span", null, label), i); return l; };
  const state = el("select"), kit = el("input"), flaws = el("input"), why = el("input"), title = el("input"), text = el("textarea"), ask = el("div", "advert-ask"), note = el("p", "muted");
  const STATES = [["Хорошее, есть следы использования", "Good, signs of use"], ["Как новое", "Like new"], ["Рабочее, внешне потрёпано", "Works, looks worn"], ["Новое, не пользовались", "New, unused"], ["Под ремонт", "For repair"]];
  STATES.forEach(([r, e]) => { const o = el("option", null, r); o.value = ru ? r : e; state.append(o); });
  kit.placeholder = "коробка, зарядка, чек"; flaws.placeholder = "царапина на крышке"; why.placeholder = "купил новый";
  [kit, flaws, why].forEach((i) => { i.maxLength = 200; }); title.value = d.title; title.maxLength = 50; text.rows = 9;
  let touched = false; text.oninput = () => { touched = true; };
  const build = () => {
    if (touched) return;
    const v = (i) => i.value.trim(), say = (r, e) => (ru ? r : e);
    text.value = [v(title) + ".", say("Состояние: ", "Condition: ") + state.value.toLowerCase() + ".",
      v(flaws) && say("Недостатки: ", "Flaws: ") + v(flaws) + ".", v(kit) && say("В комплекте: ", "Included: ") + v(kit) + ".",
      v(why) && say("Почему продаю: ", "Reason for selling: ") + v(why) + ".",
      say("Можно проверить при встрече.", "You can check it when we meet."), d.city && say("Город: ", "City: ") + d.city + "."].filter(Boolean).join("\n");
  };
  [state, kit, flaws, why, title].forEach((i) => { i.oninput = i.onchange = build; }); build();
  ask.append(fld("Состояние", state), fld("Недостатки", flaws), fld("В комплекте", kit), fld("Почему продаю", why)); title.className = "advert-title";
  const prices = el("div", "stock-sum"), tile = (name, value, hint) => { const t = el("div"); t.append(el("span", "muted", name), el("strong", null, cash(value)), el("span", "muted", hint)); prices.append(t); };
  if (d.fair_rub) {
    tile("Поставь", d.start_rub, "с запасом на торг"); tile("Отдавай за", d.fair_rub, "обычная цена"); tile("Чтобы ушло быстро", d.quick_rub, "дешевле большинства");
    note.textContent = "Посчитано по похожим объявлениям: " + d.count + ".";
  } else note.textContent = "Похожих объявлений мало, цену не посоветую. Найди такой товар в «Поиске», и она появится.";
  const copy = (label, from) => { const b = button("quiet", label, async () => { try { await navigator.clipboard.writeText(from.value); b.textContent = "Скопировано"; } catch (e) { from.focus(); from.select(); } setTimeout(() => { b.textContent = tr(label); }, 1500); }); return b; };
  const acts = el("div", "saved-act"); acts.append(copy("Скопировать название", title), copy("Скопировать текст", text), button("quiet", "Закрыть", () => box.remove()));
  box.append(el("h3", null, "Объявление о продаже"), prices, note, ask, fld("Название", title), fld("Текст, можно править", text));
  if (d.fair_rub && (x.buy_rub || 0) + (x.extra_rub || 0) > d.quick_rub) note.after(el("p", "note", "Ты вложил " + cash((x.buy_rub || 0) + (x.extra_rub || 0)) + ": при быстрой продаже уйдёшь в минус."));
  if (d.topics.length) { const p = el("p", "muted", "В похожих объявлениях пишут: "); d.topics.forEach((k, i) => { if (i) p.append(", "); p.append(el("span", null, k)); }); p.append("."); box.append(p); }
  box.append(el("p", "muted", "Фото сделай сам: чужие снимки отпугивают покупателей."), acts);
  return box;
}
async function loadStock() {
  const box = $("#stock"); let d;
  try { d = await api("/api/stock"); } catch (e) { box.replaceChildren(el("p", null, "Не загрузилось: " + e.message)); return; }
  const s = d.summary, top = el("div", "stock-sum"); box.replaceChildren(el("h2", null, "Мой склад"), top);
  const tile = (title, value, note) => { const t = el("div"); t.append(el("span", "muted", title), el("strong", null, value)); if (note) t.append(el("span", "muted", note)); top.append(t); };
  tile("Сейчас в товаре", cash(s.invested_rub), many(s.count, "вещь", "вещи", "вещей"));
  tile("Заработано за 30 дней", cash(s.month_rub));
  tile("Заработано всего", cash(s.earned_rub), s.sold ? "продано: " + s.sold + (s.margin == null ? "" : s.margin < 0 ? ", в минус на " + pct(-s.margin) : ", " + pct(s.margin) + " сверху") : "");
  if (s.days != null) tile("Обычно продаёшь за", s.days ? many(s.days, "день", "дня", "дней") : "меньше дня");
  if (s.told) tile("Прогноз сбылся на", pct(s.got_rub / s.plan_rub), "обещал " + cash(s.plan_rub) + ", вышло " + cash(s.got_rub));
  if (s.stale) box.append(el("p", "note", "Залежалось: " + s.stale + ". Деньги в этих вещах не работают, попробуй снизить цену."));
  const row = (x) => {
    const r = el("div", "saved-row"), t = el("div"), act = el("div", "saved-act"), info = [];
    if (x.buy_rub) info.push("куплено за " + cash(x.buy_rub)); if (x.extra_rub) info.push("вложено " + cash(x.extra_rub));
    if (x.status === "sold") { if (x.sell_rub) info.push("продано за " + cash(x.sell_rub)); if (x.plan_rub) info.push("прогноз был " + cash(x.plan_rub)); info.push(x.days ? "ушло за " + many(x.days, "день", "дня", "дней") : "ушло в тот же день"); }
    else { info.push(x.days ? "лежит " + many(x.days, "день", "дня", "дней") : "куплено сегодня"); if (x.now_rub) info.push("похожие сейчас по " + cash(x.now_rub)); }
    const pic = outLink("saved-pic", "", x.url); pic.tabIndex = -1; pic.setAttribute("aria-hidden", "true"); if ((x.images || [])[0]) pic.style.backgroundImage = cssUrl(x.images[0]);
    t.append(x.url ? outLink("saved-link", x.title || x.uid, x.url) : el("strong", "saved-link own", x.title || x.uid), el("p", "muted", info.join(" · ")));
    if (x.profit_rub != null) t.append(el("p", x.profit_rub >= 0 ? "gain" : "loss", (x.profit_rub >= 0 ? "Прибыль " : "Убыток ") + cash(Math.abs(x.profit_rub))));
    if (x.stale) t.append(el("span", "tag warn", "залежалось"));
    const set = async (body) => {
      try { await api("/api/listing/" + encodeURIComponent(x.uid) + "/status", { method: "POST", body: JSON.stringify(body) }); loadStock(); }
      catch (e) { t.append(el("p", "note", "Не сохранилось: " + e.message)); }
    };
    const ask = (hint, body) => { const f = sumForm(hint, (v) => set(body(v))); act.replaceWith(f); $("input", f).focus(); };
    if (x.status === "bought") act.append(button("quiet", "Объявление", () => {
      const open = r.nextElementSibling; if (open?.classList.contains("advert")) { open.remove(); return; }
      advertBox(x).then((b) => r.after(b)).catch((e) => t.append(el("p", "note", "Не получилось: " + e.message)));
    }), button("btn", "Продал", () => ask("За сколько", (v) => ({ status: "sold", price_rub: v }))),
      button("quiet", "Вложил ещё", () => ask("Сколько", (v) => ({ status: "bought", extra_rub: (x.extra_rub || 0) + v }))));
    act.append(button("quiet", "Убрать", () => { // из расчёта прибыли пропадёт навсегда: переспрашиваем на месте
      act.replaceChildren(el("span", "muted", "Убрать из учёта?"), button("quiet", "Да, убрать", () => set({ status: "dropped" })), button("quiet", "Оставить", loadStock)); }));
    r.append(pic, t, act); return r;
  };
  const mine = d.items.filter((x) => x.status === "bought"), sold = d.items.filter((x) => x.status === "sold");
  box.append(el("h2", null, "В наличии"));
  if (!mine.length) box.append(el("p", "muted", "Пока пусто. Нажми «Купил» у сохранённого объявления или впиши свою вещь ниже."));
  mine.sort((a, b) => b.days - a.days).forEach((x) => box.append(row(x)));
  const f = el("form", "own-form"), name = el("input"), buy = el("input"), extra = el("input"), note = el("p", "note"); note.setAttribute("role", "status");
  const fld = (title, i, type) => { const l = el("label", "fld"); i.type = type; if (type === "number") { i.min = 0; i.step = "any"; } l.append(el("span", null, title), i); f.append(l); };
  const cur = curSign(); name.maxLength = 120; name.required = buy.required = true; name.id = "own-name"; buy.id = "own-buy"; extra.id = "own-extra";
  fld("Своя вещь", name, "text"); fld("Куплено за, " + cur, buy, "number"); fld("Вложено сверху, " + cur, extra, "number"); f.append(el("button", "btn", "Добавить"));
  f.onsubmit = async (ev) => { ev.preventDefault();
    try { await api("/api/stock", { method: "POST", body: JSON.stringify({ name: name.value.trim(), buy_rub: inRub(buy.value), extra_rub: extra.value ? inRub(extra.value) : null }) }); loadStock(); }
    catch (e) { note.textContent = "Не сохранилось: " + e.message; } };
  box.append(f, note);
  if (sold.length) { box.append(el("h2", null, "Продано")); sold.forEach((x) => box.append(row(x))); }
}

/* ---------- состояние площадок ---------- */
const SITE = { ok: ["good", "отвечает"], empty: ["warn", "отвечает, но пусто"], bad: ["bad", "не отвечает"], closed: ["", "не пускает программы"], unknown: ["", "не проверялась"] };
function drawSites(rows) {
  const rank = { bad: 0, empty: 1, ok: 2, unknown: 3, closed: 4 }, t = el("div", "sites"), shut = el("details", "repair"), hidden = el("div"), when = (s) => new Date(s * 1000).toLocaleString(LOCALE, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  rows.sort((a, b) => (b.country === home.country) - (a.country === home.country) || rank[a.state] - rank[b.state]).forEach((s) => {
    const r = el("div", "site"), name = el("div"), info = el("span", "muted"), tag = el("span", "tag " + SITE[s.state][0], SITE[s.state][1]);
    name.append(el("strong", null, s.title), el("span", "muted", countryName(s.country)));
    if (s.at) info.textContent = s.state === "bad" ? (s.ok_at ? "последний ответ " + when(s.ok_at) : "ещё ни разу не ответила") : when(s.at);
    if (s.error) tag.title = s.error;
    if (s.needs && s.state !== "ok") { // нужен ключ: без него ошибка «не отвечает» ничего не объясняет
      tag.textContent = "нужен ключ"; tag.className = "tag warn";
      tag.title = "Получи ключ и положи в переменную окружения " + s.needs;
    }
    if (s.state === "closed") { info.textContent = s.ok_at ? "последний ответ " + when(s.ok_at) : ""; hidden.append(r); } else t.append(r);
    r.append(name, info, tag);
  });
  if (hidden.children.length) {
    shut.append(el("summary", null, "Не пускают программы: " + hidden.children.length), el("p", "muted", "Эти сайты отказывают программам и просят подтвердить, что ты человек. Lot(h)vizor пробует обход через читалку и переводчик, а если не выходит, смотри их сам в браузере. Иногда они открываются снова, тогда площадка вернётся в список."), hidden);
    t.append(shut);
  }
  $("#sites").replaceChildren(t);
}
async function loadSites() {
  try { drawSites(await api("/api/sites")); } catch (e) { $("#sites-note").textContent = "Не загрузилось: " + e.message; }
}
async function checkSites(keys) {
  const note = $("#sites-note"), all = [$("#btn-sites"), $("#btn-sites-all")]; if (!keys.length) { note.textContent = "Выбери, в какой стране искать"; return; } all.forEach((b) => { b.disabled = true; }); note.textContent = "Проверяю…";
  try {
    const jid = (await api("/api/sites/check", { method: "POST", body: JSON.stringify({ sources: keys }) })).job;
    drawSites((await watchJob(jid, (j) => { note.textContent = "Проверено " + j.log.length + " из " + keys.length; })).result); note.textContent = "Готово";
  } catch (e) { note.textContent = "Не получилось: " + e.message; }
  all.forEach((b) => { b.disabled = false; });
}
$("#btn-sites").onclick = () => { const mine = state.sources.filter((s) => s.country === home.country).map((s) => s.key); checkSites(mine.length ? mine : chosen()); };
$("#btn-sites-all").onclick = () => checkSites(state.sources.map((s) => s.key));

/* ---------- копия данных ---------- */
$("#btn-backup").onclick = async (e) => {
  const note = $("#backup-note"), b = e.currentTarget; b.disabled = true; note.textContent = "Собираю копию…";
  try { const path = (await api("/api/backup", { method: "POST" })).path; if (PHONE) window.Phone.keep(path); note.textContent = PHONE ? "" : "Готово: " + path; } catch (err) { note.textContent = "Копия не сохранилась: " + err.message; }
  b.disabled = false;
};
$("#btn-restore").onclick = () => $("#restore-file").click();
$("#restore-file").onchange = async (e) => {
  const file = e.target.files[0], note = $("#backup-note"); e.target.value = "";
  if (!file) return;
  const send = async (path) => {
    const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/zip", "X-Lohvizor": "1" }, body: file }), d = await r.json();
    if (!r.ok) throw new Error(tr(d.detail || "файл не подошёл"));
    return d;
  };
  try {
    note.textContent = "Проверяю файл…"; // сначала смотрим, копия ли это, и только потом спрашиваем
    await send("/api/restore?check=1"); note.textContent = "";
    if (!confirm(tr("Заменить нынешние данные данными из копии? Нынешняя база останется рядом в файле before-restore.sqlite3."))) return;
    note.textContent = "Восстанавливаю…";
    const d = await send("/api/restore");
    note.textContent = "Готово, объявлений в базе: " + d.count; setTimeout(() => location.reload(), 1500);
  } catch (err) { note.textContent = "Не восстановилось: " + err.message; }
};
