/* Спрос: что уходит быстро и на чём сейчас есть заработок */
const MOOD = { fast: "берут быстро", normal: "берут", slow: "продаётся долго" };
const demand = { source: "", sort: "speed", data: null, run: 0 };
function demandSites() {
  const own = state.sources.filter((s) => !s.retail && !s.keyless && s.country === home.country);
  return own.sort((a, b) => /^(olx|avito)/.test(b.key) - /^(olx|avito)/.test(a.key));
}
function demandSpeed(r) {
  const p = r.pace, box = el("div");
  if (p && p.days) box.append(el("strong", null, "за " + many(p.days, "день", "дня", "дней")));
  else if (p && p.over) box.append(el("strong", null, "дольше " + many(p.over, "дня", "дней", "дней")));
  else box.append(el("span", "muted", demand.data.tracked ? "ещё не знаю" : "не видно"));
  if (r.mood) box.append(el("span", "mood " + r.mood, MOOD[r.mood]));
  if (r.sold) box.append(el("span", "muted", "за неделю ушло: " + r.sold));
  return { node: box };
}
function demandGain(r) {
  if (!r.best) return { node: el("span", "muted", "сейчас нет") };
  const box = el("div"); box.append(outLink("cell-link", "до " + cash(r.best.deal.profit_rub), r.best.lot.url));
  box.append(el("span", "muted", "выгодных: " + r.deals)); return { node: box };
}
function demandTable() {
  const d = demand.data, gain = (r) => (r.best ? r.best.deal.profit_rub : 0);
  const rows = demand.sort === "gain" ? [...d.rows].sort((a, b) => gain(b) - gain(a)) : demand.sort === "count" ? [...d.rows].sort((a, b) => b.count - a.count) : d.rows;
  const open = (r) => { const b = button("cell-link saved-link", r.name, () => { document.querySelector('.tab[data-view="home"]').click(); setMode("flip"); $("#home-q").value = r.name; runSearch(); }); b.title = "Найти, что перепродать"; return { node: b }; };
  const t = table(["Товар", "Уходит", "Обычная цена", "Заработок", "Объявлений"], rows.map((r) => [open(r), demandSpeed(r), cash(r.median_rub), demandGain(r), r.count]));
  t.classList.add("goods"); return t;
}
function demandNote(d) {
  if (!d.tracked) return "На этой площадке не видно, что объявление ушло. Показываю цены и на чём можно заработать, скорость узнать нельзя.";
  if (d.rows.some((r) => r.pace && (r.pace.days || r.pace.over))) return "Скорость считаю по тому, за сколько дней объявления пропадают с площадки. Пропало не всегда значит продано, это оценка.";
  return "Скорость появится через несколько дней: программа запоминает объявления и смотрит, какие пропали. Собирай раз в день или включи сбор по расписанию.";
}
function drawDemand() {
  const d = demand.data, body = $("#demand-body"); body.innerHTML = "";
  $("#demand-at").textContent = d.at ? "Собрано " + new Date(d.at * 1000).toLocaleString(LOCALE, { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" }) : "";
  $("#demand-auto").checked = d.auto; $("#demand-sort").hidden = !d.rows.length;
  if (!d.rows.length) { body.append(el("p", null, "Пока пусто. Нажми «Собрать», посмотрю 14 ходовых товаров: телефоны, приставки, наушники, ноутбуки. Это займёт пару минут.")); return; }
  body.append(el("p", "muted", demandNote(d)), demandTable(), el("p", "muted table-hint", "Нажми на товар, чтобы найти, что перепродать. Заработок: разница цен без доставки и других расходов."));
}
async function loadDemand() {
  const sites = demandSites(), pick = $("#demand-source"), run = ++demand.run;
  if (!sites.some((s) => s.key === demand.source)) demand.source = sites[0]?.key || "";
  pick.replaceChildren(...sites.map((s) => { const o = el("option", null, s.title); o.value = s.key; return o; })); pick.value = demand.source;
  $("#demand-tools").hidden = !sites.length;
  if (!sites.length) { $("#demand-at").textContent = ""; $("#demand-body").replaceChildren(el("p", null, "Сначала выбери свою страну вверху.")); return; }
  try { const d = await api("/api/demand?source=" + demand.source); if (run === demand.run) { demand.data = d; drawDemand(); } }
  catch (e) { if (run === demand.run) $("#demand-body").replaceChildren(el("p", "note", "Не получилось: " + e.message)); }
}
$("#demand-source").onchange = (e) => { demand.source = e.target.value; $("#demand-status").textContent = ""; loadDemand(); };
$("#demand-sort").onchange = (e) => { demand.sort = e.target.value; if (demand.data) drawDemand(); };
$("#demand-auto").onchange = async (e) => {
  const box = e.target;
  try { await api("/api/demand/auto", { method: "POST", body: JSON.stringify({ source: demand.source, on: box.checked }) }); if (demand.data) demand.data.auto = box.checked; }
  catch (err) { box.checked = !box.checked; $("#demand-status").textContent = "Не получилось: " + err.message; }
};
$("#demand-go").onclick = async (e) => {
  const go = e.target, halt = $("#demand-halt"), line = $("#demand-status"); go.hidden = true; halt.hidden = false; halt.disabled = true; line.textContent = "Собираю…";
  try {
    const jid = (await api("/api/demand", { method: "POST", body: JSON.stringify({ source: demand.source }) })).job;
    halt.onclick = () => { halt.disabled = true; haltJob(jid); line.textContent = "Останавливаю…"; }; halt.disabled = false;
    const j = await watchJob(jid, (j) => { if (j.log.length && !halt.disabled) line.textContent = j.log.slice(-1)[0]; }), r = j.result;
    line.textContent = j.state === "stopped" ? "Остановил. Что успел собрать, осталось." : r.error ? "Собрал не всё: площадка перестала отвечать. Попробуй позже." : "";
    await loadDemand();
  } catch (err) { line.textContent = "Не получилось: " + err.message; }
  go.hidden = false; halt.hidden = true;
};
document.querySelector('.tab[data-view="demand"]').addEventListener("click", loadDemand);
