// Проверка страницы в jsdom: поиск, фильтры, «Показать ещё», перепродажа, английский язык.
// Запуск: python -m tests.ui.serve 8811 & node tests/ui/smoke.mjs 8811
import { JSDOM, VirtualConsole } from "jsdom";

const port = process.argv[2] || "8811";
const base = `http://127.0.0.1:${port}/`;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const problems = [];
const check = (ok, what) => { if (!ok) problems.push(what); };

async function open(lang) {
  const errors = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", (e) => { if (!/Not implemented: navigation/.test(e.message)) errors.push(e.stack || e.message); });
  vc.on("error", (...a) => errors.push(a.join(" ")));
  const dom = await JSDOM.fromURL(base, {
    runScripts: "dangerously", resources: "usable", pretendToBeVisual: true, virtualConsole: vc,
    beforeParse(w) {
      w.HTMLDialogElement.prototype.showModal = function () { this.open = true; };  // jsdom окна не умеет
      w.HTMLDialogElement.prototype.close = function () { this.open = false; };
      w.fetch = (u, o) => fetch(new URL(u, base), o);
      w.localStorage.setItem("lang", lang);
      w.matchMedia = (q) => ({ matches: q.includes("light"), addEventListener() {} });  // система со светлой темой
      w.scrolled = []; w.HTMLElement.prototype.scrollIntoView = function () { w.scrolled.push(this.id); };
      w.scrollTo = () => {};
      w.URL.createObjectURL = () => "blob:x";
      w.URL.revokeObjectURL = () => {};
    },
  });
  for (let i = 0; i < 40 && !dom.window.document.querySelector("#home-country option[value=UZ]"); i++) await sleep(250);
  for (let i = 0; i < 40 && !dom.window.document.querySelector("#country-hint")?.textContent; i++) await sleep(250);
  return { w: dom.window, d: dom.window.document, errors };
}

async function search({ w, d }, query) {
  const $ = (s) => d.querySelector(s);
  $("#home-q").value = query;
  $("#home-form").dispatchEvent(new w.Event("submit", { cancelable: true }));
  await sleep(300);
  for (let i = 0; i < 120 && $("#home-go").disabled; i++) await sleep(250);
}

// каждое дело мамонта запускается, нарисовано и сказано на языке страницы; куча остаётся и убирается
async function pet(w, d) {
  const $ = (s) => d.querySelector(s), names = Object.keys(w.pet.acts), said = new Set();
  $("#mammoth").click();
  check(!$("#pet-menu").hidden && $("#pet-menu").querySelectorAll("button").length === 4, "нет ухода за мамонтом");
  const feed = $("#pet-feed");
  check(feed && /^https:\/\/github\.com\/sponsors\//.test(feed.href), "нет кнопки чаевых");
  check($("#tip-top")?.href === feed.href && $("#more-menu #theme") && $("#more-menu #btn-off"), "в шапке нет чаевых или меню «Ещё»");
  const days = [[11, 14, false], [11, 15, true], [0, 1, true], [0, 14, true], [0, 15, false], [6, 1, false]];
  check(days.every(([m, day, on]) => w.festive(new Date(2027, m, day)) === on), "гирлянда висит не в те дни");
  check($("#garland").hidden === !w.festive(new Date()) && !$(".xhat") === $("#garland").hidden, "гирлянда и шапка мамонта разошлись с датой");
  feed.addEventListener("click", (e) => e.preventDefault(), { once: true }); feed.click();
  check(Date.now() - w.pet.life.tipped < 5000, "после чаевых мамонт не наелся"); await sleep(5); said.add($("#joke").textContent); said.add(feed.textContent);
  check(names.length >= 50, "мало дел у мамонта: " + names.length);
  for (const name of names) {
    const a = w.pet.acts[name];
    w.pet.play(name);
    check(!a.by || $("#mammoth .stuff").childElementCount, "нет предметов: " + name);
    check(!a.worn || $("#mammoth .worn").childElementCount, "ничего не надел: " + name);
    check(a.by || a.worn || a.move || a.pose, "дело без движения: " + name);
    await sleep(5); said.add($("#joke").textContent);
  }
  w.pet.halt();
  check(!$("#mammoth .stuff, #mammoth .worn"), "предметы не убрались");
  // живот набит, куч нет: в туалет один раз, дальше обычные дела, а не куча за кучей
  Object.assign(w.pet.life, { belly: 60, piles: 0, food: 90, rest: 90, tipped: Date.now(), pooped: 0 });
  const deeds = Array.from({ length: 40 }, () => w.pet.choose()); w.pet.life.tipped = 0;
  check(deeds.filter((n) => n === "poop").length === 1 && new Set(deeds).size >= 10, "мамонт снова только какает: " + deeds.filter((n) => n === "poop").length + ", разных дел " + new Set(deeds).size);
  const before = w.pet.life.piles;
  w.pet.acts.poop.done();
  check(d.querySelectorAll(".pile").length === before + 1, "кучи нет");
  $(".pile").click();
  check(d.querySelectorAll(".pile").length === before && w.pet.life.cleaned >= 1, "куча не убралась");
  return said;
}

async function russian() {
  const page = await open("ru");
  const { w, d } = page, $ = (s) => d.querySelector(s), all = (s) => [...d.querySelectorAll(s)];
  check(d.documentElement.dataset.theme === "light", "тема не взята из системы");
  await sleep(500);
  check(!$("#update").hidden && /99\.1/.test($("#update").textContent) && /releases\/download/.test($("#update a").href), "нет строки о новой версии");
  $("#btn-settings").click(); await sleep(200); $("#btn-check-update").click(); await sleep(400);
  check(/99\.1/.test($("#update-note").textContent) && !$("#drawer").classList.contains("open"), "проверка обновления кнопкой не сработала");
  check(all(".app-version").length === 2 && all(".app-version").every((p) => /^Версия \d+\.\d+/.test(p.textContent)), "не видно номера версии");
  const joke = $("#joke").textContent;
  $("#mammoth").click();
  check($("#joke").textContent && $("#joke").textContent !== joke, "мамонт не шутит");
  for (let i = 0; i < 6; i++) $("#mammoth").click();
  check(d.querySelectorAll(".herd svg").length === 9, "стадо не вышло");
  $("#btn-report").click(); check($("#report").open, "форма о проблеме не открылась");
  $("#report-text").value = "Окно пустое"; $("#report-contact").value = "@vasya"; w.oops("нет «ps5 самарканд»");
  $("#report-form").requestSubmit(); await sleep(500);
  const shown = $("#report-body").textContent;
  check(/Окно пустое/.test(shown) && /@vasya/.test(shown) && /Версия/.test(shown) && !/самарканд/.test(shown), "не показано, что уйдёт: " + shown);
  $("#report-acts .btn").click(); await sleep(400);
  check(/abc123/.test($("#report-result").textContent), "сообщение о проблеме не ушло");
  $("#report-close").click(); w.oops("ой"); check(!$("#oops").hidden, "рядом с ошибкой нет кнопки"); $("#oops .quiet").click();
  await pet(w, d);
  $("#theme").value = "dark";
  $("#theme").dispatchEvent(new w.Event("change"));
  check(d.documentElement.dataset.theme === "dark" && w.localStorage.getItem("theme") === "dark", "тема не переключилась");
  const country = $("#home-country");
  country.value = "UZ";
  country.dispatchEvent(new w.Event("change"));
  await sleep(800);
  all(".board input").forEach((i) => { i.checked = ["olx", "avito"].includes(i.value); });
  await search(page, "iphone 13 128");
  check(!$("#home-status").textContent.includes("Не получилось"), "поиск закончился ошибкой: " + $("#home-status").textContent);
  check(all("#home-result .lot").length === 12, "после поиска не 12 карточек: " + all("#home-result .lot").length);
  const kinds = all("#home-result .lots-view button"), asList = () => d.documentElement.classList.contains("as-list");
  kinds[1].click();
  check(asList() && w.localStorage.getItem("view") === "list" && kinds[1].getAttribute("aria-pressed") === "true", "вид «Список» не включился или не запомнился");
  kinds[0].click();
  check(!asList() && kinds[0].getAttribute("aria-pressed") === "true", "«Плитка» не вернулась");
  check(all(".spread rect").length > 0, "нет столбиков разброса цен");
  // таблица цен: площадка фильтрует список, самая низкая цена ведёт на то самое объявление
  const cells = all("#home-result .tablewrap tr").slice(1).map((r) => ({ name: r.cells[0], show: r.querySelector("button"), low: r.querySelector("a") }));
  check(cells.length === 2 && cells.every((c) => c.show && c.low), "таблица цен не нажимается");
  const cheap = all("#home-result .answer a")[0]?.href;
  check(cheap && cheap === $("#home-result .lots .lot-actions a").href, "«Открыть самое дешёвое» ведёт не туда");
  for (const c of cells) {
    c.show.click();
    check($("#home-result .lots .lot-actions a").href === c.low.href, "самая низкая цена и список площадки расходятся: " + c.name.textContent);
    check(all("#home-result .lots .lot-place").every((p) => c.name.textContent.includes(p.textContent.split(",")[0])), "в списке чужая площадка");
  }
  const where = all(".filters select").find((s) => [...s.options].some((o) => o.value === "avito"));
  where.value = ""; where.dispatchEvent(new w.Event("change"));
  check(all(".filters select").length >= 3, "нет фильтров по найденному");
  check(/сегодня|вчера|назад/.test($("#home-result").textContent), "у объявлений Avito нет давности");
  for (const s of all(".filters select")) {
    for (const o of [...s.options]) { s.value = o.value; s.dispatchEvent(new w.Event("change")); }
    s.value = s.options[0].value;
    s.dispatchEvent(new w.Event("change"));
  }
  all(".more-row button")[0]?.click();
  check(all("#home-result .lot").length === 24, "«Показать ещё» не добавил карточек");
  const photo = $(".filters .check input");
  photo.checked = true;
  photo.dispatchEvent(new w.Event("change"));
  check(all("#home-result .lot").every((c) => c.querySelector(".lot-pic")?.style.backgroundImage || c.querySelector("img")),
        "фильтр «только с фото» пропустил карточку без фото");
  check(/Недавно/.test($("#recent").textContent), "запрос не попал в недавние");
  // «Следить» берёт условия из фильтров
  photo.checked = false;
  photo.dispatchEvent(new w.Event("change"));
  const cond = all(".filters select")[0];
  cond.value = "used";
  cond.dispatchEvent(new w.Event("change"));
  check(/Состояние не указано/.test($(".lots").textContent), "фильтр «б/у» спрятал объявления без состояния");
  let file; const make = w.URL.createObjectURL, drop = w.URL.revokeObjectURL; w.URL.createObjectURL = (b) => { file = b; return "#csv"; }; w.URL.revokeObjectURL = () => {};
  all("button").find((b) => /Скачать таблицей/.test(b.textContent))?.click();
  const csv = file ? await new Promise((ok) => { const r = new w.FileReader(); r.onload = () => ok(r.result); r.readAsText(file); }) : "";
  check(/;Пометки;/.test(csv) && !/;UYE;/.test(csv) && !/;\d+\.\d+;/.test(csv), "таблица: нет пометок, UYE или дробь с точкой: " + csv.slice(0, 200));
  w.URL.createObjectURL = make; w.URL.revokeObjectURL = drop;
  const top = all(".filters input[type=number]")[1];
  top.value = "6000000";
  top.dispatchEvent(new w.Event("input"));
  all("button").find((b) => /Следить за/.test(b.textContent))?.click();
  await sleep(1500);
  $('.tab[data-view="saved"]').click();
  await sleep(1500);
  check(/iphone 13 128.*до 6 000 000 сум · б\/у/.test($("#saved").textContent.replace(/\s+/g, " ")),
        "в «Сохранённом» нет слежения с условиями: " + $("#saved").textContent.replace(/\s+/g, " ").slice(0, 160));
  all("#saved button").find((b) => /Не следить/.test(b.textContent))?.click();
  await sleep(1500);
  check(/Пока ни за чем/.test($("#saved").textContent), "«Не следить» не убрал слежение");
  // охота: без прибыли не сохраняется, с ней живёт отдельно от обычного слежения
  $('.tab[data-view="home"]').click();
  $("#hunt-on").click();
  const hunt = all("button").find((b) => /Охотиться за/.test(b.textContent));
  hunt?.click();
  check(/какая прибыль/.test($("#home-result .watch").textContent), "охота без прибыли не попросила её указать");
  $("#hunt-gain").value = "500000";
  $("#hunt-max").value = "4000000";
  hunt?.click();
  await sleep(1500);
  $('.tab[data-view="saved"]').click();
  await sleep(1500);
  check(/охота, прибыль от 500 000 сум.*до 4 000 000 сум/.test($("#saved").textContent.replace(/\s+/g, " ")),
        "в «Сохранённом» нет охоты с условиями: " + $("#saved").textContent.replace(/\s+/g, " ").slice(0, 160));
  all("#saved button").find((b) => /Не следить/.test(b.textContent))?.click();
  await sleep(1500);
  // перепродажа у себя: выгодные объявления с чистой разницей, расходы включаются галочкой
  $('#modes [data-mode="flip"]').click();
  all(".board input").forEach((i) => { i.checked = ["olx"].includes(i.value); });
  await search(page, "iphone 13 128");
  const flips = () => all("#home-result .flip-sum").map((x) => x.textContent);
  const clean = flips();
  check(clean.length > 0 && clean.every((x) => x.startsWith("Разница")), "нет выгодных объявлений с чистой разницей: " + clean[0]);
  const notes = () => all("#home-result .lotsbox .lot-why").map((x) => x.textContent);
  check(notes().length === all("#home-result .lotsbox .lot").length && notes().includes("Есть в подборке выше"), "на карточках нет причины: " + notes()[0]);
  $('[data-cost="reserve"]').click();
  check(flips().some((x) => x.startsWith("Останется")) && flips()[0] !== clean[0], "галочка расходов не пересчитала прибыль");
  $('[data-cost="reserve"]').click();
  check(flips()[0] === clean[0], "после снятия галочки не вернулась чистая разница");
  // «Не показывать»: карточка сменяется строкой с «Вернуть», скрытое видно в «Сохранённом»
  const first = $("#home-result .lotsbox .lot"), title = first.querySelector(".lot-title").textContent;
  [...first.querySelectorAll(".hide button")].find((b) => /Только это/.test(b.textContent)).click();
  await sleep(700);
  check(/Объявление скрыто/.test($("#home-result .hidden-lot")?.textContent) && !first.isConnected, "объявление не скрылось");
  $('.tab[data-view="saved"]').click();
  await sleep(1200);
  check(/Скрытое: 1/.test($("#saved").textContent) && $("#saved").textContent.includes(title), "скрытого нет в «Сохранённом»");
  $('.tab[data-view="home"]').click();
  [...$("#home-result .hidden-lot").querySelectorAll("button")].find((b) => /Вернуть/.test(b.textContent)).click();
  await sleep(700);
  check(first.isConnected && !$("#home-result .hidden-lot"), "скрытое объявление не вернулось");
  // магазины: закрытый магазин объясняет отказ, слова сохраняются и убираются
  $('.tab[data-view="demand"]').click(); await sleep(600);
  $("#demand-go").click(); for (let i = 0; i < 60 && ($("#demand-go").disabled || !$("#demand-body table")); i++) await sleep(250);
  check($("#demand-body table") && /iPhone 13/.test($("#demand-body").textContent), "спрос не собрался: " + $("#demand-status").textContent);
  $('.tab[data-view="shops"]').click();
  await sleep(700);
  $("#shop-url").value = "https://www.ozon.ru/product/1";
  $("#shop-url").closest("form").dispatchEvent(new w.Event("submit", { cancelable: true }));
  await sleep(700);
  check(/не пускает программы/.test($("#shops").textContent), "нет объяснения про закрытый магазин: " + $("#shops").textContent.slice(0, 200));
  $('.tab[data-view="home"]').click();
  // прибыль задана слишком большой: вместо пустоты видно ближайшее
  $("#home-gain").value = "900000000";
  await search(page, "iphone 13 128");
  check(/С прибылью от .* ничего нет/.test($("#home-result").textContent) && flips().length > 0, "не показано ближайшее к заданной прибыли");
  $("#home-gain").value = "";
  // между странами: у каждой страны свой город
  $('#modes [data-mode="resell"]').click();
  all(".board input").forEach((i) => { i.checked = ["olx", "avito"].includes(i.value); });
  $(".board input").dispatchEvent(new w.Event("change"));
  check(all("#towns input").length === 2, "нет поля города для каждой страны");
  $('[data-town="UZ"]').value = "Ташкент"; $('[data-town="UZ"]').dispatchEvent(new w.Event("input"));
  await search(page, "iphone 13 128");
  check(/OLX.uz, Ташкент/.test($("#home-result .tablewrap").textContent), "город не попал в поиск: " + $("#home-result .tablewrap").textContent.slice(0, 120));
  check(/Разница/.test($("#home-result .deal-sum")?.textContent), "между странами нет чистой разницы");
  $('[data-cost="shipping"]').click();
  const cost = () => $("#home-result .calc").textContent.match(/Доставка-([\d\s]+)/)?.[1].replace(/\s/g, "");
  check(Number(cost()) > 0, "пустое поле не дало среднюю доставку");
  const ownShip = $('[data-cost="shipping"]').closest(".cost").querySelector("input[type=number]");
  ownShip.value = "50000"; ownShip.dispatchEvent(new w.Event("change"));
  check(cost() === "50000", "своя цена доставки не подставилась: " + cost());
  // пару площадок для перепродажи выбирает пользователь, она общая для «Сбора» и «Сделок»
  check(d.querySelectorAll("#scan-buy option").length > 40, "в «Сборе» нет выбора площадок");
  $("#scan-buy").value = "avito"; $("#scan-sell").value = "olx";
  $("#scan-sell").dispatchEvent(new w.Event("change"));
  $("#in-q").value = "iphone 13";
  $("#btn-scan").click();
  await sleep(2500);
  check(/Avito: найдено 30/.test($("#scan-log").textContent), "сбор не прошёл: " + $("#scan-log").textContent.slice(0, 200));
  check($("#dir-buy").value === "avito" && $("#dir-sell").value === "olx", "«Сделки» не взяли пару из «Сбора»");
  // одна площадка с обеих сторон: перепродажа внутри неё, а не ошибка
  $("#in-margin").value = "5"; $("#in-profit").value = "0";
  $("#dir-sell").value = "avito"; $("#dir-sell").dispatchEvent(new w.Event("change"));
  await sleep(1500);
  check(all("#deals .flip").length > 0, "нет перепродажи внутри одной площадки: " + $("#deals").textContent.slice(0, 160));
  // товар вписывается прямо в «Сделках»
  $("#deal-q").value = "iphone 13";
  $("#deal-form").dispatchEvent(new w.Event("submit", { cancelable: true }));
  await sleep(2500);
  check($("#in-q").value === "iphone 13" && !$("#deal-status").textContent && all("#deals .flip").length > 0, "поиск товара в «Сделках» не сработал: " + $("#deal-status").textContent + $("#deals").textContent.slice(0, 120));
  // разделы: выбор площадки, список и находки
  $('.tab[data-view="market"]').click();
  await sleep(1500);
  check(d.querySelectorAll("#cat-source option").length > 40, "в скане нет выбора площадки");
  const phones = all("#cats button.cat").find((b) => b.textContent === "Телефоны");
  check(!!phones, "разделы не загрузились: " + $("#cats").textContent.slice(0, 160));
  phones?.click();
  $("#btn-cat").click();
  await sleep(2500);
  check(all("#cat-panel .flip").length > 0 && all("#cat-panel .lot").length > 5, "в разделе нет находок: " + $("#cat-panel").textContent.slice(0, 160));
  check(w.location.hash === "#market", "вкладка не попала в адрес: " + w.location.hash);
  // бюджет и прибыль: дороже бюджета не показывается ни в находках, ни в списке
  $('.tab[data-view="home"]').click();
  $('#modes [data-mode="flip"]').click();
  $("#home-budget").value = "4000000";
  $("#home-gain").value = "100000";
  await search(page, "iphone 13 128");
  const sums = all("#home-result .lot-price").map((x) => Number(x.textContent.replace(/\D/g, "")));
  check(!$("#flip-terms").hidden && sums.length > 0 && sums.every((x) => x <= 4010000), "бюджет не ограничил находки: " + sums.slice(0, 8));
  $("#home-budget").value = $("#home-gain").value = "";
  check(w.location.hash.includes("q=iphone"), "в адресе нет ссылки на поиск");
  // склад: своя вещь, доплата и продажа с прибылью
  const press = (sel, rx) => all(sel).find((b) => rx.test(b.textContent))?.click();
  const fill = async (value) => { $("#stock .saved-row input").value = value; $("#stock .saved-row form").dispatchEvent(new w.Event("submit", { cancelable: true })); await sleep(700); };
  $('.tab[data-view="stock"]').click();
  await sleep(700);
  $("#own-name").value = "Лампа"; $("#own-buy").value = "100000";
  $("#stock .own-form").dispatchEvent(new w.Event("submit", { cancelable: true }));
  await sleep(700);
  press("#stock button", /Вложил/); await fill("20000");
  check(/куплено за 100 000 сум · вложено 20 000 сум/.test($("#stock").textContent.replace(/\s+/g, " ")), "склад не записал вложения: " + $("#stock").textContent.slice(0, 200));
  press("#stock button", /Продал/); await fill("170000");
  check(/Прибыль 50 000 сум/.test($("#stock").textContent.replace(/\s+/g, " ")), "склад не посчитал прибыль: " + $("#stock").textContent.slice(0, 200));
  press("#stock button", /^Убрать/); press("#stock button", /Да, убрать/);
  await sleep(700);
  check(!/Лампа/.test($("#stock").textContent), "вещь не убралась со склада");
  // собранное: из настроек, сначала площадки своей страны
  $("#btn-open-feed").click();
  await sleep(700);
  check(all("#feed .card").length > 0 && all("#feed .dir-tag").every((x) => x.textContent === "OLX.uz") && !/ new | used /.test($("#feed").textContent),
        "в собранном чужая страна или непереведённое состояние: " + $("#feed").textContent.replace(/\s+/g, " ").slice(0, 160));
  $('.tab[data-view="sites"]').click();
  await sleep(700);
  check(all("#sites .site").length > 40, "нет списка площадок");
  page.errors.forEach((e) => problems.push("ошибка JS (ru): " + e));
  w.close();
}

async function english() {
  const page = await open("en");
  const { w, d } = page;
  d.querySelectorAll(".board input").forEach((i) => { i.checked = ["olx", "avito"].includes(i.value); });
  await search(page, "iphone 13 128");
  d.querySelector("#btn-check-update").click(); await sleep(400);
  check(!/[а-яё]/i.test(d.querySelector("#update-note").textContent), "ответ о новой версии не переведён");
  (await pet(w, d)).forEach((t) => { if (/[а-яё]/i.test(t)) problems.push("мамонт не переведён: " + t); });
  await fetch(new URL("/api/stock", base), { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: "Lamp", buy_rub: 1000, extra_rub: 200 }) });
  for (const view of ["stock", "sites", "market", "deals", "saved"]) { d.querySelector(`.tab[data-view="${view}"]`).click(); await sleep(700); }
  const left = new Set();
  const walk = (n) => {
    if (n.nodeType === 3) {
      const t = n.data.trim();
      if (/[а-яё]/i.test(t) && !n.parentElement.closest(".lot-title,.saved-link,.title a,script,style,textarea,.lot-meta,.lot-place,.cats")) left.add(t.slice(0, 80));
    } else if (n.nodeType === 1 && !n.hidden) n.childNodes.forEach(walk);
  };
  walk(d.body);
  [...left].filter((t) => !/Ташкент/.test(t)).forEach((t) => problems.push("нет перевода: " + t));
  page.errors.forEach((e) => problems.push("ошибка JS (en): " + e));
  w.close();
}

async function tabs() {
  const page = await open("ru");
  const { w, d } = page, $ = (s) => d.querySelector(s);
  // смена страны забывает всё от прежней: находки, город, суммы, валюту, пары и галочки
  const pick = (code) => { $("#home-country").value = code; $("#home-country").dispatchEvent(new w.Event("change")); };
  const marked = () => [...d.querySelectorAll("#boards input:checked")].map((i) => i.value).join();
  pick("UZ"); await sleep(300);
  await search(page, "iphone 13 128");
  check($("#home-result .lot"), "поиск перед сменой страны пуст");
  $("#home-city").value = "Ташкент"; $("#home-budget").value = "5000000"; $("#home-margin").value = "20"; $("#home-cur").value = "USD"; $("#home-cur").dispatchEvent(new w.Event("change"));
  d.querySelectorAll('.board input[value="listam"]').forEach((i) => { i.checked = true; i.onchange?.(); });
  $("#pair-buy").value = "olx";
  pick("RU"); await sleep(300);
  check(!$("#home-result").textContent && !d.querySelector("#home-result .lot"), "находки прежней страны остались");
  check(["#home-city", "#home-budget", "#home-margin", "#pair-buy"].every((s) => !$(s).value), "поля прежней страны не очистились");
  check(marked() === "avito", "площадки прежней страны остались: " + marked());
  check($("#home-cur").value === "USD" && $("#cat-source").value === "avito", "выбранная валюта слетела или площадка скана осталась: " + $("#home-cur").value + " " + $("#cat-source").value);
  // «Цены в»: вписанная сумма переводится, пусто возвращает валюту страны
  const inCurrency = async (c) => { $("#home-cur").value = c; $("#home-cur").dispatchEvent(new w.Event("change")); await sleep(150); };
  await inCurrency("RUB"); $("#home-budget").value = "10000"; await inCurrency("UZS");
  check(Number($("#home-budget").value) > 100000, "бюджет не перевёлся в сумы: " + $("#home-budget").value);
  await inCurrency(""); check(Math.abs(Number($("#home-budget").value) - 10000) < 50, "валюта страны не вернулась: " + $("#home-budget").value);
  $("#home-budget").value = "";
  check($("#home-q").value === "iphone 13 128", "запрос потерялся");
  check($("#btn-backup") && $("#btn-restore"), "нет копии данных");
  $("#home-country").value = "RU"; $("#home-country").dispatchEvent(new w.Event("change"));
  check($("#dir-buy").value === "avito" && $("#dir-sell").value === "avito" && !w.localStorage.getItem("route"), "«Между площадками» не взяла площадку своей страны");
  for (const code of ["GE", "RU", "PL"]) { // чужой магазин не лежит среди своих
    $("#home-country").value = code; $("#home-country").dispatchEvent(new w.Event("change", { bubbles: true }));
    const shops = [...$("#boards-shops").querySelectorAll("input")].map((i) => i.value);
    check(code === "RU" ? shops.includes("ozon") && !shops.includes("ebay") : !shops.length && $("#boards-shop").hidden, "чужие магазины в стране " + code + ": " + shops);
    check(!!d.querySelector("#boards-more input[value=ebay]"), "чужой магазин негде отметить: " + code);
  }
  check(![...$("#dir-sell").options, ...$("#cat-source").options].some((o) => o.value === "ozon"), "продать предлагают в сетевой магазин");
  $("#tab-resale").click();
  check($("#subtabs").hidden && $("#view-market").classList.contains("active"), "«Что перепродать» не открыла скан раздела");
  check(["#btn-open-routes", "#btn-open-sites", "#btn-open-feed", "#home-margin", "#pair-buy", "#pair-sell"].every((x) => $(x)), "пропали кнопки или условия из старого меню");
  // раздел только выбирается: скан запускает кнопка, а смена города убирает находки из прежнего
  for (let i = 0; i < 200 && !d.querySelector("#cats .cat.sub"); i++) {
    if ($("#cat-source").value !== "olx") { $("#cat-source").value = "olx"; $("#cat-source").dispatchEvent(new w.Event("change")); }
    await sleep(100);
  }
  const real = w.fetch, scans = [];
  w.fetch = (url, opts) => { if (String(url).includes("/api/section") && opts?.method === "POST") scans.push(JSON.parse(opts.body || "{}").city); return real(url, opts); };
  const town = (name) => { $("#cat-city").value = name; $("#cat-city").dispatchEvent(new w.Event("change")); };
  d.querySelector("#cats .cat.sub").click(); await sleep(200);
  check(!scans.length && /Сканировать/.test($("#cat-panel").textContent), "выбор раздела сам запустил скан");
  town("Ташкент"); check(!scans.length, "ввод города сам запустил скан");
  $("#btn-cat").click(); await sleep(200);
  check(scans.join() === "Ташкент" && /Ташкент/.test($("#cat-panel h2").textContent), "скан ушёл не с тем городом: " + scans);
  town("Самарканд");
  check(scans.length === 1 && /Город изменился/.test($("#cat-panel").textContent), "находки прежнего города остались");
  $("#btn-known").click(); await sleep(300);
  check(/Самарканд/.test($("#cat-panel h2").textContent), "«Из уже собранного» без города");
  w.fetch = real;
  for (const tab of d.querySelectorAll(".tab[data-view]")) {
    tab.click();
    await sleep(1200);
    const view = $("#view-" + tab.dataset.view), text = view?.textContent || "";
    check(view?.classList.contains("active"), "вкладка «" + tab.textContent + "» не открылась");
    check(!/Не загрузилось|undefined|NaN/.test(text), "на вкладке «" + tab.textContent + "»: " + text.replace(/\s+/g, " ").slice(0, 120));
  }
  page.errors.forEach((e) => problems.push("ошибка JS (вкладки): " + e));
  w.close();
}

// пункты 39-57 списка неточностей: то, что видно только на странице
async function issues() {
  const page = await open("ru");
  const { w, d } = page, $ = (s) => d.querySelector(s), all = (s) => [...d.querySelectorAll(s)], text = (s) => $(s).textContent.replace(/\s+/g, " ");
  const fire = (n, type) => n.dispatchEvent(new w.Event(type, { cancelable: true, bubbles: true })), real = w.fetch;
  const pick = async (code) => { $("#home-country").value = code; fire($("#home-country"), "change"); await sleep(300); };
  const patchJob = (fix) => { w.fetch = async (u, o) => { const r = await real(u, o); if (!String(u).includes("/api/job/")) return r; const j = await r.json(); if (j.state === "done") fix(j); return new Response(JSON.stringify(j), { headers: { "Content-Type": "application/json" } }); }; };
  const only = (...keys) => all(".board input").forEach((i) => { i.checked = keys.includes(i.value); });
  await pick("UZ"); only("olx");
  // 39: страну сменили посреди поиска
  $("#home-q").value = "iphone 13 128"; fire($("#home-form"), "submit"); await sleep(50);
  check($("#home-go").disabled, "39: поиск не начался");
  await pick("RU");
  check(!$("#home-go").disabled, "39: «Найти» осталась серой после смены страны");
  await sleep(2500);
  check(!$("#home-result .lot"), "39: показан ответ прежней страны");
  await search(page, "iphone 13 128");
  check($("#home-result .lot"), "39: новый поиск не запустился");
  // «Остановить» стоит на месте «Найти», пока идёт поиск
  let halted = 0; w.fetch = (u, o) => { if (/\/stop$/.test(String(u))) halted += 1; return real(u, o); };
  fire($("#home-form"), "submit"); await sleep(400);
  check(!$("#home-halt").hidden && $("#home-go").hidden, "нет кнопки «Остановить» во время поиска");
  check(w.scrolled.at(-1) === "home-status" && [...$("#home-result").querySelectorAll("button")].some((b) => b.textContent === "Остановить"), "поиск начался, а страница осталась на поле ввода");
  $("#home-halt").click();
  check($("#home-halt").hidden && !$("#home-go").hidden && !$("#home-go").disabled && /остановлен/.test($("#home-status").textContent), "поиск не остановился");
  await sleep(2000); w.fetch = real;
  check(!$("#home-result .lot") && halted === 1, "после остановки показана выдача или программа ищет дальше: " + halted);
  await search(page, "iphone 13 128"); check($("#home-result .lot") && $("#home-halt").hidden, "после остановки поиск не запускается");
  // 41: режим сменили посреди поиска
  await pick("UZ"); only("olx");
  fire($("#home-form"), "submit"); await sleep(50);
  $('#modes [data-mode="flip"]').click();
  check(!$("#home-go").disabled && /нажми «Найти»/.test($("#home-status").textContent), "41: после смены режима не сказано искать заново");
  await sleep(2500);
  check(!$("#home-result").textContent, "41: ответ прежнего режима нарисован в новом");
  // 56: бюджет меньше нуля
  $("#home-budget").value = "-100"; fire($("#home-form"), "submit"); await sleep(50);
  check(/меньше нуля/.test($("#home-status").textContent) && !$("#home-go").disabled, "56: бюджет -100 молча принят");
  $("#home-budget").value = ""; $('#modes [data-mode="buy"]').click(); only("olx", "avito");
  await search(page, "iphone 13 128");
  const [lo, hi] = all(".filters input[type=number]"), count = () => text(".filters-info");
  lo.value = "4000000"; fire(lo, "input"); hi.value = "6000000"; fire(hi, "input"); const right = count();
  lo.value = "6000000"; fire(lo, "input"); hi.value = "4000000"; fire(hi, "input");
  check(count() === right && /^Подходит/.test(right), "56: перевёрнутые границы цены: " + count() + " вместо " + right);
  // 45: адрес, порядок, «Назад» и ссылки на вкладки
  const order = all(".filters select").find((s) => [...s.options].some((o) => o.value === "dear"));
  order.value = "dear"; fire(order, "change");
  check(/sort=dear/.test(w.location.hash), "45: порядок не попал в адрес: " + w.location.hash);
  const first = $("#home-result .lot");
  $('.tab[data-view="stock"]').click(); await sleep(300);
  check(w.location.hash === "#stock", "45: вкладка не попала в адрес");
  w.history.back(); await sleep(500);
  check($("#view-home").classList.contains("active") && $("#home-result .lot") && $("#home-result .lotsbox").isConnected && first.isConnected !== undefined && !$("#home-go").disabled, "45: «Назад» не вернул к найденному");
  for (const tab of ["demand", "search", "stock"]) { w.location.hash = tab; await sleep(400); check($("#view-" + tab).classList.contains("active"), "45: ссылка #" + tab + " не открылась"); }
  w.location.hash = "q=iphone+13&sort=dear"; await sleep(500);
  for (let i = 0; i < 60 && $("#home-go").disabled; i++) await sleep(250);
  const sums = all("#home-result .lotsbox .lot-price").map((x) => Number(x.textContent.replace(/\D/g, "")));
  check(sums.length > 2 && sums.every((x, i) => !i || sums[i - 1] >= x), "45: порядок из ссылки потерян: " + sums.slice(0, 5));
  // 40: после пустой выдачи прежние фильтры не попадают в слежение
  const f = all(".filters input[type=number]"); f[0].value = "4000000"; fire(f[0], "input"); f[1].value = "5000000"; fire(f[1], "input");
  await search(page, "холодильник artel");
  check(/ничего не нашлось/.test(text("#home-result")), "40: ожидалась пустая выдача");
  let sent; w.fetch = (u, o) => { if (String(u).endsWith("/api/watch") && o?.method === "POST") sent = JSON.parse(o.body); return real(u, o); };
  all("button").find((b) => /^Следить за/.test(b.textContent)).click(); await sleep(700);
  check(sent && sent.price_min === null && sent.price_max === null && sent.condition === "", "40: слежение взяло фильтры прошлого поиска: " + JSON.stringify(sent));
  // 42: промолчала главная площадка
  patchJob((j) => { const m = j.result?.markets?.find((x) => x.source === "avito"); if (m) Object.assign(m, { error: "нет связи", count: 0, items: [] }); });
  await search(page, "холодильник artel");
  check(/^Не ответили: Avito/.test(text("#home-result .nothing h2")) && !/латиницей/.test(text("#home-result")) && all("#home-result button").some((b) => /Повторить поиск/.test(b.textContent)), "42: совет вместо «Avito не ответила»: " + text("#home-result").slice(0, 160));
  w.fetch = real;
  // 46: текст и ноль в настройках, комиссия без хвоста
  await real("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ econ: { fees_pct: 0.07 } }) });
  $("#btn-settings").click(); await sleep(400);
  check($("#in-fees").value === "7", "46: комиссия открылась как " + $("#in-fees").value);
  const save = async () => { $("#btn-save").click(); await sleep(400); return text("#save-note"); };
  $("#in-fees").value = "abc"; check(/впиши число: Сборы/.test(await save()), "46: текст сохранён как ноль: " + text("#save-note"));
  $("#in-fees").value = "7"; $("#in-score").value = "0"; check(/порог схожести/.test(await save()), "46: ноль в похожести: " + text("#save-note"));
  $("#in-score").value = "5"; check(/порог схожести/.test(await save()), "46: похожесть 5: " + text("#save-note"));
  $("#in-score").value = "0.55"; check(/^сохранено/.test(await save()), "46: верное не сохранилось: " + text("#save-note"));
  // 47: проверка Avito всегда чем-то кончается
  w.fetch = (u, o) => (String(u).includes("/api/probe") ? Promise.reject(new TypeError("нет")) : real(u, o));
  $("#btn-probe").click(); await sleep(200);
  check(/не отвечает/.test(text("#probe-note")) && !$("#btn-probe").disabled, "47: ошибка проверки не показана: " + text("#probe-note"));
  w.fetch = (u, o) => (String(u).includes("/api/probe") ? new Promise(() => {}) : real(u, o));
  w.eval("state.probeWait = 200"); $("#btn-probe").click(); await sleep(500);
  check(/нет ответа/.test(text("#probe-note")), "47: проверка зависла: " + text("#probe-note"));
  // 49: ошибки по-русски
  w.fetch = real; $("#drawer").classList.remove("open"); $('.tab[data-view="stock"]').click(); await sleep(400);
  $("#own-name").value = "а"; $("#own-buy").value = "0"; fire($("#stock .own-form"), "submit"); await sleep(400);
  check(/Название: нужно/.test(text("#stock")) && !/should/.test(text("#stock")), "49: английская ошибка на складе: " + text("#stock").slice(-160));
  // 54: продал в минус
  await real("/api/stock", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: "Чайник", buy_rub: 1000 }) });
  $('.tab[data-view="stock"]').click(); await sleep(500);
  all("#stock button").find((b) => /Продал/.test(b.textContent)).click();
  $("#stock .saved-row input").value = String(500 / w.eval("home.rates.UZS")); fire($("#stock .saved-row form"), "submit"); await sleep(600);
  check(/в минус на 50%/.test(text("#stock")) && !/-50%/.test(text("#stock")), "54: убыток назван прибылью: " + text("#stock").slice(0, 200));
  // 53: у валюты показа нет курса
  $('.tab[data-view="home"]').click(); await search(page, "iphone 13 128");
  w.eval("delete home.rates.JPY; home.cur = 'JPY'; renderHome(home.last)");
  check($(".filters input[type=number]").placeholder === "₽" && /₽/.test(text("#home-result .lot-price")), "53: значок ¥ у цен в рублях");
  // 57: сначала проверка файла, потом вопрос
  let asked = 0; w.confirm = () => { asked += 1; return false; };
  const give = async (blob) => { Object.defineProperty($("#restore-file"), "files", { configurable: true, value: [blob] }); $("#restore-file").onchange({ target: { files: [blob], value: "" } }); await sleep(600); };
  const zip = (body) => { w.fetch = (u, o) => real(u, { ...o, ...(String(u).includes("/api/restore") ? { body } : {}) }); };
  zip("не копия"); await give(new w.Blob(["x"]));
  check(asked === 0 && /не копия/.test(text("#backup-note")), "57: спросил про замену до проверки файла: " + text("#backup-note"));
  w.fetch = (u, o) => (String(u).includes("check=1") ? Promise.resolve(new Response('{"ok":true}')) : real(u, o));
  await give(new w.Blob(["x"])); check(asked === 1, "57: про верную копию не спросил");
  // разницу съела доставка: говорим о ней, а не о бюджете
  const eaten = w.eval(`costs.on = ["shipping"]; costs.own = {}; flipBlock([{ source: "olx", count: 9, flips: [{ lot: { uid: "a:1", source: "olx" }, deal: { buy_rub: 470, sell_rub: 700, usual_shipping: 400, shipping_rub: 0 } }] }], { budget: 500 }).textContent`);
  check(/расходы съедают/.test(eaten) && !/Подними бюджет/.test(eaten), "вместо доставки советует бюджет: " + eaten);
  page.errors.forEach((e) => problems.push("ошибка JS (пункты 39-57): " + e));
  w.close();
}

// без имён идут все части; с именами только названные: их можно гонять рядом, каждую со своей программой
/* раздел «Обмен»: поиск с желанием и без, доплаты, своя оценка, тот же экран по-английски */
async function swap() {
  for (const lang of ["ru", "en"]) {
    const { w, d, errors } = await open(lang), $ = (q) => d.querySelector(q), all = (q) => [...d.querySelectorAll(q)];
    const country = $("#home-country"); country.value = "UZ"; country.dispatchEvent(new w.Event("change")); await sleep(300);
    $('.tab[data-view="swap"]').click(); await sleep(400);
    const find = async (mine, want) => {
      $("#swap-mine").value = mine; $("#swap-want").value = want; $("#swap-form").dispatchEvent(new w.Event("submit", { cancelable: true, bubbles: true }));
      for (let i = 0; i < 80 && !$(".swap-worth"); i++) await sleep(200);
    };
    $("#swap-form").dispatchEvent(new w.Event("submit", { cancelable: true, bubbles: true })); await sleep(50);
    check(/iPhone 13 128/.test($("#swap-status").textContent), "пустая форма обмена промолчала");
    await find("iPhone 13 128GB", "iPhone 15");
    const cards = () => all("#swap-body .swap-deal"), text = () => $("#swap-body").textContent;
    check(cards().length >= 5, "обменов мало: " + cards().length + " " + $("#swap-status").textContent);
    check(!/чёрный/.test(text()), "показан тот, кто против обмена");
    check(!/undefined|NaN|null/.test(text()), "в обмене пустые числа: " + (text().match(/.{20}(undefined|NaN|null).{20}/) || [])[0]);
    if (lang === "en") {
      const left = new Set(); const walk = d.createTreeWalker($("#view-swap"), 4);
      for (let n = walk.nextNode(); n; n = walk.nextNode()) if (/[а-яё]/i.test(n.textContent) && !n.parentElement.closest(".lot-title,.lot-meta,.lot-place,textarea,.watch ol")) left.add(n.textContent.trim().slice(0, 80));
      check(!left.size, "в «Обмене» не переведено: " + [...left].join(" | ")); check(!errors.length, errors.join("\n")); w.close(); continue;
    }
    check(/Готовы меняться: 2/.test(text()) && /хочет именно твою вещь/.test(text()) && /Магазины, берут вещь в зачёт: 1/.test(text()), "группы обмена: " + text().slice(0, 300));
    check(/Без цены/.test(text()), "обмен без цены потерялся");
    const press = (name) => all(".swap-tools .modes button").find((b) => b.textContent.startsWith(name)).click();
    press("Мне доплатят"); check(!cards().some((c) => c.classList.contains("pay")), "фильтр доплаты не сработал"); press("Все");
    const before = $(".swap-deal.pay strong").textContent; $(".swap-worth input").value = "1000000"; $(".swap-worth").dispatchEvent(new w.Event("submit", { cancelable: true, bubbles: true })); await sleep(400);
    check($(".swap-deal.pay strong").textContent !== before && /твоя оценка/.test(text()), "своя оценка не пересчитала доплату");
    $(".swap-worth").remove(); await find("iPhone 13 128GB", "");
    check(/PlayStation 5 Slim/.test(text()) && /Xiaomi 15/.test(text()) && !/Steam Deck/.test(text()), "без желания показано не то: " + text().slice(0, 300));
    check(all("#swap-recent button").length === 2, "недавние обмены не запомнились");
    // 156: стрелка не теряет ни остальные желания, ни свою вещь
    $("#swap-flip").click(); check($("#swap-mine").value === "iPhone 13 128GB" && /менять местами нечего/.test($("#swap-status").textContent), "156: стрелка стёрла свою вещь");
    $("#swap-want").value = "iPhone 16, Samsung S24, PS5"; $("#swap-flip").click();
    check($("#swap-mine").value === "iPhone 16" && $("#swap-want").value === "iPhone 13 128GB", "стрелка не меняет местами");
    $("#swap-flip").click(); check($("#swap-want").value === "iPhone 16, Samsung S24, PS5" && $("#swap-mine").value === "iPhone 13 128GB", "156: желания потерялись: " + $("#swap-want").value);
    // 160, 157: незнакомый город и лишнее желание названы
    $(".swap-worth").remove(); $("#swap-city").value = "Атлантида"; await find("iPhone 13 128GB", "iPhone 15, PS5, Steam Deck, MacBook Air M2");
    check(/Города «Атлантида» не знаю/.test(text()) && /Не искал: MacBook Air M2/.test(text()), "157, 160: " + text().slice(0, 300));
    // 161: недавний обмен возвращает город
    $("#swap-city").value = ""; $(".swap-worth").remove(); all("#swap-recent button")[0].click();
    check($("#swap-city").value === "Атлантида", "161: город прошлого обмена забыт"); for (let i = 0; i < 80 && !$(".swap-worth"); i++) await sleep(200);
    // 151: своей цены нет, честность обмена не обещаем. 155: ноль значит «не доплачиваю». 152: счётчики те же, что в заголовке
    $("#swap-city").value = ""; $(".swap-worth").remove(); await find("iPhone 13 128GB", "iPhone 15");
    const bare = w.eval('((d) => swapVerdict(d) + " " + swapGain({ deal: d, known: 5 }).textContent)({ kind: "pay", pay_rub: 27000, gain_rub: 0, value_rub: 60000, guess: true })');
    check(/По рынку с тебя около/.test(bare) && /не назвал/.test(bare) && !/честный/.test(bare), "151: " + bare);
    const counts = () => all(".swap-tools .modes small").map((n) => Number(n.textContent)), ready = () => Number($("#swap-ready").textContent.replace(/\D/g, ""));
    check(counts()[0] === ready() && counts()[0] >= counts()[1] + counts()[2] + counts()[3], "152: счётчики " + counts() + " при " + ready());
    const cap = $(".swap-tools input"); cap.value = "0"; cap.dispatchEvent(new w.Event("input", { bubbles: true }));
    check(counts()[0] === ready() && counts()[3] === 0 && !cards().some((c) => c.classList.contains("pay")), "155: ноль не убрал доплату: " + counts()); cap.value = ""; cap.dispatchEvent(new w.Event("input", { bubbles: true }));
    // 158: старая ошибка пересчёта уходит. 173: лишние нули замечены, нормальная цена возвращает всех
    const was = ready(), worth = async (v) => { $(".swap-worth input").value = v; $(".swap-worth").dispatchEvent(new w.Event("submit", { cancelable: true, bubbles: true })); await sleep(400); };
    await worth("0.1"); check(/Не получилось/.test($("#swap-status").textContent), "158: ошибки нет");
    await worth("90000000000"); check(ready() < was && /проверь нули/.test(text()) && !$("#swap-status").textContent, "173: " + ready() + " " + $("#swap-status").textContent);
    await worth("5000000"); check(ready() === was, "173: объявления не вернулись: " + ready() + " из " + was);
    // 174: сумма в письме в деньгах продавца
    const letter = w.eval('home.cur = "RUB"; swapLetter(swaps.data.ready.find((x) => x.deal.kind === "pay"))'); check(/Доплачу [\d\s\u00a0]+сум/.test(letter), "174: " + letter); w.eval('home.cur = "UZS"');
    country.value = "RU"; country.dispatchEvent(new w.Event("change")); await sleep(300);
    check(!$("#swap-body").children.length && all("#swap-sites input").some((i) => i.value === "avito"), "сменили страну, а обмены прежние");
    check(!errors.length, errors.join("\n")); w.close();
  }
}

/* пункты 58-143, которые видно только на странице */
async function night() {
  const page = await open("ru"), { w, d } = page, $ = (s) => d.querySelector(s), all = (s) => [...d.querySelectorAll(s)], real = w.fetch;
  const fire = (n, type) => n.dispatchEvent(new w.Event(type, { cancelable: true, bubbles: true })), tab = (v) => $(`.tab[data-view="${v}"]`).click();
  const till = async (ok) => { for (let i = 0; i < 80 && !ok(); i++) await sleep(100); return ok(); };
  $("#home-country").value = "UZ"; fire($("#home-country"), "change"); await sleep(300);
  // 76: город из запроса не остаётся на следующий поиск, вписанный руками остаётся
  const sent = []; w.fetch = (u, o) => { if (String(u).endsWith("/api/compare")) sent.push(JSON.parse(o.body)); return real(u, o); };
  await search(page, "iphone 13 ташкент"); check($("#home-city").value, "76: город из запроса не показан");
  await search(page, "iphone 13 128"); check(sent[1].city === "" && !$("#home-city").value, "76: город прилип к следующему поиску: " + sent[1].city);
  $("#home-city").value = "Ташкент"; fire($("#home-city"), "input");
  await search(page, "iphone 13"); check(sent[2].city === "Ташкент" && $("#home-city").value === "Ташкент", "76: вписанный город пропал");
  $("#home-city").value = ""; fire($("#home-city"), "input");
  // 64: щелчок по прошлому запросу посреди поиска начинает его
  $("#home-q").value = "iphone 13 128"; fire($("#home-form"), "submit"); await sleep(30);
  all("#recent button").find((b) => b.textContent === "iphone 13").click();
  await till(() => !$("#home-go").disabled);
  check(sent.at(-1).query === "iphone 13" && w.eval("home.asked") === "iphone 13", "64: прошлый запрос не начал искать: " + sent.at(-1).query);
  // 80: слово с минусом уходит в стоп-слова и в слежение
  await search(page, "iphone 13 -магазин");
  check(w.eval("home.last.stop") === "магазин" && !all("#home-result .lot-title").some((x) => /магазин/.test(x.textContent)), "80: слово с минусом не убрано");
  w.fetch = real;
  // 103: «Разница» равна разности показанных сумм
  const sums = w.eval(`home.rates = { RUB: 1, UZS: 1 / 155 }; home.cur = "UZS"; [leftText({ clean: true, buy_rub: 29097, sell_rub: 37935, profit_rub: 8838, margin: .3 }), cash(29097), cash(37935)]`)
    .map((s) => Number(s.replace(/\(.*/, "").replace(/\D/g, "")));
  check(sums[0] === sums[2] - sums[1], "103: разница не сходится: " + sums);
  // 190: «сегодня» и «вчера» по календарю
  const at = (days, h) => { const x = new Date(); x.setDate(x.getDate() - days); x.setHours(h, 0, 0, 0); return x; }, pad = (n) => String(n).padStart(2, "0"), ymd = (x) => [x.getFullYear(), pad(x.getMonth() + 1), pad(x.getDate())].join("-");
  const dated = [at(1, 23).toISOString(), at(0, 0).toISOString(), ymd(at(0, 12)), ymd(at(1, 12)), at(3, 23).toISOString()].map((v) => w.eval(`ago({ published_at: ${JSON.stringify(v)} })`));
  check(dated.join() === "вчера,сегодня,сегодня,вчера,3 дня назад", "190: " + dated);
  // 73, 87: цену не поняли или нет курса
  const barred = w.eval(`renderHome({ ...home.last, markets: [{ source: "vinted_it", title: "Vinted IT", country: "IT", currency: "EUR", count: 0, error: "blocked 403", closed: true, items: [], flips: [], repairs: [], reasons: {} }], links: [], cities: [] }); $("#home-result").textContent`);
  check(/Сюда программы не пускают/.test(barred) && !/через несколько минут/.test(barred), "закрытая площадка: советуем повторить, хотя это не поможет");
  const hint = w.eval(`renderHome({ ...home.last, markets: [], links: [], cities: [], price_left: "до 4,5" }); $("#home-result").textContent`);
  check(/Не понял цену «до 4,5»/.test(hint), "73: нет подсказки о цене");
  await search(page, "iphone 13 128");
  check(/Курса JPY нет/.test(w.eval(`renderHome({ ...home.last, price_unknown: "JPY" }); $("#home-result").textContent`)), "87: не сказано, что курса нет");
  // 140: прикинутый вес виден
  check(/Вес посылки прикинул: 5 кг/.test(w.eval(`home.last.weight_guess = 5; resellCard({ buy: "olx", sell: "avito", memory: "", deal: { buy_rub: 1, sell_rub: 9, shipping_rub: 2, duty_rub: 0, fees_rub: 0, reserve_rub: 0, profit_rub: 6, margin: 6 } }).textContent`)), "140: вес не назван");
  // 105: программа чтения экрана знает, какая вкладка открыта
  check(all("[aria-current=page]").length === 1 && $('.tab[data-view="home"]').getAttribute("aria-current") === "page", "105: открытая вкладка не помечена");
  tab("demand"); check(all("[aria-current=page]").map((x) => x.dataset.view).join() === "demand", "105: пометка не перешла на другую вкладку");
  // 143: «Остановить» у «Спроса» и у «Что перепродать»
  const jobs = {}; w.fetch = async (u, o) => {
    const path = String(u), reply = (x) => new Response(JSON.stringify(x), { headers: { "Content-Type": "application/json" } });
    if (o?.method === "POST" && /\/api\/(demand|section)$/.test(path)) { const id = path.split("/").pop(); jobs[id] = "running"; return reply({ job: id }); }
    const m = path.match(/\/api\/job\/(demand|section)(\/stop)?$/);
    if (!m) return real(u, o);
    if (m[2]) { jobs[m[1]] = "stopped"; return reply({ ok: true }); }
    return reply({ kind: m[1], state: jobs[m[1]], log: ["смотрю"], result: {}, error: "" });
  };
  await sleep(300); $("#demand-go").click(); await sleep(200);
  check(!$("#demand-halt").hidden && $("#demand-go").hidden, "143: у «Спроса» нет «Остановить»");
  $("#demand-halt").click(); await till(() => !$("#demand-go").hidden);
  check($("#demand-halt").hidden && /Остановил/.test($("#demand-status").textContent), "143: «Спрос» не остановился");
  tab("market"); await sleep(300); $("#cat-q").value = "iphone 13"; $("#btn-cat").click(); await sleep(200);
  check(!$("#btn-cat-halt").hidden && $("#btn-cat").hidden, "143: у скана нет «Остановить»");
  $("#btn-cat-halt").click(); await sleep(200);
  check(jobs.section === "stopped" && !$("#btn-cat").hidden && /Остановил/.test($("#cat-panel").textContent), "143: скан не остановился");
  w.fetch = real;
  // опоздавший ответ прежней площадки не затирает разделы выбранной
  tab("market"); let late; w.fetch = async (u, o) => { if (String(u).includes("sections?source=olx_kz")) await new Promise((r) => { late = r; }); return real(u, o); };
  const site = (v) => { if (![...$("#cat-source").options].some((o) => o.value === v)) { const o = d.createElement("option"); o.value = v; $("#cat-source").append(o); } $("#cat-source").value = v; fire($("#cat-source"), "change"); };
  site("olx_kz"); await till(() => late); site("olx"); await till(() => $("#cats .cat.sub")); late(); await sleep(400);
  check($("#cats .cat.sub"), "разделы пропали: ответ прежней площадки стёр список"); w.fetch = real;
  // 88, 89: пустой поиск по собранному и одна цена вместо двух
  let stale; w.fetch = async (u, o) => { const slow = String(u).includes("/api/listings") && !stale; if (slow) await new Promise((r) => { stale = r; }); return real(u, o); };
  tab("feed"); await till(() => stale); $("#in-feed-q").value = "такого товара нет"; $("#btn-feed").click(); await sleep(400); stale(); await sleep(400); w.fetch = real;
  check(await till(() => /Среди собранного такого нет/.test($("#feed").textContent)), "88: сказано, что ничего не собрано");
  $("#in-feed-src").value = "mine"; $("#in-feed-q").value = "iphone 13"; $("#btn-feed").click(); await till(() => $("#feed .price"));
  check($("#feed .price") && !$("#feed .price small"), "89: рядом две цены в одной валюте");
  // 69: снимок, который программа не примет, не проходит и на странице
  check(w.eval("SHOT_MAX") <= 2000000 / 3 * 4, "69: страница пропускает слишком большой снимок");
  page.errors.forEach((e) => problems.push("ошибка JS (пункты 58-143): " + e)); w.close();
}

const parts = { russian, english, tabs, issues, night, swap }, asked = process.argv.slice(3);
for (const name of asked.length ? asked : Object.keys(parts)) await parts[name]();
if (problems.length) {
  console.log("Страница: найдено " + problems.length);
  problems.forEach((p) => console.log(" - " + p));
  process.exit(1);
}
console.log("Страница: поиск, фильтры, «Показать ещё», «Следить», недавние, перевод и все вкладки работают");
process.exit(0);
