// Ver e imprimir documentos PDF: todas las páginas a la vista; se quitan las que no van y se escoge el papel y cuántas por hoja.
const f = document.getElementById("visor"), $ = (id) => document.getElementById(id), { PAPEL, boton, cobrar, dinero, entender, imprimir, ocupar, traer, veces } = await import(f.dataset.hoja), tarifas = JSON.parse(f.dataset.tarifas || "[]"); let precio = "";
const lib = await import(f.dataset.pdfjs); lib.GlobalWorkerOptions.workerSrc = f.dataset.obrero;
const crear = (e, mas = {}) => Object.assign(document.createElement(e), mas), decir = (t) => { $("problema").textContent = [$("problema").textContent, t].filter(Boolean).join(" "); }, paginas = []; // { pdf, n, w, h (cm), casilla }

/** El papel de esa página; si no calza con ninguno, carta. */
const papelDe = (w, h) => { const [a, b] = [w, h].sort((x, y) => x - y); return ["carta", "a4", "oficio", "legal", "tabloide"].find((p) => Math.abs(PAPEL[p][0] - a) < .6 && Math.abs(PAPEL[p][1] - b) < .6) || "carta"; };
const van = () => paginas.filter((p) => p.casilla.checked), por = () => +f.elements.por.value;
/** Qué páginas lleva cada hoja. Cada documento empieza en hoja nueva. */
const repartir = () => { const r = []; for (const p of van()) { const u = r.at(-1); if (u && u[0].pdf === p.pdf && u.length < por()) u.push(p); else r.push([p]); } return r; };
const gris = () => f.elements.tinta.value === "negro";
const contar = () => {
  const n = repartir().length * veces(f), t = paginas.length; precio = dinero(cobrar(tarifas, f.elements.papel.value, gris(), n)); boton($("imprimir"), n, precio); $("documentos").classList.toggle("gris", gris());
  $("resumen").textContent = t ? `${van().length === t ? t : `${van().length} de ${t}`} ${t === 1 ? "página" : "páginas"} en ${n} ${n === 1 ? "hoja" : "hojas"}` : "";
  for (const p of paginas) for (const x of [p.grande, p.chica]) x.classList.toggle("no", !p.casilla.checked);
};

/** Dibuja la página lo más grande que quepa en ese espacio, sin deformarla. */
const dibujar = async (p, lienzo, x, y, w, h) => {
  const hoja = await p.pdf.getPage(p.n), v0 = hoja.getViewport({ scale: 1 }), e = Math.min(w / v0.width, h / v0.height), l = crear("canvas", { width: Math.round(v0.width * e), height: Math.round(v0.height * e) });
  await hoja.render({ canvasContext: l.getContext("2d"), viewport: hoja.getViewport({ scale: e }), intent: "print" }).promise; hoja.cleanup();
  lienzo.getContext("2d").drawImage(l, x + (w - l.width) / 2, y + (h - l.height) / 2); l.width = 0;
};
$("imprimir").addEventListener("click", async () => {
  const hojas = repartir(), n = por(), enGris = gris(), k = 220 / 2.54, r = [], b = $("imprimir"), dice = b.querySelector("span"); if (!hojas.length) return; b.disabled = true; $("problema").textContent = "";
  try {
    const [a, z] = PAPEL[f.elements.papel.value], parada = hojas[0][0].h >= hojas[0][0].w, [w, h] = (n === 2 ? parada : !parada) ? [z, a] : [a, z], c = n === 4 || (n === 2 && parada) ? 2 : 1, filas = Math.ceil(n / c);
    for (const [i, grupo] of hojas.entries()) {
      dice.textContent = `Preparando ${i + 1} de ${hojas.length}…`; const l = crear("canvas", { width: Math.round(w * k), height: Math.round(h * k) }), x = l.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, l.width, l.height);
      const m = n === 1 ? 0 : .5 * k, cw = (l.width - m * (c + 1)) / c, ch = (l.height - m * (filas + 1)) / filas;
      for (const [j, p] of grupo.entries()) await dibujar(p, l, m + (j % c) * (cw + m), m + Math.floor(j / c) * (ch + m), cw, ch);
      if (enGris) { const d = crear("canvas", { width: l.width, height: l.height }), y = d.getContext("2d"); y.filter = "grayscale(1)"; y.drawImage(l, 0, 0); x.drawImage(d, 0, 0); d.width = 0; }
      r.push({ cm: [w, h], blob: await new Promise((ok) => l.toBlob(ok, "image/jpeg", .9)) }); l.width = 0; // para que no se llene la memoria
    }
    await imprimir(r, veces(f), precio);
  } catch { decir("No se pudo preparar. Probá con menos páginas."); }
  contar();
});

// cada página se dibuja hasta que se llega a ella, y la que queda lejos se suelta para no llenar la memoria
const escena = f.querySelector(".esc"), limpiar = (l) => { l.width = l.height = 0; }, pinta = (p, l, ancho) => { l.width = ancho; l.height = Math.round(ancho * p.h / p.w); dibujar(p, l, 0, 0, l.width, l.height).catch(() => {}); };
const mirar = (root) => new IntersectionObserver((es) => { for (const { target: x, isIntersecting: si } of es) { if (si && !x.hecha) { x.hecha = true; pinta(x.p, x.l, x.ancho); } else if (!si && x.hecha) { x.hecha = false; limpiar(x.l); } } }, { root, rootMargin: "900px" }), ojos = [mirar(escena), mirar(f.querySelector(".tira"))];
const cerca = new IntersectionObserver(() => { // cuál se está viendo
  const m = escena.getBoundingClientRect(), y = m.top + m.height / 2, a = paginas.reduce((q, p) => { const r = p.grande.getBoundingClientRect(), d = Math.abs((r.top + r.bottom) / 2 - y); return !q || d < q.d ? { p, d } : q; }, null)?.p; if (!a) return;
  for (const p of paginas) for (const x of [p.grande, p.chica]) x.classList.toggle("va", p === a); a.chica.scrollIntoView({ block: "nearest" });
}, { root: escena, threshold: [.2, .5, .8] });
const abrir = async (datos, nombre, id, varios) => {
  let pdf; try { pdf = await lib.getDocument({ data: datos, isEvalSupported: false }).promise; } catch (e) { return decir(e?.name === "PasswordException" ? `«${nombre}» tiene contraseña: pedísela al cliente.` : `«${nombre}» no se pudo abrir.`); }
  if (varios) { $("documentos").append(crear("h2", { textContent: nombre })); $("chicas").append(crear("p", { textContent: nombre, title: nombre })); }
  if (id) { const e = crear("p"); if (varios) e.append(crear("b", { textContent: `${nombre}: ` })); e.append(crear("a", { href: `/panel/texto?mensaje=${id}&al-lado=1`, textContent: "Editar el texto" }), " · ", crear("a", { href: `/panel/chats/documento/${id}`, download: nombre, textContent: "Bajar" })); $("enlaces").append(e); }
  for (let n = 1; n <= pdf.numPages; n++) {
    const v = (await pdf.getPage(n)).getViewport({ scale: 1 }), casilla = crear("input", { type: "checkbox", checked: true, title: "Imprimir esta página" }), lg = crear("canvas"), lc = crear("canvas"), grande = crear("div", { className: "pagina" }), chica = crear("div", { className: "pg" }), ver = crear("button", { type: "button" }), mi = crear("span", { className: "mi" });
    const p = { pdf, n, w: v.width / 72 * 2.54, h: v.height / 72 * 2.54, casilla, grande, chica }; casilla.setAttribute("aria-label", `Imprimir la página ${n}`); for (const l of [lg, lc]) l.style.aspectRatio = `${v.width} / ${v.height}`;
    mi.append(lc); ver.append(mi, String(n)); ver.setAttribute("aria-label", `Ver la página ${n}`); chica.append(ver, casilla); grande.append(lg); Object.assign(grande, { p, l: lg, ancho: 1100 }); Object.assign(chica, { p, l: lc, ancho: 110 });
    ver.addEventListener("click", () => grande.scrollIntoView({ block: "center", behavior: "smooth" })); paginas.push(p); $("documentos").append(grande); $("chicas").append(chica); [grande, chica].forEach((x, i) => ojos[i].observe(x)); cerca.observe(grande);
  }
};
const trae = new URLSearchParams(location.hash.slice(1)), pide = entender(trae.get("dicho") || ""); if (+trae.get("cada") > 0) f.elements.juegos.value = Math.min(99, +trae.get("cada")); if (pide.color === "Blanco y negro") for (const x of f.elements.tinta) x.checked = x.value === "negro";
for (const e of ["change", "input"]) f.addEventListener(e, contar); f.addEventListener("submit", (e) => e.preventDefault());

ocupar([0, "Abriendo…"]);
const suyos = [...f.querySelectorAll("[data-doc]")];
for (const x of suyos) {
  const r = await fetch(`/panel/chats/documento/${x.dataset.doc}`).catch(() => null);
  if (r?.ok && /pdf/.test(r.headers.get("content-type"))) await abrir(await r.arrayBuffer(), x.dataset.nombre, x.dataset.doc, suyos.length > 1); else decir(`«${x.dataset.nombre}» ya no está. Pedile al cliente que lo mande otra vez.`);
}
const locales = await traer(trae);
for (const [i, b] of locales.entries()) await abrir(await b.arrayBuffer(), locales.length > 1 ? `Documento ${i + 1}` : "Documento", "", locales.length > 1);
ocupar(); if (paginas.length) { const p = pide.papel || papelDe(paginas[0].w, paginas[0].h); for (const x of f.elements.papel) x.checked = x.value === p; } contar();
