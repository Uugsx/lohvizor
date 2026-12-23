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
const home = { country: "", cur: "RUB", rates: {}, bot: {}, mode: "buy", touched: false, busy: false, last: null };

const src = (key) => state.sources.find((s) => s.key === key) || { title: key, country: "", currency: "" };
const place = (key) => countryName(src(key).country);
const plain = (v, cur) => (Math.round(v).toLocaleString(LOCALE) + " " + (CUR_SIGN[cur] || cur)).replace(/ /g, "\u00a0");
/* рубли из расчётов -> валюта пользователя, до трёх значащих цифр хвост не нужен */
function cash(v) {
  if (v == null) return "?";
  const rate = home.rates[home.cur];
  if (!rate) return plain(v, "RUB");
  const x = v / rate, step = Math.pow(10, Math.max(0, Math.floor(Math.log10(Math.abs(x) || 1)) - 2));
  return plain(Math.round(x / step) * step, home.cur);
}
const many = (n, one, few, lots) => { const a = n % 100, b = n % 10; return n + " " + (a > 10 && a < 20 ? lots : b === 1 ? one : b > 1 && b < 5 ? few : lots); };
const button = (cls, text, fn) => { const b = el("button", cls, text); b.type = "button"; b.onclick = fn; return b; };
const outLink = (cls, text, url) => { const a = el("a", cls, text); if (/^https?:/.test(url || "")) a.href = url; a.target = "_blank"; a.rel = "noopener"; return a; };

/* хранилище браузера может быть закрыто: тогда выбор просто не запомнится */
function saved(key, value) {
  try { if (value === undefined) return localStorage.getItem(key) || ""; localStorage.setItem(key, value); } catch (e) { return ""; }
  return value;
}

/* ---------- страна и площадки ---------- */
function setCountry(code) {
  if (home.country && home.country !== code) $("#home-city").value = "";
  home.country = code;
  home.cur = saved("cur") || state.sources.find((s) => s.country === code)?.currency || "RUB";
  $("#home-country").value = code;
  $("#country-hint").hidden = !!code;
  renderRates();
  if (!home.touched) { pickBoards(); showTowns(); }
  if (home.last) renderHome(home.last);
}
function pickBoards() {
  const want = home.mode !== "resell" ? [home.country] : [home.country, ...(NEAR[home.country] || [])];
  document.querySelectorAll(".board").forEach((l) => {
    const i = l.firstChild; i.checked = want.includes(src(i.value).country);
    $(i.checked || (!home.country && !NEAR[src(i.value).country]) ? "#boards" : "#boards-more").append(l);
  });
  $("#boards-all").open = !home.country;
}
/* перепродажа между странами: у каждой выбранной страны свой город */
const towns = {};
function showTowns() {
  const box = $("#towns"), codes = home.mode === "resell" ? [...new Set(chosen().map((k) => src(k).country))] : [];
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
  home.mode = mode; home.touched = false; $("#city-box").hidden = mode === "resell"; // между странами город не важен
  document.querySelectorAll("#modes button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
  $("#mode-note").textContent = mode === "buy" ? "Покажу самые дешёвые объявления и обычную цену, чтобы не переплатить."
    : mode === "flip" ? "Найду объявления дешевле рынка и посчитаю, за сколько их можно продать в своём городе."
    : "Сравню цены в разных странах и покажу разницу. Доставку, пошлину и другие расходы можно вычесть по желанию.";
  pickBoards(); showTowns();
  $("#home-result").innerHTML = ""; home.last = null; $("#howto").hidden = false;
}

/* ---------- поиск ---------- */
async function runSearch() {
  const q = $("#home-q").value.trim(), keys = chosen(), note = $("#home-status");
  if (home.busy) return;
  if (q.length < 2) { note.textContent = "Напиши, что ищем: например, iPhone 13 128"; $("#home-q").focus(); return; }
  if (!keys.length) { note.textContent = "Выбери, в какой стране искать"; return; }
  if (home.mode === "resell" && keys.length < 2) { note.textContent = "Для перепродажи отметь хотя бы две страны"; return; }
  home.busy = true; $("#home-go").disabled = true; $("#howto").hidden = true;
  $("#home-result").replaceChildren(skeleton()); note.textContent = "Ищу, это займёт 5–20 секунд…"; note.classList.add("busy");
  try {
    const jid = (await api("/api/compare", { method: "POST", body: JSON.stringify({ query: q, sources: keys,
      stop: $("#home-stop").value.split(",").map((x) => x.trim()).filter(Boolean),
      city: home.mode !== "resell" ? $("#home-city").value.trim() : "", towns: home.mode === "resell" ? Object.fromEntries(Object.entries(towns).filter(([, t]) => t)) : {}, weight: Number($("#home-weight").value) || null, accessories: $("#home-acc").checked }) })).job;
    const j = await watchJob(jid, (x) => { if (x.log.length) note.textContent = "Ищу… ответили: " + x.log.length + " из " + keys.length; });
    note.textContent = "";
    home.last = { ...j.result, mode: home.mode, keys, stop: $("#home-stop").value.trim() };
    renderHome(home.last);
    remember(q);
    history.replaceState(null, "", "#" + new URLSearchParams({ q, mode: home.mode }));
  } catch (e) { $("#home-result").innerHTML = ""; note.textContent = "Не получилось: " + e.message + ". Попробуй ещё раз."; }
  note.classList.remove("busy"); home.busy = false; $("#home-go").disabled = false;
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
  const days = Math.floor((Date.now() - t) / 864e5);
  if (days < 0 || days > 365) return "";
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
  box.replaceChildren(el("span", null, "Недавно:"), ...list.map((q) => button("", q, () => { $("#home-q").value = q; runSearch(); })),
    button("clear", "очистить", () => { saved("recent", "[]"); showRecent(); }));
}

function lotCard(lot, typical) {
  const c = el("article", "lot");
  const pic = outLink("lot-pic", "", lot.url); pic.tabIndex = -1; pic.setAttribute("aria-hidden", "true");
  if ((lot.images || [])[0]) pic.style.backgroundImage = cssUrl(lot.images[0]); else pic.textContent = "без фото";
  const b = el("div", "lot-body");
  b.append(el("strong", "lot-price", cash(lot.price_rub)));
  const own = src(lot.source).currency;
  if (own !== home.cur && lot.price) b.append(el("span", "lot-own", plain(lot.price, lot.currency)));
  if (typical) {
    const less = 1 - lot.price_rub / typical;
    if (less > 0.4) b.append(el("span", "tag warn", "подозрительно дёшево, проверь"));
    else if (less >= 0.05) b.append(el("span", "tag good", "дешевле обычного на " + pct(less)));
  }
  b.append(el("p", "lot-title", lot.title), el("p", "lot-place", [src(lot.source).title, lot.city].filter(Boolean).join(", ")));
  const marks = [{ new: "новое", used: "б/у" }[lot.cond], lot.is_business ? "магазин" : "", ago(lot)].filter(Boolean);
  if (marks.length) b.append(el("p", "lot-marks", marks.join(" · ")));
  const row = el("div", "lot-actions");
  const save = button("quiet", "Сохранить", async () => {
    save.disabled = true;
    try { await api("/api/listing/" + encodeURIComponent(lot.uid) + "/status", { method: "POST", body: JSON.stringify({ status: "work" }) }); save.textContent = "Сохранено"; }
    catch (e) { save.disabled = false; save.textContent = "Ещё раз"; }
  });
  row.append(outLink("btn", "Открыть", lot.url), save);
  b.append(row); c.append(pic, b);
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
      } catch (e) { ok.disabled = false; msg.textContent = /422|string_pattern/.test(e.message) ? "Это не похоже на токен. Нужен вид 123456:ABC…" : "Не вышло: " + e.message; }
    };
  });
  box.append(go);
  return box;
}

function watchBox(d) {
  const box = el("div", "watch"), text = el("div");
  text.append(el("strong", null, "Не нашёл подходящее?"), el("p", null, "Бот напишет в Telegram, когда появится новое объявление или снизится цена. Цена, состояние и продавец берутся из фильтров выше."));
  const go = button("btn", "Следить за «" + d.query + (d.city ? ", " + d.city : "") + "»", async () => {
    go.disabled = true;
    try {
      const f = home.filter || {}, cur = home.rates[home.cur] ? home.cur : "RUB";
      const r = await api("/api/watch", { method: "POST", body: JSON.stringify({ query: d.query, sources: d.keys, stop: d.stop, city: d.city || "",
        price_min: Number(f.min) || null, price_max: Number(f.max) || null, price_cur: cur, condition: f.cond || "", private_only: f.seller === "private" }) });
      go.textContent = r.existed ? "Условия обновлены" : "Слежу";
      if (!home.bot.running) text.lastChild.textContent = "Сохранил, но бот сейчас не запущен. Перезапусти программу с ярлыка.";
    } catch (e) { go.disabled = false; text.lastChild.textContent = "Не получилось: " + e.message; }
  });
  if (home.bot.ready) box.append(text, go);
  else box.append(text, connectBox());
  if (home.bot.ready) { // за этим запросом уже следят: кнопка обновит условия, а не создаст второе слежение
    const same = (w) => w.query === d.query && w.sources.join(",") === d.keys.join(",")
      && (w.city || "") === (d.city || "").trim() && (w.stop || "") === (d.stop || "");
    api("/api/watch").then((list) => {
      if (!list.some(same) || go.disabled) return;
      go.textContent = "Обновить условия слежения";
      text.lastChild.textContent = "Уже слежу за этим запросом. Нажми, и цена, состояние и продавец возьмутся из фильтров выше.";
    }).catch(() => {}); // не узнали: остаётся обычная кнопка, сервер всё равно не создаст дубль
  }
  return box;
}

function priceTable(d) {
  const rows = d.markets.filter((m) => m.count).sort((a, b) => a.median_rub - b.median_rub);
  const t = table(["Где", "Обычная цена", "Дешевле всего", "Объявлений"], rows.map((m, i) =>
    [place(m.source) + ", " + m.title + (m.town && m.city ? ", " + m.town : ""), { text: cash(m.median_rub), cls: i ? "" : "best" }, cash(m.min_rub), m.count]));
  return t;
}
function missing(d) {
  const bad = d.markets.filter((m) => m.error).map((m) => m.title), none = d.markets.filter((m) => !m.error && !m.count).map((m) => m.title);
  const parts = [];
  if (none.length) parts.push("Ничего не нашлось: " + none.join(", ") + ".");
  if (bad.length) parts.push("Не ответили: " + bad.join(", ") + ". Попробуй позже.");
  const all = d.markets.filter((m) => m.count && !m.city).map((m) => m.title);
  if (all.length) parts.push("Показаны по всей стране, город там не указан: " + all.join(", ") + ".");
  return parts.length ? el("p", "muted", parts.join(" ")) : null;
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
  out.shipping_rub = use("shipping") && abroad ? (d.route ? d.shipping_rub : own.shipping ?? d.auto_shipping ?? 0) : 0;
  out.duty_rub = use("duty") && abroad ? (d.route ? d.duty_rub : own.duty != null ? d.buy_rub * own.duty : d.auto_duty ?? 0) : 0;
  out.no_duty = use("duty") && abroad && !d.route && own.duty == null && d.auto_duty == null;
  out.fees_rub = use("fees") ? d.sell_rub * (own.fees ?? AVERAGE.fees) : 0;
  out.reserve_rub = use("reserve") ? d.sell_rub * (own.reserve ?? AVERAGE.reserve) : 0;
  out.profit_rub = d.sell_rub - d.buy_rub - out.shipping_rub - out.duty_rub - out.fees_rub - out.reserve_rub;
  out.margin = d.buy_rub ? out.profit_rub / d.buy_rub : 0;
  out.clean = !(out.shipping_rub || out.duty_rub || out.fees_rub || out.reserve_rub);
  return out;
}
const leftText = (d) => (d.clean ? "Разница " : "Останется около ") + cash(d.profit_rub) + " (+" + pct(d.margin) + ")";
function calcList(d) {
  const dl = el("dl", "calc");
  [["Продажа", d.sell_rub], ["Покупка", -d.buy_rub], ["Доставка", -d.shipping_rub], ["Пошлина", -d.duty_rub], ["Размещение и реклама", -d.fees_rub],
    ["Запас на торг и брак", -d.reserve_rub], [d.clean ? "Разница" : "Останется", d.profit_rub]]
    .filter(([, v]) => v).forEach(([k, v]) => dl.append(el("dt", null, k), el("dd", null, cash(v))));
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
  if (x.doubtful || d.margin >= 1) c.append(el("p", "tag warn", "Слишком выгодно. Открой объявления и проверь, что это один и тот же товар."));
  if (d.route && d.shipping_rub) c.append(el("p", "muted", "Везёт: " + d.route + (d.days ? ", " + d.days + " дн." : "")));
  if (d.no_duty) c.append(el("p", "note", "Ставку ввоза в эту страну программа не знает. Впиши свой процент пошлины."));
  const more = el("details"); more.append(el("summary", null, "Как посчитано"), calcList(d)); c.append(more);
  return c;
}

/* расчёт перепродажи на той же площадке: выручка по похожим, минус размещение и торг */
function flipNote(d) {
  const box = el("div", "flip");
  box.append(el("strong", "flip-sum", leftText(d)));
  box.append(el("span", null, "Продать примерно за " + cash(d.sell_rub)));
  box.append(el("span", "muted", d.city ? "по " + d.like + " похожим в городе " + d.city : "по " + d.like + " похожим по всей стране"));
  if (!d.exact) box.append(el("span", "muted", "Взял нижнюю цену: память или вариант не указаны, либо таких мало."));
  const more = el("details"); more.append(el("summary", null, "Как посчитано"), calcList(d)); box.append(more);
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
function flipBlock(found) {
  const list = found.flatMap((m) => m.flips || []).map((x) => ({ ...x, deal: net(x.deal) })).filter((x) => x.deal.margin >= 0.05).sort((a, b) => a.deal.doubtful - b.deal.doubtful || b.deal.profit_rub - a.deal.profit_rub);
  const box = el("div");
  box.append(el("h2", null, list.length ? "Что купить, чтобы перепродать" : "Сейчас перепродавать нечего"));
  if (!list.length) {
    box.append(el("p", null, found.some((m) => m.count > 5) ? "Заметно дешевле рынка сейчас никто не продаёт. Поставь слежение ниже: бот напишет, когда появится."
      : "Объявлений мало, рыночную цену не посчитать. Убери город или напиши запрос короче."));
    return box;
  }
  const grid = el("div", "lots");
  list.slice(0, 12).forEach((x) => {
    const card = lotCard(x.lot);
    if (x.deal.doubtful) $(".lot-price", card).after(el("span", "tag warn", "подозрительно дёшево, проверь"));
    $(".lot-actions", card).before(flipNote(x.deal)); grid.append(card);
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
function lotsBlock(d, pool, typical, markets) {
  const f = home.filter = { min: "", max: "", cond: d.condition || "", seller: "", photo: false, sort: "cheap", src: "", shown: PAGE };
  if (d.price) { // «iphone 13 до 5 млн сум»: цену из запроса сразу ставим в фильтр, в валюте страницы
    const k = (home.rates[d.price.cur] || 0) / (home.rates[home.cur] || 1), round = (v) => String(Math.round(v * k));
    if (k && d.price.min) f.min = round(d.price.min);
    if (k && d.price.max) f.max = round(d.price.max);
  }
  const box = el("div", "lotsbox"), bar = el("div", "filters"), info = el("p", "muted filters-info"), grid = el("div", "lots"), more = el("div", "more-row");
  const sign = CUR_SIGN[home.cur] || home.cur;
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
    bar.append(selectBox("Площадка", opts, "", (v) => { f.src = v; f.shown = PAGE; draw(); }));
  }
  bar.append(selectBox("Порядок", SORTS, "cheap", (v) => { f.sort = v; draw(); }));
  const photo = el("label", "check"), pi = el("input"); pi.type = "checkbox"; pi.onchange = () => { f.photo = pi.checked; f.shown = PAGE; draw(); };
  photo.append(pi, el("span", null, "только с фото")); bar.append(photo);
  const csv = button("quiet", "Скачать таблицей", () => download(d, picked()));

  const rate = () => home.rates[home.cur] || 1;
  function picked() {
    const lo = f.min === "" ? 0 : Number(f.min) * rate(), hi = f.max === "" ? Infinity : Number(f.max) * rate();
    const out = pool.filter((l) => l.price_rub >= lo && l.price_rub <= hi && (!f.cond || l.cond === f.cond)
      && (!f.seller || (f.seller === "business") === !!l.is_business) && (!f.photo || (l.images || []).length) && (!f.src || l.source === f.src));
    const by = { cheap: (a, b) => a.price_rub - b.price_rub, dear: (a, b) => b.price_rub - a.price_rub, fresh: (a, b) => when(b) - when(a),
      typical: (a, b) => Math.abs(a.price_rub - (typical[a.source] || 0)) - Math.abs(b.price_rub - (typical[b.source] || 0)) }[f.sort];
    return out.sort(by);
  }
  function draw() {
    const list = picked(), show = list.slice(0, f.shown);
    grid.replaceChildren(...show.map((l) => lotCard(l, typical[l.source])));
    info.textContent = list.length === pool.length ? "Показано " + show.length + " из " + pool.length
      : list.length ? "Подходит " + list.length + " из " + pool.length + ", показано " + show.length : "Под эти условия ничего не подходит. Ослабь фильтр.";
    more.replaceChildren(...(list.length > f.shown ? [button("btn", "Показать ещё", () => { f.shown += PAGE; draw(); })] : []));
  }
  const head = el("div", "filters-head"); head.append(info, csv);
  box.append(bar, head, grid, more); draw();
  return box;
}

/* выгрузка того, что видно после фильтров: открывается в Excel и Numbers */
function download(d, list) {
  const cell = (v) => { const t = String(v ?? ""); return /[";\n]/.test(t) || /^[=+\-@]/.test(t) ? '"' + (/^[=+\-@]/.test(t) ? "'" : "") + t.replace(/"/g, '""') + '"' : t; };
  const rate = home.rates[home.cur] || 1;
  const rows = [["Название", "Цена, " + home.cur, "Цена на площадке", "Валюта", "Площадка", "Город", "Состояние", "Ссылка"].map(tr)]
    .concat(list.map((l) => [l.title, Math.round(l.price_rub / rate), l.price, l.currency, src(l.source).title, l.city,
      tr({ new: "новое", used: "б/у" }[l.cond] || ""), l.url]));
  const blob = new Blob(["\ufeff" + rows.map((r) => r.map(cell).join(";")).join("\r\n")], { type: "text/csv;charset=utf-8" });
  const a = el("a"); a.href = URL.createObjectURL(blob); a.download = "lotvizor-" + d.query.replace(/[^\p{L}\p{N}]+/gu, "-").slice(0, 40) + ".csv";
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function renderHome(d) {
  const box = $("#home-result"); box.innerHTML = "";
  if (d.city && !$("#home-city").value.trim()) $("#home-city").value = d.city; // город взят из запроса
  const found = d.markets.filter((m) => m.count), total = found.reduce((n, m) => n + m.count, 0), lost = missing(d);
  if (!total) {
    const e = el("div", "nothing"); e.append(el("h2", null, "По запросу «" + d.query + "» ничего не нашлось"),
      el("p", null, d.city ? "В городе «" + d.city + "» объявлений нет. Убери город или выбери его из подсказки: так он называется на площадке." : "Напиши короче или латиницей, например «iphone 13» вместо полного названия. Или отметь больше стран."));
    if (lost) e.append(lost);
    if (d.city && d.cities.length) {
      const near = el("div", "examples"); near.append(el("span", null, "Есть в других местах:"));
      d.cities.forEach((c) => near.append(button("", c, () => { $("#home-city").value = c; runSearch(); }))); e.append(near);
    }
    box.append(e, watchBox(d)); return;
  }
  const typical = Object.fromEntries(found.map((m) => [m.source, m.median_rub]));
  if (d.mode === "resell") {
    live(box, ["shipping", "duty", "fees", "reserve"], () => {
    const box = el("div");
    const good = d.links.map((x) => ({ ...x, deal: net(x.deal) })).filter((x) => x.deal.profit_rub > 0)
      .sort((a, b) => a.doubtful - b.doubtful || b.deal.profit_rub - a.deal.profit_rub).slice(0, 3);
    box.append(el("h2", null, good.length ? "Где выгодно перепродать" : "Сейчас перепродавать невыгодно"));
    if (good.length) {
      const g = el("div", "deals"); good.forEach((x, i) => g.append(resellCard(x, !i))); box.append(g);
      box.append(el("p", "muted", "Это оценка по ценам из объявлений. Продать обычно получается дешевле, поэтому сначала проверь спрос."
        + (costs.on.some((k) => ["shipping", "duty"].includes(k)) && good.some((x) => !x.deal.route) ? " Средние доставка и пошлина примерные: перед сделкой проверь тариф и правила ввоза." : "")));
    } else box.append(el("p", null, found.length < 2 ? "Объявления нашлись только в одной стране, сравнить не с чем." : (costs.on.length ? "Выбранные расходы съедают всю разницу. Сними лишние галочки или попробуй другой товар." : "Цены почти одинаковые, разницы нет. Попробуй другой товар.")));
    return [box];
    });
    box.append(el("h2", null, "Цены по странам"), priceTable(d));
  } else {
    const best = Math.min(...found.map((m) => m.min_rub));
    const s = el("div", "answer");
    const solid = found.filter((m) => m.count >= 5), low = (solid.length ? solid : found).slice().sort((a, b) => a.median_rub - b.median_rub)[0];
    const abroad = new Set(found.map((m) => m.country)).size > 1; // по двум-трём объявлениям цену не судим
    s.append(el("p", null, found.length === 1 ? "Обычно стоит" : abroad ? "Дешевле всего обычно в стране: " + place(low.source) : "Дешевле всего обычно на площадке: " + low.title),
      el("strong", null, cash(low.median_rub)), el("p", null, "Нашёл " + many(total, "объявление", "объявления", "объявлений") + ", самое дешёвое за " + cash(best) + "."));
    box.append(s); home.usual = low.median_rub;
    if (d.mode === "flip") live(box, ["fees", "reserve"], () => [flipBlock(found)]);
    if (found.length > 1) box.append(priceTable(d));
  }
  const top = d.links.map((x) => ({ buy: x.buy, ...net(x.deal) })).sort((a, b) => b.profit_rub - a.profit_rub)[0];
  const from = d.mode === "resell" && top?.profit_rub > 0 ? found.filter((m) => m.source === top.buy) : found;
  const pool = from.flatMap((m) => m.items);
  if (d.mode !== "resell" && pool.length >= 6) box.append(spread(pool, home.usual));
  box.append(el("h2", null, d.mode === "resell" ? "Что можно купить: " + from.map((m) => m.title).join(", ") : "Объявления"));
  box.append(lotsBlock(d, pool, typical, from));
  if (lost) box.append(lost);
  box.append(watchBox(d));
}

/* ---------- сохранённое ---------- */
function autoBox() {
  const l = el("label", "check auto"), i = el("input"), t = el("span", null, "Включать Lotvizor вместе с компьютером, чтобы бот работал сам");
  i.type = "checkbox"; i.disabled = true; l.append(i, t);
  const note = el("p", "muted", "Бот пишет, пока компьютер включён и не спит. Как сделать круглосуточно, написано в «Помощи».");
  api("/api/autostart").then((r) => { i.checked = r.on; i.disabled = false; }).catch((e) => { note.textContent = "Автозапуск недоступен: " + e.message; });
  i.onchange = async () => {
    i.disabled = true;
    try { await api("/api/autostart", { method: "POST", body: JSON.stringify({ on: i.checked }) }); note.textContent = i.checked ? "Включил. После перезагрузки компьютера программа запустится сама." : "Выключил. Теперь запускай программу с ярлыка."; }
    catch (e) { i.checked = !i.checked; note.textContent = "Не получилось: " + e.message; }
    i.disabled = false;
  };
  const box = el("div"); box.append(l, note); return box;
}

const STEP = { work: "Присматриваюсь", bought: "Куплено", sold: "Продано" };
async function loadSaved() {
  const box = $("#saved"); box.innerHTML = "";
  let watches, deals;
  try { [watches, deals] = await Promise.all([api("/api/watch"), api("/api/deals")]); }
  catch (e) { box.append(el("p", null, "Не загрузилось: " + e.message)); return; }
  box.append(el("h2", null, "Бот следит"));
  if (!watches.length) box.append(el("p", "muted", home.bot.ready ? "Пока ни за чем. Найди товар и нажми «Следить» под результатами." : "Подключи бота, и он будет писать о новых объявлениях."));
  if (!home.bot.ready) box.append(connectBox());
  watches.forEach((w) => {
    const r = el("div", "saved-row"), t = el("div");
    const terms = [w.sources.map(srcTitle).join(", ")];
    const money = (v) => plain(v, w.price_cur);
    if (w.price_min && w.price_max) terms.push(money(w.price_min) + " – " + money(w.price_max));
    else if (w.price_max) terms.push("до " + money(w.price_max)); else if (w.price_min) terms.push("от " + money(w.price_min));
    if (w.condition) terms.push({ new: "новое", used: "б/у" }[w.condition]);
    if (w.private_only) terms.push("только частники");
    if (!w.active) terms.push("на паузе");
    t.append(el("strong", null, w.query + (w.city ? ", " + w.city : "")), el("p", "muted", terms.join(" · ")));
    r.append(t, button("quiet", "Не следить", async (ev) => { ev.target.disabled = true; try { await api("/api/watch/" + w.id, { method: "DELETE" }); } catch (e) { console.warn(e); } loadSaved(); }));
    box.append(r);
  });
  box.append(autoBox());
  box.append(el("h2", null, "Сохранённые объявления"));
  const mine = deals.filter((d) => d.status !== "dropped");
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
      i.placeholder = "За сколько, " + (CUR_SIGN[home.cur] || home.cur); i.setAttribute("aria-label", i.placeholder);
      const ok = el("button", "btn", "Готово"); f.append(i, ok);
      f.onsubmit = (ev) => { ev.preventDefault(); set(next[0], Number(i.value) * (home.rates[home.cur] || 1)); };
      act.replaceWith(f); i.focus();
    }));
    act.append(button("quiet", "Убрать", () => set("dropped")));
    r.append(t, act); box.append(r);
  });
}

/* ---------- шапка ---------- */
/* 1 $ = 12 071 сум, но 1 000 сум = 6,9 ₽: мелкие валюты показываем за 10, 100 или 1000 */
function renderRates() {
  const pick = $("#home-cur");
  const codes = Object.keys(home.rates).sort((a, b) => currencyName(a).localeCompare(currencyName(b), LANG));
  if (!pick.options.length) codes.forEach((c) => { const o = el("option", null, currencyName(c)); o.value = c; pick.append(o); });
  pick.value = home.cur;
  const t = $("#rates-table"), base = home.rates[home.cur]; t.innerHTML = "";
  codes.filter((c) => c !== home.cur).forEach((c) => {
    const tr = el("tr"), one = home.rates[c] && base ? home.rates[c] / base : 0;
    let n = 1; while (one && one * n < 1 && n < 1e6) n *= 10;
    tr.append(el("th", null, currencyName(c)), el("td", null, n.toLocaleString(LOCALE) + " " + CUR_SIGN[c]),
      el("td", null, one ? "= " + (one * n).toLocaleString(LOCALE, { maximumFractionDigits: one * n < 100 ? 2 : 0 }) + " " + CUR_SIGN[home.cur] : "нет курса"));
    t.append(tr);
  });
}
document.addEventListener("click", (e) => { if (!e.target.closest("#rates")) $("#rates")?.removeAttribute("open"); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("#rates")?.removeAttribute("open"); });
function applyState(s) {
  loadCosts(s.econ || {}); home.rates = s.rub_per || {}; home.bot = s.bot || {};
  renderRates();
  const b = $("#bot-badge");
  b.textContent = !home.bot.ready ? "Бот не подключён" : home.bot.running ? "Бот работает" : "Бот остановлен";
  b.className = "badge " + (home.bot.ready && home.bot.running ? "ok" : "");
}
function setPro(on) {
  document.body.classList.toggle("pro", on); $("#pro").checked = on;
  saved("pro", on ? "1" : "");
  if (!on && document.querySelector(".tab.active.adv")) document.querySelector('.tab[data-view="home"]').click();
}
$("#home-cur").onchange = (e) => { home.cur = saved("cur", e.target.value) || e.target.value; renderRates(); if (home.last) renderHome(home.last); };
$("#lang").onchange = async (e) => {
  saved("lang", e.target.value);
  try { await api("/api/settings", { method: "POST", body: JSON.stringify({ lang: e.target.value }) }); } catch (err) { console.warn(err); }
  location.reload();
};
$("#pro").onchange = (e) => setPro(e.target.checked);
$("#home-country").onchange = (e) => {
  home.touched = false; home.picked = true; setCountry(e.target.value);
  api("/api/settings", { method: "POST", body: JSON.stringify({ home: e.target.value }) }).catch((err) => { $("#home-status").textContent = "Страна не запомнилась: " + err.message; });
};
$("#home-city").onfocus = async () => {
  try { const names = await api("/api/cities?sources=" + chosen().join(",")); $("#city-list").replaceChildren(...names.map((n) => { const o = el("option"); o.value = n; return o; })); }
  catch (e) { console.warn(e); } // без подсказок город можно вписать руками
};
$("#modes").onclick = (e) => { const b = e.target.closest("button"); if (b) setMode(b.dataset.mode); };
$("#home-form").onsubmit = (e) => { e.preventDefault(); runSearch(); };
document.addEventListener("keydown", (e) => { // «/» ставит курсор в поиск, как на больших сайтах
  if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName || "")) return;
  const q = $("#home-q"); if (!q.offsetParent) return;
  e.preventDefault(); q.focus(); q.select();
});
$("#examples").onclick = (e) => { const b = e.target.closest("button"); if (b) { $("#home-q").value = b.textContent; runSearch(); } };
$("#btn-off").onclick = async () => {
  if (!confirm(tr("Выключить Lotvizor? Бот тоже перестанет следить за объявлениями."))) return;
  try {
    await api("/api/shutdown", { method: "POST", headers: { "Content-Type": "application/json", "X-Lotvizor": "1" } });
    clearInterval(stateTimer);
    document.body.innerHTML = '<div class="off"><h1>Lotvizor выключен</h1><p>Эту вкладку можно закрыть. Чтобы включить снова, щёлкни по ярлыку Lotvizor.</p></div>';
  } catch (e) { alert(tr("Не получилось выключить: " + e.message)); }
};

/* ---------- старт ---------- */
(async () => {
  try {
    $("#lang").value = LANG;
    await languageReady;
    await loadSources();
    const sel = $("#home-country"), codes = [...new Set(state.sources.map((s) => s.country))];
    codes.sort((a, b) => countryName(a).localeCompare(countryName(b), LANG));
    codes.forEach((c) => { const o = el("option", null, countryName(c)); o.value = c; sel.append(o); });
    codes.forEach((c) => state.sources.filter((s) => s.country === c).forEach((s) => {
      const l = el("label", "chip board"), i = el("input"); i.type = "checkbox"; i.value = s.key; i.onchange = () => { home.touched = true; showTowns(); };
      l.append(i, el("span", null, countryName(c)), el("small", null, s.title)); $("#boards-more").append(l);
    }));
    const s = await api("/api/state"); applyState(s);
    if (s.lang !== LANG) api("/api/settings", { method: "POST", body: JSON.stringify({ lang: LANG }) }).catch(() => {});
    setMode("buy");
    const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
    $("#country-hint").textContent = (zone === "Europe/Istanbul" ? "Похоже, ты в Турции: её площадки закрыты для программ. " : "Для твоей страны площадок пока нет. ")
      + "Отметь ниже, где искать, или выбери страну справа вверху.";
    // пока грузилось, страну могли уже выбрать руками: её не перебиваем
    setCountry(home.picked ? home.country : s.home || HERE[zone] || "");
    setPro(!!saved("pro"));
    setDir(...savedPair());
    showRecent();
    const link = new URLSearchParams(location.hash.slice(1)); // ссылка на поиск: #q=iphone+13&mode=resell
    if (link.get("q")) {
      if (["resell", "flip"].includes(link.get("mode"))) setMode(link.get("mode"));
      $("#home-q").value = link.get("q").slice(0, 100); runSearch();
    }
  } catch (e) { $("#home-status").textContent = "Программа не отвечает: " + e.message + ". Запусти её с ярлыка и обнови страницу."; }
})();
