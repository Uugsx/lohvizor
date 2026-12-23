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
      w.fetch = (u, o) => fetch(new URL(u, base), o);
      w.localStorage.setItem("lang", lang);
      w.matchMedia = (q) => ({ matches: q.includes("light"), addEventListener() {} });  // система со светлой темой
      w.HTMLElement.prototype.scrollIntoView = () => {};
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

async function russian() {
  const page = await open("ru");
  const { w, d } = page, $ = (s) => d.querySelector(s), all = (s) => [...d.querySelectorAll(s)];
  check(d.documentElement.dataset.theme === "light", "тема не взята из системы");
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
  check(all(".spread rect").length > 0, "нет столбиков разброса цен");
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
  check(w.location.hash.includes("q=iphone"), "в адресе нет ссылки на поиск");
  page.errors.forEach((e) => problems.push("ошибка JS (ru): " + e));
  w.close();
}

async function english() {
  const page = await open("en");
  const { w, d } = page;
  d.querySelectorAll(".board input").forEach((i) => { i.checked = ["olx", "avito"].includes(i.value); });
  await search(page, "iphone 13 128");
  const left = new Set();
  const walk = (n) => {
    if (n.nodeType === 3) {
      const t = n.data.trim();
      if (/[а-яё]/i.test(t) && !n.parentElement.closest(".lot-title,.saved-link,.title a,script,style,textarea,.lot-meta,.lot-place")) left.add(t.slice(0, 80));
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
  $("#pro").checked = true;
  $("#pro").dispatchEvent(new w.Event("change"));
  for (const tab of d.querySelectorAll(".tab")) {
    tab.click();
    await sleep(1200);
    const view = $("#view-" + tab.dataset.view), text = view?.textContent || "";
    check(view?.classList.contains("active"), "вкладка «" + tab.textContent + "» не открылась");
    check(!/Не загрузилось|undefined|NaN/.test(text), "на вкладке «" + tab.textContent + "»: " + text.replace(/\s+/g, " ").slice(0, 120));
  }
  page.errors.forEach((e) => problems.push("ошибка JS (вкладки): " + e));
  w.close();
}

await russian();
await english();
await tabs();
if (problems.length) {
  console.log("Страница: найдено " + problems.length);
  problems.forEach((p) => console.log(" - " + p));
  process.exit(1);
}
console.log("Страница: поиск, фильтры, «Показать ещё», «Следить», недавние, перевод и все вкладки работают");
process.exit(0);
