// Documento: la foto a un lado y la hoja ya armada al otro. Se corrige ahí mismo o se le pide el cambio con palabras; lo que se imprime es lo que quedó.
const f = document.getElementById("texto"), $ = (id) => document.getElementById(id), papel = $("papel"), campos = f.elements, { PAPEL, impreso, ocupar, traer } = await import(f.dataset.hoja);
const decir = (t) => { $("problema").textContent = t || ""; }, el = (e, clase = "") => Object.assign(document.createElement(e), { className: clase });
const BASICO = JSON.parse(f.dataset.basico); let como = { ...BASICO };

/** Del texto con marcas (# título, ^ centrado, > derecha, - viñeta, **negrita**, | tabla |, [firma], [dato]…) a la hoja. Nunca pasa por HTML. */
const letras = (x, t) => { t.split(/\*\*(.+?)\*\*/).forEach((p, i) => { if (!p) return; if (i % 2) { const b = el("b"); b.textContent = p; x.append(b); } else x.append(p); }); if (!x.childNodes.length) x.append(el("br")); return x; };
const dibujar = (texto) => {
  const r = [], todos = texto.trim().split("\n"); let tabla = null, lista = null;
  for (const [n, crudo] of todos.entries()) {
    const t = crudo.trim().replace(/^- (?=\d+[.)])/, "");
    if (/^\|.*\|?$/.test(t) && t.length > 1) {
      const celdas = t.replace(/^\||\|$/g, "").split("|").map((c) => c.trim()); if (celdas.every((c) => /^:?-{2,}:?$/.test(c))) continue;
      if (!tabla) { tabla = el("table"); r.push(tabla); } const tr = tabla.insertRow(); for (const c of celdas) letras(tr.insertCell(), c); continue;
    }
    tabla = null; if (/^- /.test(t)) { if (!lista) { lista = el("ul"); r.push(lista); } lista.append(letras(el("li"), t.slice(2))); continue; }
    lista = null; if (!t) continue;
    const m = t.match(/^\[(firma|membrete|portada|dato)\]\s*(.*)$/i);
    if (m) {
      const que = m[1].toLowerCase(), d = el("div", { firma: "firmas" }[que] || que), dice = m[2].replaceAll("**", ""), renglon = (x) => { const p = el("p"); p.textContent = x.trim() || "\u00a0"; return p; };
      if (que === "firma") d.append(...dice.split("|").map((g) => { const x = el("div"); x.append(...g.split(" / ").map(renglon)); return x; }));
      else if (que === "dato") { const k = dice.indexOf(":"); d.append(renglon(k < 0 ? dice : dice.slice(0, k + 1)), renglon(k < 0 ? "" : dice.slice(k + 1))); }
      else d.append(...dice.split("|").filter((x) => x.trim()).map(renglon));
      r.push(d); continue;
    }
    r.push(/^## /.test(t) ? letras(el("h2"), t.slice(3)) : /^# /.test(t) ? letras(el("h1"), t.slice(2)) : /^\^ /.test(t) ? letras(el("p", "centro"), t.slice(2)) : /^> /.test(t) ? letras(el("p", "derecha"), t.slice(2)) : letras(el("p", t.length > 90 ? "largo" : /^[^#^>|[-]/.test((todos[n + 1] || "").trim()) ? "pegado" : ""), t));
  }
  return r;
};
/** De la hoja, como quedó corregida, otra vez al texto con marcas. */
const escribir = () => {
  const dentro = (n) => [...n.childNodes].map((x) => (x.nodeType === 3 ? x.data.replace(/\s+/g, " ") : x.nodeName === "BR" ? "\n" : /^(B|STRONG)$/.test(x.nodeName) || +getComputedStyle(x).fontWeight >= 600 ? (x.textContent.trim() ? `**${x.textContent.trim()}**${/\s$/.test(x.textContent) ? " " : ""}` : "") : dentro(x))).join("");
  const linea = (n, marca = "") => dentro(n).trim().split("\n").map((t) => t.trim()).filter(Boolean).map((t) => marca + (/^#/.test(marca) ? t.replaceAll("**", "") : t)).join("\n");
  return [...papel.childNodes].map((n) => (n.nodeType === 3 ? n.data.trim() : n.nodeName === "TABLE" ? [...n.rows].map((x) => `| ${[...x.cells].map((c) => dentro(c).trim().replaceAll("\n", " ")).join(" | ")} |`).join("\n")
    : n.nodeName === "UL" || n.nodeName === "OL" ? [...n.children].map((x) => linea(x, "- ")).join("\n")
    : n.classList?.contains("dato") ? `[dato] ${n.children[0]?.textContent.replace(/:\s*$/, "").trim() || ""}: ${[...n.children].slice(1).map((x) => x.textContent.trim()).join(" ")}`
    : n.classList?.contains("membrete") || n.classList?.contains("portada") ? `[${n.classList[0]}] ` + [...n.children].map((x) => x.textContent.trim()).filter(Boolean).join(" | ")
    : n.classList?.contains("firmas") ? "[firma] " + [...n.children].map((c) => [...c.children].map((p) => p.textContent.trim()).filter(Boolean).join(" / ")).join(" | ")
    : linea(n, { H1: "# ", H2: "## " }[n.nodeName] || (n.classList?.contains("centro") ? "^ " : n.classList?.contains("derecha") ? "> " : "")) + (n.classList?.contains("pegado") && n.textContent.trim() ? "\u0001" : ""))).filter(Boolean).join("\n\n").replaceAll("\u0001\n\n", "\n").replaceAll("\u0001", "");
};
const lleno = () => !!papel.textContent.trim();

// -- el estilo: se ve igual que como sale impreso --
const medida = () => { const m = PAPEL[como.papel]; return como.acostada ? [m[1], m[0]] : m; };
const vestir = (x) => { const [, h] = medida(); x.classList.toggle("con-bandas", como.bandas); x.classList.toggle("subrayado", como.subrayado); for (const [k, v] of [["alto", `${h - 2 * como.margen - .1}cm`], ["letra", `"${como.letra}", Arial, sans-serif`], ["tam", `${como.tamano}pt`], ["titulo", `${como.titulo}pt`], ["inter", como.interlineado], ["tinta", como.color]]) x.style.setProperty(`--d-${k}`, v); };
const ajustar = () => {
  if (!$("mesa-papel").clientWidth) return; const [w, h] = medida(); vestir(papel); papel.style.zoom = 1; Object.assign(papel.style, { width: `${w}cm`, minHeight: `${h}cm`, padding: `${como.margen}cm` });
  papel.style.zoom = Math.min(1, $("mesa-papel").clientWidth / papel.offsetWidth);
  const u = papel.lastElementChild, r = papel.getBoundingClientRect(), n = u ? Math.max(1, Math.ceil(((u.getBoundingClientRect().bottom - r.top) / r.width * w - como.margen) / (h - 2 * como.margen) - .02)) : 1;
  $("cuantas").textContent = lleno() ? `${n} ${n === 1 ? "hoja" : "hojas"} ${{ a4: "A4" }[como.papel] || como.papel}` : ""; campos.letra.value = como.letra; campos.papel.value = como.papel;
};
new ResizeObserver(ajustar).observe($("mesa-papel"));

// -- lo que se va haciendo queda en esta pestaña, por si se cierra sin querer --
const trae = new URLSearchParams(location.hash.slice(1)); f.classList.toggle("con-chat", trae.has("chat")); // la foto ya se ve en el chat
const dicho = trae.get("dicho") || "", fotos = [], hechos = {}, antes = [];
const clave = trae.getAll("foto").length ? `doc:${trae.getAll("foto").join()}` : ""; let modo = campos.modo.value, turno = 0;
const guardar = () => { hechos[modo] = { ...hechos[modo], texto: escribir(), como }; if (clave) try { sessionStorage.setItem(clave, JSON.stringify({ modo, hechos })); } catch { /* sin espacio */ } };
const poner = (texto, estilo, nuevo = true) => {
  if (nuevo && lleno()) antes.push([escribir(), como]); como = { ...BASICO, ...estilo }; papel.replaceChildren(...dibujar(texto)); ajustar(); $("deshacer").hidden = !antes.length; if (f.dataset.estado !== "trabajando") estado(); guardar();
};
const ojo = () => { const o = hechos[modo]?.ojo || []; const blanco = papel.textContent.includes("____"); $("ojo").hidden = !fotos.length && !blanco; $("ojo").replaceChildren(...(o.length ? [Object.assign(el("b"), { textContent: "Confirmá con el cliente" }), ...o.map((t) => Object.assign(el("p"), { textContent: t }))] : [Object.assign(el("p"), { textContent: fotos.length ? "Comparalo con la foto: nombres, números y fechas." : "Llená lo que quedó en blanco." })])); };

const jpeg = async (archivo) => {
  const i = await createImageBitmap(archivo), e = Math.min(1, (fotos.length > 2 ? 1300 : fotos.length > 1 ? 1700 : 2200) / Math.max(i.width, i.height)), c = Object.assign(el("canvas"), { width: Math.round(i.width * e), height: Math.round(i.height * e) }), x = c.getContext("2d");
  x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.imageSmoothingQuality = "high"; x.drawImage(i, 0, 0, c.width, c.height);
  return new Promise((ok) => c.toBlob(ok, "image/jpeg", .85));
};
const pedir = async (que, mas) => {
  const d = new FormData(); d.set("csrf", campos.csrf.value); d.set("que", que); for (const [k, v] of mas) d.append(k, v);
  const r = await fetch("/panel/ia/hacer", { method: "POST", body: d }), j = await r.json().catch(() => ({ error: "No se pudo. Actualizá la página." })); if (!r.ok) throw new Error(j.error); return j;
};
const estado = (...dice) => { f.dataset.estado = dice.length ? "trabajando" : lleno() ? "listo" : "vacio"; ocupar(...dice); if (dice.length) return; ajustar(); ojo();
  const o = $("orden"); if (o) o.placeholder = lleno() ? "Ponelo en A4 y agregá la firma de Ana Ruiz, secretaria" : "Constancia de trabajo para Ana Ruiz, cajera en la tienda desde 2021"; };
const leer = async () => {
  if (!fotos.length) return; const mio = ++turno, de = modo; decir();
  try {
    let r; if (de === "orden") { estado([0, "Leyendo la foto…", "Tarda unos 25 segundos"], [12, "Armando el documento…", "Ya casi"], [35, "Terminando…", "Está tardando un poco más de lo normal"]); r = await pedir("documento", [["dicho", dicho], ...(await Promise.all(fotos.map(jpeg))).map((b) => ["foto", b])]); }
    else { r = { texto: "" }; for (const [i, a] of fotos.entries()) { estado([0, "Copiando el texto…", fotos.length > 1 ? `Hoja ${i + 1} de ${fotos.length}` : "Tarda unos 10 segundos"]); r.texto += `${(await pedir("transcribir", [["foto", await jpeg(a)]])).texto}\n\n`; if (mio !== turno) return; } }
    if (mio !== turno) return; hechos[de] = { ojo: r.ojo || [] }; if (r.copia) hechos.copia = { texto: r.copia, como: { ...BASICO, papel: como.papel, subrayado: false } }; poner(r.texto, r.estilo ? { ...r.estilo, papel: como.papel } : como); ojo();
  } catch (e) { if (mio === turno) decir(e.message || "Esa foto no se pudo leer."); } finally { if (mio === turno) estado(); }
};
const ver = (archivos) => $("fotos").append(...archivos.map((a) => Object.assign(new Image(), { alt: "La foto que se está copiando", src: URL.createObjectURL(a) })));
const agregar = (archivos) => {
  decir(); if (!f.hasAttribute("data-ia")) return decir("La IA todavía no está conectada. La conecta el dueño en Ajustes.");
  const a = archivos.filter((x) => /^image\//.test(x.type)).slice(0, 6 - fotos.length); if (!a.length) return; fotos.push(...a); ver(a); for (const k in hechos) delete hechos[k]; leer();
};
const cambiar = async () => {
  const orden = $("orden").value.trim(); if (!orden || f.dataset.estado === "trabajando") return; decir(); const mio = ++turno; estado([0, lleno() ? "Haciendo el cambio…" : "Escribiendo el documento…", "Tarda unos 10 segundos"]);
  try { const r = await pedir("cambiar", [["texto", escribir()], ["estilo", JSON.stringify(como)], ["orden", orden]]); if (mio === turno) { poner(r.texto, r.estilo); $("orden").value = ""; } } catch (e) { if (mio === turno) decir(e.message); } finally { if (mio === turno) estado(); }
};

f.addEventListener("change", (e) => {
  const n = e.target.name;
  if (n === "modo") { guardar(); modo = campos.modo.value; antes.length = 0; if (hechos[modo]?.texto) { papel.replaceChildren(); poner(hechos[modo].texto, hechos[modo].como); ojo(); } else if (fotos.length) leer(); }
  if (n === "letra" || n === "papel") { como = { ...como, [n]: campos[n].value }; ajustar(); guardar(); }
});
for (const [id, d] of [["menos", -1], ["mas", 1]]) $(id).addEventListener("click", () => { const n = Math.min(40, Math.max(8, como.tamano + d)); como = { ...como, tamano: n, titulo: como.titulo + n - como.tamano }; ajustar(); guardar(); });
let espera; papel.addEventListener("input", () => { clearTimeout(espera); espera = setTimeout(() => { ajustar(); guardar(); }, 600); });
$("cambiar").addEventListener("click", cambiar); $("orden").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); cambiar(); } });
$("deshacer").addEventListener("click", () => { const a = antes.pop(); if (a) poner(a[0], a[1], false); });
for (const x of f.querySelectorAll(".archivos")) x.addEventListener("change", (e) => { agregar([...e.target.files]); e.target.value = ""; });
document.addEventListener("paste", (e) => { // en la hoja solo entra texto, sin el formato de otra página
  const a = [...(e.clipboardData?.files || [])]; if (a.length) { e.preventDefault(); return agregar(a); }
  if (papel.contains(e.target)) { e.preventDefault(); document.execCommand("insertText", false, e.clipboardData.getData("text/plain")); }
});
addEventListener("dragover", (e) => e.preventDefault()); addEventListener("drop", (e) => { e.preventDefault(); agregar([...(e.dataTransfer?.files || [])]); });
document.execCommand("defaultParagraphSeparator", false, "p");
f.addEventListener("submit", (e) => { const t = escribir(); if (!t) { e.preventDefault(); return decir("Todavía no hay nada escrito."); } campos.texto.value = t; campos.estilo.value = JSON.stringify(como); });
$("imprimir").addEventListener("click", () => {
  if (!lleno()) return decir("Todavía no hay nada escrito.");
  const x = el("div", "para-imprimir texto-impreso"), [w, h] = medida(), regla = new CSSStyleSheet(); regla.replaceSync(`@page { size: ${w}cm ${h}cm; margin: ${como.margen}cm }`); document.adoptedStyleSheets = [regla];
  vestir(x); x.append(...[...papel.childNodes].map((n) => n.cloneNode(true)));
  document.body.append(x); document.documentElement.classList.add("imprimiendo"); print(); impreso(); document.documentElement.classList.remove("imprimiendo"); x.remove(); document.adoptedStyleSheets = [];
});

if (campos.texto.value.trim()) { poner(campos.texto.value, BASICO, false); ojo(); }
const guardado = clave && JSON.parse(sessionStorage.getItem(clave) || "null"), llegan = await traer(trae);
if (guardado?.hechos?.[guardado.modo]?.texto && llegan.length) { fotos.push(...llegan.slice(0, 6)); ver(fotos); Object.assign(hechos, guardado.hechos); modo = guardado.modo; for (const r of campos.modo) r.checked = r.value === modo; poner(hechos[modo].texto, hechos[modo].como, false); ojo(); }
else if (llegan.length) agregar(llegan);
