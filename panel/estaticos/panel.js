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
  const b = e.target.closest("[data-copiar]");
  if (!b) return;
  const antes = b.textContent;
  try { await navigator.clipboard.writeText(b.dataset.copiar); b.textContent = "Copiado ✓"; }
  catch { b.textContent = "Mantené apretado el texto para copiarlo"; }
  setTimeout(() => { b.textContent = antes; }, 2000);
});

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
// Respuestas listas: lo que va entre llaves se llena y el mensaje cambia mientras se escribe.
for (const r of document.querySelectorAll(".respuesta")) {
  const globo = r.querySelector("[data-plantilla]"), copiar = r.querySelector("[data-copiar]"), abrir = r.querySelector("a.wa"), huecos = r.querySelectorAll("[data-hueco]");
  for (const x of huecos) x.addEventListener("input", () => {
    let t = globo.dataset.plantilla;
    for (const y of huecos) if (y.value.trim()) t = t.replaceAll(`{${y.dataset.hueco}}`, y.value.trim());
    globo.textContent = copiar.dataset.copiar = t; abrir.href = `https://wa.me/?text=${encodeURIComponent(t)}`;
  });
}
// Un aviso chico abajo, que se va solo. `accion`: { texto, hacer } para arrepentirse.
let aviso, seVa;
globalThis.brindis = (texto, accion) => {
  if (!aviso) { aviso = crear("div", "brindis"); aviso.setAttribute("role", "status"); document.body.append(aviso); }
  aviso.replaceChildren(crear("span", "", texto)); if (accion) { const b = crear("button", "", accion.texto); b.type = "button"; b.onclick = () => { aviso.classList.remove("sale"); accion.hacer(); }; aviso.append(b); }
  requestAnimationFrame(() => aviso.classList.add("sale")); clearTimeout(seVa); seVa = setTimeout(() => aviso.classList.remove("sale"), accion ? 6000 : 2600);
};
// La línea del día empieza a la vista en la hora de ahora
for (const d of document.querySelectorAll(".dia-linea")) d.scrollLeft = d.querySelector(".ahora").offsetLeft - 90;
// Más y menos
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-suma]"); if (!b) return; const n = b.parentElement.querySelector("input"), v = Math.min(+n.max, Math.max(+n.min, (parseInt(n.value, 10) || 1) + +b.dataset.suma));
  if (v !== +n.value) { n.value = v; n.dispatchEvent(new Event("input", { bubbles: true })); }
});
// Lo que se abre encima se cierra al tocar afuera
document.addEventListener("pointerdown", (e) => { for (const d of document.querySelectorAll(".mas-cosas[open]")) if (!d.contains(e.target)) d.open = false; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") for (const d of document.querySelectorAll(".mas-cosas[open]")) d.open = false; });

// El tablero: al tocar el siguiente paso la tarjeta se pasa sola de columna, sin recargar. También se pone al día solo, si nadie lo está usando.
const calmado = matchMedia("(prefers-reduced-motion: reduce)"), tablero = () => document.querySelector(".tablero");
const cambiarTablero = (texto) => {
  const d = new DOMParser().parseFromString(texto, "text/html"), nuevo = d.querySelector(".tablero"), viejo = tablero(); if (!nuevo || !viejo) return location.reload();
  const antes = new Map([...viejo.querySelectorAll("[data-id]")].map((x) => [x.dataset.id, x.getBoundingClientRect()])), altos = [...viejo.children].map((x) => x.scrollTop); viejo.replaceWith(nuevo); [...nuevo.children].forEach((x, i) => { x.scrollTop = altos[i] || 0; });
  const t = d.querySelector(".titulo > p"); if (t) document.querySelector(".titulo > p")?.replaceWith(t); if (calmado.matches) return;
  for (const x of nuevo.querySelectorAll("[data-id]")) {
    const a = antes.get(x.dataset.id), b = x.getBoundingClientRect(); if (!a || (Math.abs(a.left - b.left) < 1 && Math.abs(a.top - b.top) < 1) || b.top > innerHeight) continue;
    const paso = Math.abs(a.left - b.left) > 1; x.style.zIndex = paso ? 5 : ""; x.animate([{ transform: `translate(${a.left - b.left}px, ${a.top - b.top}px)` }, { transform: "none" }], { duration: paso ? 340 : 240, easing: "cubic-bezier(.77, 0, .175, 1)" }).finished.then(() => { x.style.zIndex = ""; }, () => {});
  }
};
document.addEventListener("submit", async (e) => {
  const f = e.target; if (!f.closest(".tablero") || e.defaultPrevented) return; e.preventDefault(); const boton = f.querySelector("button");
  try {
    const r = await fetch(f.action, { method: "POST", body: new URLSearchParams(new FormData(f)) }), texto = await r.text();
    if (r.ok) return cambiarTablero(texto);
    brindis(new DOMParser().parseFromString(texto, "text/html").querySelector(".nota, h1 + p")?.textContent || "No se pudo."); cambiarTablero(await (await fetch(location.href)).text());
  } catch { delete f.dataset.enviado; boton.textContent = "Probá otra vez"; boton.removeAttribute("aria-busy"); brindis("Se cortó el internet. Probá otra vez."); }
});
const cada = +document.querySelector("main[data-refrescar]")?.dataset.refrescar;
if (cada) setInterval(async () => { if (document.hidden || document.activeElement?.matches("input, textarea, select") || document.querySelector("[data-enviado]")) return; if (!tablero()) return location.reload(); try { const r = await fetch(location.href); if (r.ok && !r.redirected) cambiarTablero(await r.text()); } catch { /* en la próxima */ } }, cada * 1000);
