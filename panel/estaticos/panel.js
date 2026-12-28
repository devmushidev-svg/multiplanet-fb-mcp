// Mejoras opcionales: sin JavaScript todo funciona igual. La protección real está en el servidor.
document.documentElement.classList.add("js");
const crear = (etiqueta, clase, texto) => Object.assign(document.createElement(etiqueta), { className: clase, textContent: texto || "" });
const temblar = (e) => { e.classList.remove("tiembla"); void e.offsetWidth; e.classList.add("tiembla"); navigator.vibrate?.(30); };

document.addEventListener("submit", (e) => {
  const f = e.target;
  if (!f.hasAttribute("data-una-vez")) return;
  if (f.dataset.enviado) return e.preventDefault();
  f.dataset.enviado = "1";
  const b = e.submitter || f.querySelector("button:not([type=button])");
  if (b) { b.textContent = "Un momento…"; b.setAttribute("aria-busy", "true"); }
});
document.addEventListener("invalid", (e) => temblar(e.target.closest("label, fieldset") || e.target), true);

document.addEventListener("click", async (e) => {
  for (const d of document.querySelectorAll(".crear[open]")) if (!d.contains(e.target) || e.target.closest("a")) d.open = false;
  const b = e.target.closest("[data-copiar]");
  if (!b) return;
  const antes = b.textContent;
  try { await navigator.clipboard.writeText(b.dataset.copiar); b.textContent = "Copiado ✓"; }
  catch { b.textContent = "Mantené apretado el texto para copiarlo"; }
  setTimeout(() => { b.textContent = antes; }, 2000);
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") for (const d of document.querySelectorAll(".crear[open]")) d.open = false; });

// Aprobar deslizando: así nadie publica por un toque sin querer. El botón de siempre sigue ahí para el teclado.
for (const f of document.querySelectorAll("form.deslizar")) {
  const boton = f.querySelector("button"), riel = crear("div", "riel"), lleno = crear("div", "lleno"), dice = crear("p", ""), perilla = crear("div", "perilla");
  dice.append("Deslizá para aprobar", crear("small", "", boton.textContent.replace(/^Aprobar /, "")));
  perilla.innerHTML = '<svg class="i" viewBox="0 0 24 24"><path d="m6 6 6 6-6 6M13 6l6 6-6 6"/></svg>';
  riel.append(lleno, dice, perilla);
  riel.setAttribute("aria-hidden", "true");
  f.append(riel);
  f.classList.add("con-riel");
  let x0 = null, x = 0;
  const poner = (v) => { x = v; const t = riel.clientWidth - 68; perilla.style.transform = `translateX(${v}px)`; lleno.style.transform = `scaleX(${v ? (v + 62) / riel.clientWidth : 0})`; dice.style.opacity = 1 - v / t; };
  riel.addEventListener("pointerdown", (e) => { if (f.dataset.enviado) return; x0 = e.clientX; riel.classList.add("jala"); riel.setPointerCapture(e.pointerId); });
  riel.addEventListener("pointermove", (e) => { if (x0 !== null) poner(Math.max(0, Math.min(riel.clientWidth - 68, e.clientX - x0))); });
  const soltar = () => {
    if (x0 === null) return;
    x0 = null; riel.classList.remove("jala");
    const llego = x > (riel.clientWidth - 68) * .85;
    if (llego && f.checkValidity()) { poner(riel.clientWidth - 68); riel.classList.add("listo"); perilla.innerHTML = '<svg class="i" viewBox="0 0 24 24"><path d="m5 13 4.5 4.5L19 7"/></svg>'; navigator.vibrate?.(20); f.requestSubmit(boton); return; }
    poner(0);
    if (llego) f.reportValidity();
  };
  riel.addEventListener("pointerup", soltar);
  riel.addEventListener("pointercancel", soltar);
}

// La oficina avisa a quién tocaron; aquí se abre su hoja.
document.addEventListener("oficina:agente", (e) => {
  for (const h of document.querySelectorAll(".hoja-agente:popover-open")) h.hidePopover();
  if (e.detail) document.getElementById(`hoja-${e.detail}`)?.showPopover?.();
});
for (const h of document.querySelectorAll(".hoja-agente")) h.addEventListener("toggle", (e) => {
  if (e.newState === "closed" && !document.querySelector(".hoja-agente:popover-open")) document.dispatchEvent(new Event("oficina:cerrar"));
});
// Al volver con «atrás» el formulario tiene que servir de nuevo.
addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });
// Escoger fotos de un chat: la misma foto sale en la conversación y al lado, así que se marcan juntas. Al haber una, aparecen las opciones.
const caja = document.querySelector(".escogidas");
if (caja) {
  const casillas = [...document.querySelectorAll(".escoge")], puestas = () => [...new Set(casillas.filter((x) => x.checked).map((x) => x.value))];
  const poner = () => {
    const f = puestas(), n = f.length; caja.hidden = !n; caja.querySelector("b").textContent = n === 1 ? "1 foto escogida" : `${n} fotos escogidas`;
    for (const a of caja.querySelectorAll("[data-a]")) {
      const pedido = a.dataset.a.includes("?"), q = new URLSearchParams(f.map((x) => ["foto", pedido ? x.split("/").pop() : x])); a.href = a.dataset.a + (pedido ? "&" : "#") + q + (pedido ? "#llenar" : ""); a.hidden = a.dataset.a.endsWith("topper") && n > 1;
    }
    for (const t of document.querySelectorAll(".todas")) t.textContent = [...t.closest("li").querySelectorAll(".escoge")].every((x) => x.checked) ? "Quitar todas" : `Escoger las ${t.closest("li").querySelectorAll(".escoge").length}`;
  };
  document.addEventListener("change", (e) => { if (!e.target.matches(".escoge")) return; for (const x of casillas) if (x.value === e.target.value) x.checked = e.target.checked; poner(); });
  document.addEventListener("click", (e) => {
    const t = e.target.closest(".todas"), mias = t && [...t.closest("li").querySelectorAll(".escoge")].map((x) => x.value), si = t && !mias.every((v) => puestas().includes(v));
    if (t) for (const x of casillas) if (mias.includes(x.value)) x.checked = si;
    if (e.target.closest(".ninguna")) for (const x of casillas) x.checked = false;
    if (e.target.closest(".bajar")) puestas().forEach((u, i) => setTimeout(() => Object.assign(document.createElement("a"), { href: u, download: `foto-${i + 1}.jpg` }).click(), i * 250));
    if (t || e.target.closest(".ninguna")) poner();
  });
  poner();
}
// Respuestas listas: lo que va entre llaves se llena y el mensaje cambia mientras se escribe.
for (const r of document.querySelectorAll(".respuesta")) {
  const globo = r.querySelector("[data-plantilla]"), copiar = r.querySelector("[data-copiar]"), abrir = r.querySelector("a.wa"), huecos = r.querySelectorAll("[data-hueco]");
  for (const x of huecos) x.addEventListener("input", () => {
    let t = globo.dataset.plantilla;
    for (const y of huecos) if (y.value.trim()) t = t.replaceAll(`{${y.dataset.hueco}}`, y.value.trim());
    globo.textContent = copiar.dataset.copiar = t; abrir.href = `https://wa.me/?text=${encodeURIComponent(t)}`;
  });
}
// El tablero se pone al día solo, si nadie lo está usando en ese momento.
const cada = +document.querySelector("main[data-refrescar]")?.dataset.refrescar;
if (cada) setInterval(() => { if (!document.hidden && !document.activeElement?.matches("input, textarea, select") && !document.querySelector("[data-enviado]")) location.reload(); }, cada * 1000);
