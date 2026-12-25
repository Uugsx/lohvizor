/* «Сообщить о проблеме»: форма, потом показываем всё, что уйдёт, и только после этого кнопка «Отправить» */
const rep = { shot: "", draft: "" }, repBox = $("#report"), SHOT_SIDE = 1600, SHOT_MAX = 2660000;
function openReport() {
  $("#oops").hidden = true; repStep(false); $("#report-note").textContent = "";
  if (!repBox.open) repBox.showModal();
  $("#report-text").focus();
}
function repStep(check) { $("#report-form").hidden = check; $("#report-check").hidden = !check; $("#report-result").textContent = ""; }
$("#btn-report").onclick = openReport;
$("#report-close").onclick = () => repBox.close();

/* снимок пережимаем здесь же: меньше весит и не несёт места съёмки */
async function takeShot(file) {
  if (!file) return;
  const url = URL.createObjectURL(file), img = new Image();
  try {
    img.src = url; await img.decode();
    const k = Math.min(1, SHOT_SIDE / Math.max(img.naturalWidth, img.naturalHeight)), c = el("canvas");
    c.width = Math.max(1, Math.round(img.naturalWidth * k)); c.height = Math.max(1, Math.round(img.naturalHeight * k));
    const g = c.getContext("2d"); g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
    const data = [.85, .6, .35].map((q) => c.toDataURL("image/jpeg", q)).find((d) => d.startsWith("data:image/jpeg") && d.length < SHOT_MAX);
    if (!data) throw new Error("size");
    setShot(data); $("#report-note").textContent = "";
  } catch (e) { setShot(""); $("#report-note").textContent = "Снимок не открылся. Попробуй другой файл, PNG или JPG."; }
  URL.revokeObjectURL(url);
}
function setShot(data) {
  rep.shot = data; const t = $("#report-thumb");
  t.hidden = $("#report-unshot").hidden = !data; if (data) t.src = data; else { t.removeAttribute("src"); $("#report-shot").value = ""; }
}
$("#report-shot").onchange = (e) => takeShot(e.target.files[0]);
$("#report-unshot").onclick = () => setShot("");
$("#report-form").addEventListener("paste", (e) => { const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith("image/")); if (f) { e.preventDefault(); takeShot(f); } });

function repText(b) {
  const rows = [["Что случилось", b.text], ["Как ответить", b.contact], ["Версия", b.version], ["Система", b.system], ["Язык", b.lang], ["Ошибка", b.error], ["Место сбоя", b.trace], ["Снимок", rep.shot ? tr("приложен") : ""]];
  return rows.filter(([, v]) => v).map(([k, v]) => tr(k) + ": " + v).join("\n\n");
}
$("#report-form").onsubmit = async (e) => {
  e.preventDefault();
  const hide = [...document.querySelectorAll("#home-q, #deal-q, #home-city, input[type=search]")].map((i) => i.value).filter(Boolean).slice(0, 20);
  try {
    const p = await api("/api/report/preview", { method: "POST", body: JSON.stringify({ text: $("#report-text").value, contact: $("#report-contact").value, error: trouble.last, hide, lang: LANG, details: $("#report-details").checked }) });
    rep.draft = p.draft; repStep(true); $("#report-body").textContent = repText(p.body);
    $("#report-where").textContent = p.ready ? "Уйдёт автору программы, больше никто не увидит. Лишнее вырезано, проверь:" : "Прямая отправка пока не работает. Можно открыть заявку на GitHub: нужен аккаунт, и текст увидят все. Контакт и снимок в неё не попадут.";
    const back = button("quiet", "Исправить", () => repStep(false));
    $("#report-acts").replaceChildren(p.ready ? button("btn", "Отправить автору", (ev) => sendReport(ev.currentTarget)) : outLink("btn", "Открыть на GitHub", p.issue), back);
  } catch (err) { $("#report-note").textContent = "Не получилось: " + err.message; }
};
async function sendReport(b) {
  b.disabled = true; $("#report-result").textContent = "Отправляю…";
  try {
    const r = await api("/api/report/send", { method: "POST", body: JSON.stringify({ draft: rep.draft, shot: rep.shot.split(",")[1] || "" }) });
    if (r.ok) {
      $("#report-result").textContent = (rep.shot && !r.shot ? "Текст дошёл, снимок нет. Спасибо! Номер: " : "Дошло, спасибо! Номер: ") + r.id;
      $("#report-text").value = ""; setShot(""); trouble.last = "";
      $("#report-acts").replaceChildren(button("btn", "Закрыть", () => repBox.close())); return;
    }
    $("#report-result").textContent = r.why === "bad" ? "Сообщение не приняли. Нажми «Исправить», перепиши текст попроще и отправь снова." : r.why === "often" ? "Слишком много сообщений подряд. Попробуй позже или открой заявку на GitHub: её увидят все, без контакта и снимка." : "Не отправилось. Попробуй ещё раз или открой заявку на GitHub: её увидят все, без контакта и снимка.";
    if (!$("#report-acts a")) $("#report-acts").append(outLink("quiet", "Открыть на GitHub", r.issue));
  } catch (e) { $("#report-result").textContent = "Не получилось: " + e.message; }
  b.disabled = false;
}

/* рядом с ошибкой предлагаем сообщить; закрыл или сам пропал через полминуты */
let oopsTimer = 0;
document.addEventListener("oops", () => {
  const box = $("#oops"); if (repBox.open) return;
  box.replaceChildren(el("span", null, "Что-то сломалось."), button("btn", "Сообщить о проблеме", openReport), button("quiet", "Закрыть", () => { box.hidden = true; }));
  box.hidden = false; clearTimeout(oopsTimer); oopsTimer = setTimeout(() => { box.hidden = true; }, 30000);
});
window.addEventListener("error", (e) => { if (e.message && e.filename?.startsWith(location.origin)) oops(e.message + " (" + e.filename.split("/").pop() + ":" + e.lineno + ")"); });
