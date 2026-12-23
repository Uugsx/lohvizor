/* Язык страницы. Русский текст лежит в разметке и коде, английский берётся из en.json (тот же словарь у бота). */
const LANG = (() => {
  let own = ""; try { own = localStorage.getItem("lang") || ""; } catch (e) { /* хранилище закрыто */ }
  return own || (/^(ru|uk|be|kk|ky|uz|tg|hy)/i.test(navigator.language || "") ? "ru" : "en");
})();
const LOCALE = LANG === "en" ? "en-GB" : "ru-RU";
const RAW = ".lot-title,.saved-link,.title a,script,style,textarea"; // названия товаров не переводим
const i18n = { table: {}, rules: [] };
document.documentElement.lang = LANG;

function tr(text) {
  if (LANG !== "en" || !/[а-яё]/i.test(text)) return text;
  const core = text.replace(/\s+/g, " ").trim(), put = (v) => text.match(/^\s*/)[0] + v + text.match(/\s*$/)[0];
  if (core in i18n.table) return put(i18n.table[core]);
  const parts = core.includes(" · "); // «куплено за 5 · лежит 3 дня»: короткое правило «{} дня» не должно съесть всю строку
  for (const [rx, value] of i18n.rules) {
    const m = parts && !rx.source.includes(" · ") ? null : rx.exec(core);
    if (m) { let n = 0; return put(value.replace(/\{\}/g, () => { const part = m[++n]; return i18n.table[part] || part; })); }
  }
  if (core.includes(" · ")) return put(core.split(" · ").map(tr).join(" · "));
  return text.replace(/(\d\s)(сум|сомони|сом|грн)(?![а-я])/g, (_, n, w) => n + { "сум": "UZS", "сомони": "TJS", "сом": "KGS", "грн": "UAH" }[w]);
}
function translateTree(node) {
  if (node.nodeType === 3) {
    if (node.parentElement?.closest(RAW)) return;
    const v = tr(node.data); if (v !== node.data) node.data = v;
    return;
  }
  if (node.nodeType !== 1 || (node.matches(RAW) && node.tagName !== "TEXTAREA")) return; // у поля ввода переводим только подписи
  ["placeholder", "title", "aria-label"].forEach((a) => {
    const old = node.getAttribute(a); if (!old) return;
    const v = tr(old); if (v !== old) node.setAttribute(a, v);
  });
  node.childNodes.forEach(translateTree);
}
const languageReady = LANG !== "en" ? Promise.resolve() : fetch("/static/en.json").then((r) => r.json()).then((table) => {
  i18n.table = table;
  i18n.rules = Object.keys(table).filter((k) => k.includes("{}")).sort((a, b) => b.length - a.length)
    .map((k) => [new RegExp("^" + k.split("{}").map((s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("(.+?)") + "$"), table[k]]);
  document.title = tr(document.title);
  translateTree(document.body);
  new MutationObserver((list) => list.forEach((m) => {
    if (m.type === "childList") m.addedNodes.forEach(translateTree); else if (m.type === "characterData") translateTree(m.target);
    else { const old = m.target.getAttribute(m.attributeName) || "", v = tr(old); if (v !== old) m.target.setAttribute(m.attributeName, v); }
  })).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["placeholder", "title", "aria-label"] });
}).catch((e) => console.warn("перевод не загрузился", e));

const named = (type) => { const names = new Intl.DisplayNames([LANG], { type }); return (code) => { const v = names.of(code) || code; return v[0].toUpperCase() + v.slice(1); }; };
const countryName = named("region"), currencyName = named("currency");
