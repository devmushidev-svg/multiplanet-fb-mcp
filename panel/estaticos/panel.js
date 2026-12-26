// Mejoras opcionales: sin JavaScript todo funciona igual. La protección real está en el servidor.
document.documentElement.classList.add("js");
const quieto = matchMedia("(prefers-reduced-motion: reduce)").matches;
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

// Al aprobar, un poco de confeti.
const listo = document.querySelector(".nota.bien[role=status]");
if (listo && !quieto && /^(Aprobada|Listo|Guardad)/.test(listo.textContent.trim())) {
  const r = listo.getBoundingClientRect(), k = ["#ffc22e", "#ff8375", "#35b28c", "#4f8df5", "#8b6bf2", "#ff8fb4"];
  for (let i = 0; i < 26; i++) {
    const p = crear("i", "confeti");
    Object.assign(p.style, { position: "fixed", zIndex: 20, left: `${r.left + 28}px`, top: `${r.top + 20}px`, width: "9px", height: i % 3 ? "9px" : "14px", borderRadius: i % 2 ? "50%" : "3px", background: k[i % 6], pointerEvents: "none" });
    document.body.append(p);
    const a = -Math.PI * Math.random(), v = 90 + Math.random() * 190;
    p.animate([{ transform: "none", opacity: 1 }, { transform: `translate(${Math.cos(a) * v + 60}px, ${Math.sin(a) * v}px) rotate(${v}deg)`, opacity: 1, offset: .45, easing: "ease-in" }, { transform: `translate(${Math.cos(a) * v * 1.3 + 70}px, ${Math.sin(a) * v + 380}px) rotate(${v * 4}deg)`, opacity: 0 }], { duration: 1500 + Math.random() * 700, easing: "cubic-bezier(.1,.8,.3,1)" }).onfinish = () => p.remove();
  }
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
