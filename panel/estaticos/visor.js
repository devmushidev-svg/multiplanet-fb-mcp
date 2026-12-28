// Ver e imprimir documentos PDF: todas las páginas a la vista; se quitan las que no van y se escoge el papel y cuántas por hoja.
const f = document.getElementById("visor"), $ = (id) => document.getElementById(id), { PAPEL, imprimir, ocupar, traer } = await import(f.dataset.hoja);
const lib = await import(f.dataset.pdfjs); lib.GlobalWorkerOptions.workerSrc = f.dataset.obrero;
const crear = (e, mas = {}) => Object.assign(document.createElement(e), mas), decir = (t) => { $("problema").textContent = [$("problema").textContent, t].filter(Boolean).join(" "); }, paginas = []; // { pdf, n, w, h (cm), casilla }

/** El papel de esa página; si no calza con ninguno, carta. */
const papelDe = (w, h) => { const [a, b] = [w, h].sort((x, y) => x - y); return ["carta", "a4", "oficio", "legal", "tabloide"].find((p) => Math.abs(PAPEL[p][0] - a) < .6 && Math.abs(PAPEL[p][1] - b) < .6) || "carta"; };
const van = () => paginas.filter((p) => p.casilla.checked), por = () => +f.elements.por.value;
/** Qué páginas lleva cada hoja. Cada documento empieza en hoja nueva. */
const repartir = () => { const r = []; for (const p of van()) { const u = r.at(-1); if (u && u[0].pdf === p.pdf && u.length < por()) u.push(p); else r.push([p]); } return r; };
const contar = () => { const n = repartir().length, t = paginas.length; $("resumen").textContent = t ? `${van().length === t ? t : `${van().length} de ${t}`} ${t === 1 ? "página" : "páginas"} en ${n} ${n === 1 ? "hoja" : "hojas"}` : ""; $("imprimir").disabled = !n; };

/** Dibuja la página lo más grande que quepa en ese espacio, sin deformarla. */
const dibujar = async (p, lienzo, x, y, w, h) => {
  const hoja = await p.pdf.getPage(p.n), v0 = hoja.getViewport({ scale: 1 }), e = Math.min(w / v0.width, h / v0.height), l = crear("canvas", { width: Math.round(v0.width * e), height: Math.round(v0.height * e) });
  await hoja.render({ canvasContext: l.getContext("2d"), viewport: hoja.getViewport({ scale: e }), intent: "print" }).promise; hoja.cleanup();
  lienzo.getContext("2d").drawImage(l, x + (w - l.width) / 2, y + (h - l.height) / 2); l.width = 0;
};
$("imprimir").addEventListener("click", async () => {
  const hojas = repartir(), n = por(), gris = f.elements.gris.checked, k = 220 / 2.54, r = [], b = $("imprimir"), dice = b.querySelector("span"); if (!hojas.length) return; b.disabled = true; $("problema").textContent = "";
  try {
    const [a, z] = PAPEL[f.elements.papel.value], parada = hojas[0][0].h >= hojas[0][0].w, [w, h] = (n === 2 ? parada : !parada) ? [z, a] : [a, z], c = n === 4 || (n === 2 && parada) ? 2 : 1, filas = Math.ceil(n / c);
    for (const [i, grupo] of hojas.entries()) {
      dice.textContent = `Preparando ${i + 1} de ${hojas.length}…`; const l = crear("canvas", { width: Math.round(w * k), height: Math.round(h * k) }), x = l.getContext("2d"); x.fillStyle = "#fff"; x.fillRect(0, 0, l.width, l.height);
      const m = n === 1 ? 0 : .5 * k, cw = (l.width - m * (c + 1)) / c, ch = (l.height - m * (filas + 1)) / filas;
      for (const [j, p] of grupo.entries()) await dibujar(p, l, m + (j % c) * (cw + m), m + Math.floor(j / c) * (ch + m), cw, ch);
      if (gris) { const d = crear("canvas", { width: l.width, height: l.height }), y = d.getContext("2d"); y.filter = "grayscale(1)"; y.drawImage(l, 0, 0); x.drawImage(d, 0, 0); d.width = 0; }
      r.push({ cm: [w, h], blob: await new Promise((ok) => l.toBlob(ok, "image/jpeg", .9)) }); l.width = 0; // para que no se llene la memoria
    }
    await imprimir(r);
  } catch { decir("No se pudo preparar. Probá con menos páginas."); }
  dice.textContent = "Imprimir"; contar();
});

// cada página se dibuja hasta que se llega a ella
const ojo = new IntersectionObserver((es) => { for (const e of es) if (e.isIntersecting) { ojo.unobserve(e.target); const { p, l } = e.target; dibujar(p, l, 0, 0, l.width, l.height).catch(() => {}); } }, { rootMargin: "500px" });
const abrir = async (datos, nombre, id) => {
  let pdf; try { pdf = await lib.getDocument({ data: datos, isEvalSupported: false }).promise; } catch (e) { return decir(e?.name === "PasswordException" ? `«${nombre}» tiene contraseña: pedísela al cliente.` : `«${nombre}» no se pudo abrir.`); }
  const caja = crear("section"), lista = crear("div", { className: "paginas" }), t = crear("header"); t.append(crear("h2", { textContent: nombre }));
  if (id) { const e = crear("span", { className: "enlaces" }); e.append(crear("a", { href: `/panel/texto?mensaje=${id}&al-lado=1`, textContent: "Editar el texto" }), crear("a", { href: `/panel/chats/documento/${id}`, download: nombre, textContent: "Bajar" })); t.append(e); }
  caja.append(t, lista); $("documentos").append(caja);
  for (let n = 1; n <= pdf.numPages; n++) {
    const v = (await pdf.getPage(n)).getViewport({ scale: 1 }), casilla = crear("input", { type: "checkbox", checked: true }), l = crear("canvas", { width: 1000, height: Math.round(1000 * v.height / v.width) }), e = crear("label", { className: "pagina" });
    const p = { pdf, n, w: v.width / 72 * 2.54, h: v.height / 72 * 2.54, casilla }; casilla.setAttribute("aria-label", `Imprimir la página ${n}`); e.append(l, casilla, crear("small", { textContent: `Página ${n}` })); Object.assign(e, { p, l }); paginas.push(p); lista.append(e); ojo.observe(e);
  }
};
f.addEventListener("change", contar); f.addEventListener("submit", (e) => e.preventDefault());

ocupar([0, "Abriendo…"]);
for (const x of f.querySelectorAll("[data-doc]")) {
  const r = await fetch(`/panel/chats/documento/${x.dataset.doc}`).catch(() => null);
  if (r?.ok && /pdf/.test(r.headers.get("content-type"))) await abrir(await r.arrayBuffer(), x.dataset.nombre, x.dataset.doc); else decir(`«${x.dataset.nombre}» ya no está. Pedile al cliente que lo mande otra vez.`);
}
const locales = await traer(new URLSearchParams(location.hash.slice(1)));
for (const [i, b] of locales.entries()) await abrir(await b.arrayBuffer(), locales.length > 1 ? `Documento ${i + 1}` : "Documento");
ocupar(); if (paginas.length) { const p = papelDe(paginas[0].w, paginas[0].h); for (const x of f.elements.papel) x.checked = x.value === p; } contar();
