"use strict";
// Тема страницы: как в системе, пока не выбрана своя. Подключён в <head> до стилей, чтобы страница не мигала.
(() => {
  if (navigator.userAgent.includes("LohvizorPhone")) document.documentElement.classList.add("phone"); // приложение для телефона
  const light = matchMedia("(prefers-color-scheme: light)");
  let own = "";
  try { own = localStorage.getItem("theme") || ""; } catch (e) { /* хранилище закрыто */ }
  if (own !== "light" && own !== "dark") own = "";
  const paint = () => {
    const theme = own || (light.matches ? "light" : "dark");
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#f3f4f3" : "#121316";
  };
  paint();
  light.addEventListener("change", paint);
  document.addEventListener("DOMContentLoaded", () => {
    const box = document.getElementById("theme");
    box.value = own;
    box.addEventListener("change", () => {
      own = box.value;
      try { localStorage.setItem("theme", own); } catch (e) { /* выбор проживёт до закрытия страницы */ }
      paint();
    });
  });
})();
