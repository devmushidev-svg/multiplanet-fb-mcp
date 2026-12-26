// Mejora opcional: evita el doble toque. La protección real está en el servidor.
document.addEventListener("submit", (e) => {
  const f = e.target;
  if (!f.hasAttribute("data-una-vez")) return;
  if (f.dataset.enviado) return e.preventDefault();
  f.dataset.enviado = "1";
  const b = f.querySelector("button:not([type=button])");
  if (b) { b.textContent = "Un momento…"; b.classList.add("espera"); }
});
// Al volver con «atrás» el formulario tiene que servir de nuevo.
addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });
