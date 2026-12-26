// Mejoras opcionales: sin JavaScript todo funciona igual. La protección real está en el servidor.
document.documentElement.classList.add("js");
document.addEventListener("submit", (e) => {
  const f = e.target;
  if (!f.hasAttribute("data-una-vez")) return;
  if (f.dataset.enviado) return e.preventDefault();
  f.dataset.enviado = "1";
  const b = e.submitter || f.querySelector("button:not([type=button])");
  if (b) { b.textContent = "Guardando…"; b.setAttribute("aria-busy", "true"); }
});
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-copiar]");
  if (!b) return;
  const antes = b.textContent;
  try { await navigator.clipboard.writeText(b.dataset.copiar); b.textContent = "Copiado"; }
  catch { b.textContent = "Mantené apretado el texto para copiarlo"; }
  setTimeout(() => { b.textContent = antes; }, 2000);
});
// Al volver con «atrás» el formulario tiene que servir de nuevo.
addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });
