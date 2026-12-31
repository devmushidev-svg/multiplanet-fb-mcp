// Documento: se va armando con lo que haya. La foto a un lado y la hoja ya armada al otro. Se corrige ahí mismo o se le pide el cambio con palabras; lo que se imprime es lo que quedó.
const f = document.getElementById("texto"), $ = (id) => document.getElementById(id), papel = $("papel"), campos = f.elements, { PAPEL, boton: dice, impreso, ocupar, salen, traer } = await import(f.dataset.hoja), { VA, CEDULA, comoVa, hojasDe, jpeg } = await import(f.dataset.armado);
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
    const m = t.match(/^\[(firma|membrete|portada|dato|hoja)\]\s*(.*)$/i);
    if (m) {
      const que = m[1].toLowerCase(), d = el("div", { firma: "firmas" }[que] || que), dice = m[2].replaceAll("**", ""), renglon = (x) => { const p = el("p"); p.textContent = x.trim() || "\u00a0"; return p; };
      if (que === "firma") d.append(...dice.split("|").map((g) => { const x = el("div"); x.append(...g.split(" / ").map(renglon)); return x; }));
      else if (que === "dato") { const k = dice.indexOf(":"); d.append(renglon(k < 0 ? dice : dice.slice(0, k + 1)), renglon(k < 0 ? "" : dice.slice(k + 1))); }
      else d.append(...dice.split("|").filter((x) => x.trim()).map(renglon));
      if (que === "hoja") { d.className = "otra-hoja"; d.contentEditable = "false"; } r.push(d); continue;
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
    : n.classList?.contains("otra-hoja") ? "[hoja]"
    : n.classList?.contains("dato") ? `[dato] ${n.children[0]?.textContent.replace(/:\s*$/, "").trim() || ""}: ${[...n.children].slice(1).map((x) => x.textContent.trim()).join(" ")}`
    : n.classList?.contains("membrete") || n.classList?.contains("portada") ? `[${n.classList[0]}] ` + [...n.children].map((x) => x.textContent.trim()).filter(Boolean).join(" | ")
    : n.classList?.contains("firmas") ? "[firma] " + [...n.children].map((c) => [...c.children].map((p) => p.textContent.trim()).filter(Boolean).join(" / ")).join(" | ")
    : linea(n, { H1: "# ", H2: "## " }[n.nodeName] || (n.classList?.contains("centro") ? "^ " : n.classList?.contains("derecha") ? "> " : "")) + (n.classList?.contains("pegado") && n.textContent.trim() ? "\u0001" : ""))).filter(Boolean).join("\n\n").replaceAll("\u0001\n\n", "\n").replaceAll("\u0001", "");
};
const lleno = () => !!papel.textContent.trim(), piezas = [], hojas = () => hojasDe(piezas).filter((h) => h.piezas.some((x) => x.lista)), hay = () => lleno() || hojas().length > 0;

// -- el estilo: se ve igual que como sale impreso --
const medida = () => { const m = PAPEL[como.papel]; return como.acostada ? [m[1], m[0]] : m; };
const vestir = (x) => { const [, h] = medida(); x.classList.toggle("con-bandas", como.bandas); x.classList.toggle("subrayado", como.subrayado); for (const [k, v] of [["alto", `${h - 2 * como.margen - .1}cm`], ["letra", `"${como.letra}", Arial, sans-serif`], ["tam", `${como.tamano}pt`], ["titulo", `${como.titulo}pt`], ["inter", como.interlineado], ["tinta", como.color]]) x.style.setProperty(`--d-${k}`, v); };
let son = 0; // cuántas hojas van
const ajustar = () => {
  const mesa = $("mesa-papel"), hueco = mesa.clientWidth - parseFloat(getComputedStyle(mesa).paddingLeft) - parseFloat(getComputedStyle(mesa).paddingRight); if (!mesa.clientWidth) return; const [w, h] = medida(); vestir(papel); papel.style.zoom = 1; Object.assign(papel.style, { width: `${w}cm`, minHeight: `${h}cm`, padding: `${como.margen}cm` });
  papel.style.zoom = Math.min(1, hueco / papel.offsetWidth);
  // cuántas hojas salen: un renglón que no cabe pasa entero a la siguiente, como al imprimir
  const r = papel.getBoundingClientRect(), y = (x, lado) => (x.getBoundingClientRect()[lado] - r.top) / r.width * w, util = h - 2 * como.margen, renglon = como.tamano * como.interlineado / 72 * 2.54; let n = 1, desde = como.margen, nueva = false;
  for (const x of papel.children) {
    const arriba = y(x, "top"), abajo = y(x, "bottom"); if (x.classList.contains("otra-hoja")) { nueva = true; continue; } if (nueva) { n++; desde = arriba; nueva = false; }
    while (abajo - desde > util + .03) { const caben = Math.floor((desde + util - arriba) / renglon); desde = abajo - arriba > renglon * 1.9 && caben > 1 ? arriba + caben * renglon : arriba > desde + .01 ? arriba : desde + util; n++; }
    if (x.classList.contains("portada")) nueva = true;
  }
  son = (lleno() ? n : 0) + hojas().length; dice($("imprimir"), son);
  for (const x of $("sumadas").children) { vestir(x); x.style.zoom = papel.style.zoom === "1" || papel.hidden ? Math.min(1, hueco / (w * 37.8)) : papel.style.zoom; Object.assign(x.style, { width: `${w}cm`, height: `${h}cm`, padding: `${como.margen}cm` }); } campos.letra.value = como.letra; campos.papel.value = como.papel;
};
new ResizeObserver(ajustar).observe($("mesa-papel"));

// -- lo que se va haciendo queda en esta pestaña, por si se cierra sin querer --
const trae = new URLSearchParams(location.hash.slice(1)); f.classList.toggle("con-chat", trae.has("chat")); // la foto ya se ve en el chat
const dicho = trae.get("dicho") || "", hechos = {}, antes = [], fuera = new Set(), fotos = () => piezas.filter((x) => x.va === "leer"); let sabe = {}; try { sabe = JSON.parse(trae.get("que") || "{}"); } catch { /* se mira otra vez */ }
const clave = trae.has("chat") ? `doc:chat:${trae.get("chat")}` : trae.getAll("foto").length ? `doc:${trae.getAll("foto").join()}` : ""; let modo = campos.modo.value, turno = 0, ancho = "real";
const guardar = () => {
  hechos[modo] = { ...hechos[modo], texto: escribir(), como }; if (!clave || !hay()) return;
  try { sessionStorage.setItem(clave, JSON.stringify({ modo, hechos, ancho, fuera: [...fuera], piezas: piezas.filter((x) => x.url).map(({ url, que, va, vueltas }) => ({ url, que, va, vueltas })) })); } catch { /* sin espacio */ }
};
const poner = (texto, estilo, nuevo = true) => {
  if (nuevo && lleno()) antes.push([escribir(), como]); como = { ...BASICO, ...estilo }; papel.replaceChildren(...dibujar(texto)); mostrar(); $("deshacer").hidden = !antes.length; if (f.dataset.estado !== "trabajando") estado(); guardar();
};
const ojo = () => { const o = hechos[modo]?.ojo || []; const blanco = papel.textContent.includes("____"); $("ojo").hidden = !lleno() || (!fotos().length && !blanco); $("ojo").replaceChildren(...(o.length ? [Object.assign(el("b"), { textContent: "Confirmá con el cliente" }), ...o.map((t) => Object.assign(el("p"), { textContent: t }))] : [Object.assign(el("p"), { textContent: fotos().length ? "Comparalo con la foto: nombres, números y fechas." : "Llená lo que quedó en blanco." })])); };

const pedir = async (que, mas) => {
  const d = new FormData(); d.set("csrf", campos.csrf.value); d.set("que", que); for (const [k, v] of mas) d.append(k, v);
  const r = await fetch("/panel/ia/hacer", { method: "POST", body: d }), j = await r.json().catch(() => ({ error: "No se pudo. Actualizá la página." })); if (!r.ok) throw new Error(j.error); return j;
};
const estado = (...dice) => { f.dataset.estado = dice.length ? "trabajando" : hay() ? "listo" : "vacio"; ocupar(...dice); if (dice.length) return; ajustar(); ojo();
  const o = $("orden"); if (o) o.placeholder = lleno() ? "Ponelo en A4 y agregá la firma de Ana Ruiz, secretaria" : "Constancia de trabajo para Ana Ruiz, cajera en la tienda desde 2021"; };
/** Lee las fotos con texto. Si ya había algo escrito no se toca: lo nuevo se suma en otra hoja. */
const leer = async (cuales = fotos(), sumar = false) => {
  if (!cuales.length) return; const mio = ++turno, de = modo, lado = cuales.length > 2 ? 1300 : cuales.length > 1 ? 1700 : 2200, previo = sumar && lleno() ? escribir() : ""; decir();
  try {
    let r; if (de === "orden") { estado([0, "Leyendo la foto…", "Tarda unos 25 segundos"], [12, "Armando el documento…", "Ya casi"], [35, "Terminando…", "Está tardando un poco más de lo normal"]); r = await pedir("documento", [["dicho", dicho], ...(await Promise.all(cuales.slice(0, 6).map((x) => jpeg(x.archivo, lado, x.vueltas)))).map((b) => ["foto", b])]); }
    else { r = { texto: "" }; for (const [i, x] of cuales.entries()) { estado([0, "Copiando el texto…", cuales.length > 1 ? `Hoja ${i + 1} de ${cuales.length}` : "Tarda unos 10 segundos"]); r.texto += `${(await pedir("transcribir", [["foto", await jpeg(x.archivo, lado, x.vueltas)]])).texto}\n\n`; if (mio !== turno) return; } }
    if (mio !== turno) return; const junto = (a, b) => (a ? `${a}\n\n[hoja]\n\n${b}` : b);
    if (!previo) for (const k in hechos) if (k !== de) delete hechos[k]; hechos[de] = { ojo: [...(previo ? hechos[de]?.ojo || [] : []), ...(r.ojo || [])] };
    if (r.copia && !(previo && !hechos.copia)) hechos.copia = { texto: junto(previo && hechos.copia?.texto, r.copia), como: { ...BASICO, papel: como.papel, subrayado: false } }; else if (previo) delete hechos[de === "orden" ? "copia" : "orden"];
    poner(junto(previo, r.texto), r.estilo && !previo ? { ...r.estilo, papel: como.papel } : como); ojo();
  } catch (e) { if (mio === turno) decir(e.message || "Esa foto no se pudo leer."); } finally { if (mio === turno) estado(); }
};

// -- las hojas que se van sumando: cédula, título, otras fotos --
const direccion = (b) => (b ? URL.createObjectURL(b) : "");
/** Deja la foto lista para su hoja: derecha y sin la mesa. Si no se puede, va como vino. */
const alistar = async (x) => {
  if (x.va === "leer") return; const va = x.va; let b = null;
  if (va === "cedula" || va === "hoja") {
    x.escaneada ||= {}; const cual = va === "cedula" ? "1" : "0";
    if (!x.escaneada[cual]) try { const r = await pedir("escanear", [["foto", await jpeg(x.archivo, 2200)], ["tarjeta", cual]]); x.escaneada[cual] = new Blob([Uint8Array.from(atob(r.imagen), (l) => l.charCodeAt(0))], { type: "image/jpeg" }); } catch { decir("Una foto no se pudo recortar sola: va entera. Revisala."); }
    b = x.escaneada[cual];
  }
  b = await jpeg(b || x.archivo, 1700, x.vueltas, va === "retrato"); if (x.va === va) { x.lista = b; x.dir = direccion(b); x.forma = await createImageBitmap(b).then((i) => { const r = i.width / i.height; i.close(); return r; }); }
};
const boton = (t, dice, hacer, no = false) => { const b = Object.assign(el("button"), { type: "button", textContent: t, title: dice, disabled: no }); b.setAttribute("aria-label", dice); b.addEventListener("click", hacer); return b; };
const cabe = (x, h) => { const [w, a] = medida(), W = w - 2 * como.margen, H = a - 2 * como.margen - .6; return h.cedula ? Math.min(W, CEDULA[ancho] * Math.min(1, x.forma)) : Math.min(W, H * x.forma); }; // en cm; una tarjeta parada mide igual, pero de alto
const hojaSumada = (h) => { const d = el("div", "hoja-sumada"); d.append(...h.piezas.filter((x) => x.lista).map((x) => { const i = Object.assign(new Image(), { src: x.dir, alt: VA[x.va] }); i.style.width = `${cabe(x, h)}cm`; return i; })); return d; };
const CORTO = { leer: "Texto", cedula: "Cédula", hoja: "Hoja", entera: "Entera", retrato: "Carnet" }, deQue = (x) => (x.dir && x.va !== "leer" ? x.dir : x.dirOriginal ||= direccion(x.archivo));
// al tocar una foto de la izquierda: se ve en grande y se dice cómo va
const menu = Object.assign(el("div", "menu-pieza"), { popover: "auto" }); document.body.append(menu);
const abrirPieza = (x, n, b) => {
  const mover = (a) => { menu.hidePopover(); piezas.splice(a, 0, ...piezas.splice(n, 1)); mostrar(); guardar(); }, y = (hacer) => () => { menu.hidePopover(); hacer(); }, vas = el("div", "vas"), pie = el("div", "pie-menu");
  vas.append(...Object.entries(VA).map(([v, t]) => { const o = boton(t, t, y(() => v !== x.va && cambiarVa(x, v))); if (v === x.va) { o.className = "si"; o.setAttribute("aria-current", "true"); } return o; }));
  pie.append(...[n > 0 && boton("← Antes", "Poner antes", () => mover(n - 1)), n < piezas.length - 1 && boton("Después →", "Poner después", () => mover(n + 1)), x.va !== "leer" && boton("Girar", "Girar", y(() => girar(x))), boton("Quitar", "Quitar", y(() => quitar(x)))].filter(Boolean));
  menu.replaceChildren(Object.assign(new Image(), { src: deQue(x), alt: "La foto" }), vas, pie); menu.showPopover(); const r = b.getBoundingClientRect(); Object.assign(menu.style, { left: `${r.right + 8}px`, top: `${Math.max(8, Math.min(r.top, innerHeight - menu.offsetHeight - 8))}px` });
};
const mostrar = () => {
  const cara = piezas.find((x) => x.va === "retrato" && x.lista); papel.querySelector("img.retrato")?.remove();
  if (cara && lleno()) { const i = Object.assign(new Image(), { src: cara.dir, alt: "Foto de la persona", className: "retrato" }), p = papel.querySelector(".portada"); if (p) p.after(i); else papel.prepend(i); }
  papel.hidden = !lleno() && hojas().length > 0; $("sumadas").replaceChildren(...hojas().map((h) => { const d = hojaSumada(h); d.classList.add("papel"); return d; }));
  f.classList.toggle("sin-leer", !fotos().length); f.classList.toggle("sin-texto", !lleno() && hojas().length > 0); $("modos").hidden = !fotos().length; $("ancho-cedula").hidden = !piezas.some((x) => x.va === "cedula"); for (const r of campos.ancho) r.checked = r.value === ancho;
  $("piezas").replaceChildren(...piezas.map((x, n) => {
    const c = el("li"), b = Object.assign(el("button", "pz"), { type: "button", title: "Cómo va esta foto" }), m = el("span", "mi"); m.append(Object.assign(new Image(), { src: deQue(x), alt: "" })); b.append(m, CORTO[x.va]); b.addEventListener("click", () => abrirPieza(x, n, b)); c.append(b); return c;
  }));
  ajustar();
};
const preparar = async (cuales, dice) => { if (!cuales.length) return; const mio = ++turno; estado([0, dice, "Tarda unos 10 segundos"], [14, "Terminando…", "Ya casi"]); try { for (const x of cuales) await alistar(x); } catch { decir("Una de las fotos no se pudo abrir."); } if (mio !== turno) return; mostrar(); estado(); guardar(); };
const sinTexto = () => { if (!fotos().length && lleno()) { antes.push([escribir(), como]); papel.replaceChildren(); for (const k in hechos) delete hechos[k]; $("deshacer").hidden = false; } }; // se quitó la foto de donde salió
const libre = () => f.dataset.estado !== "trabajando";
const cambiarVa = async (x, va) => { if (!libre()) return mostrar(); const leia = x.va === "leer"; x.va = va; x.lista = null; x.vueltas = 0; if (va === "leer") { mostrar(); await leer([x], true); guardar(); } else { if (leia) sinTexto(); await preparar([x], "Recortando la foto…"); } };
const girar = async (x) => { if (!libre()) return; x.vueltas = (x.vueltas + 1) % 4; await preparar([x], "Girando…"); };
const quitar = (x) => { if (!libre()) return; piezas.splice(piezas.indexOf(x), 1); if (x.url) fuera.add(x.url); if (x.va === "leer") sinTexto(); mostrar(); estado(); if (hay()) guardar(); else if (clave) sessionStorage.removeItem(clave); };
const agregar = async (nuevas) => { // nuevas: [{ archivo, url }]
  decir(); if (!libre()) return decir("Esperá que termine con esta y la sumás.");
  const suma = nuevas.filter((x) => /^image\//.test(x.archivo.type) && !(x.url && piezas.some((y) => y.url === x.url))).slice(0, 12 - piezas.length).map((x) => ({ ...x, va: "leer", vueltas: 0, que: sabe[x.url] || (f.hasAttribute("data-ia") ? "" : "?") }));
  if (!suma.length) return nuevas.length && piezas.length >= 12 ? decir("Caben hasta 12 fotos en un documento.") : undefined;
  let sinIa = f.hasAttribute("data-ia") ? "" : "La IA todavía no está conectada."; const mio = ++turno, escrito = lleno() || fotos().length > 0; if (suma.some((x) => !x.que)) estado([0, suma.length > 1 ? "Viendo qué es cada foto…" : "Viendo qué es la foto…", ""]);
  await Promise.all(suma.filter((x) => !x.que).map(async (x) => { try { x.que = (await pedir("que_es", [["foto", await jpeg(x.archivo, 700)]])).que; } catch (e) { x.que = "?"; sinIa = e.message; } }));
  if (mio !== turno) return; const va = comoVa(suma.map((x) => x.que), dicho, escrito); suma.forEach((x, i) => { x.va = va[i]; }); piezas.push(...suma); for (const x of suma) fuera.delete(x.url); mostrar();
  const leo = suma.filter((x) => x.va === "leer"), otras = suma.filter((x) => x.va !== "leer"); let error = sinIa && `${sinIa} Las fotos van como vienen.`; // sin IA igual se arma: cada quien dice cómo va cada foto
  if (leo.length) { await leer(leo, escrito); error ||= $("problema").textContent; } await preparar(otras, otras.length > 1 ? "Recortando las fotos…" : "Recortando la foto…"); if (error) decir(error); if (!hay()) estado();
};
const cambiar = async () => {
  const orden = $("orden").value.trim(); if (!orden || f.dataset.estado === "trabajando") return; decir(); const mio = ++turno; estado([0, lleno() ? "Haciendo el cambio…" : "Escribiendo el documento…", "Tarda unos 10 segundos"]);
  try { const r = await pedir("cambiar", [["texto", escribir()], ["estilo", JSON.stringify(como)], ["orden", orden]]); if (mio === turno) { poner(r.texto, r.estilo); $("orden").value = ""; } } catch (e) { if (mio === turno) decir(e.message); } finally { if (mio === turno) estado(); }
};

f.addEventListener("change", (e) => {
  const n = e.target.name;
  if (n === "modo") { guardar(); modo = campos.modo.value; antes.length = 0; if (hechos[modo]?.texto) { papel.replaceChildren(); poner(hechos[modo].texto, hechos[modo].como); ojo(); } else leer(); }
  if (n === "ancho") { ancho = campos.ancho.value; mostrar(); guardar(); }
  if (n === "letra" || n === "papel") { como = { ...como, [n]: campos[n].value }; mostrar(); guardar(); }
});
for (const [id, d] of [["menos", -1], ["mas", 1]]) $(id).addEventListener("click", () => { const n = Math.min(40, Math.max(8, como.tamano + d)); como = { ...como, tamano: n, titulo: como.titulo + n - como.tamano }; ajustar(); guardar(); });
let espera; papel.addEventListener("input", () => { clearTimeout(espera); espera = setTimeout(() => { ajustar(); guardar(); }, 600); });
$("cambiar").addEventListener("click", cambiar); $("orden").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); cambiar(); } });
$("deshacer").addEventListener("click", () => { const a = antes.pop(); if (a) poner(a[0], a[1], false); });
for (const x of f.querySelectorAll(".archivos")) x.addEventListener("change", (e) => { agregar([...e.target.files].map((archivo) => ({ archivo }))); e.target.value = ""; });
document.addEventListener("paste", (e) => { // en la hoja solo entra texto, sin el formato de otra página
  const a = [...(e.clipboardData?.files || [])]; if (a.length) { e.preventDefault(); return agregar(a.map((archivo) => ({ archivo }))); }
  if (papel.contains(e.target)) { e.preventDefault(); document.execCommand("insertText", false, e.clipboardData.getData("text/plain")); }
});
addEventListener("dragover", (e) => e.preventDefault()); addEventListener("drop", (e) => { e.preventDefault(); agregar([...(e.dataTransfer?.files || [])].map((archivo) => ({ archivo }))); });
document.execCommand("defaultParagraphSeparator", false, "p");
f.addEventListener("submit", async (e) => {
  if (!hay()) { e.preventDefault(); return decir("Todavía no hay nada escrito."); } campos.texto.value = lleno() ? escribir() : ""; campos.estilo.value = JSON.stringify(como);
  const cara = lleno() && piezas.find((x) => x.va === "retrato" && x.lista), son = hojas(); if (!son.length && !cara) return; e.preventDefault(); decir();
  const d = new FormData(f), van = []; for (const k of ["modo", "ancho", "letra", "papel"]) d.delete(k); d.set("hojas", JSON.stringify(son.map((h) => h.piezas.filter((x) => x.lista).map((x) => [van.push(x) - 1, +cabe(x, h).toFixed(2)])))); if (cara) d.set("retrato", String(van.push(cara) - 1));
  for (const x of van) d.append("imagen", x.lista, "foto.jpg");
  try { const r = await fetch(f.action, { method: "POST", body: d }); if (!r.ok || !/wordprocessingml/.test(r.headers.get("content-type"))) throw 0; const a = Object.assign(el("a"), { href: URL.createObjectURL(await r.blob()), download: "documento.docx" }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); } catch { decir("El Word no se pudo hacer. Probá otra vez."); }
});
$("imprimir").addEventListener("click", async () => {
  if (!hay()) return decir("Todavía no hay nada escrito.");
  const x = el("div", "para-imprimir texto-impreso"), [w, h] = medida(), regla = new CSSStyleSheet(); regla.replaceSync(`@page { size: ${w}cm ${h}cm; margin: ${como.margen}cm }`);
  vestir(x); if (lleno()) x.append(...[...papel.childNodes].map((n) => n.cloneNode(true))); x.append(...hojas().map(hojaSumada)); await Promise.all([...x.querySelectorAll("img")].map((i) => i.decode().catch(() => 0)));
  document.adoptedStyleSheets = [regla]; const vuelven = await salen(document.querySelectorAll("#mesa-papel .papel:not([hidden])")); document.documentElement.classList.add("imprimiendo"); document.body.append(x); print(); vuelven(); impreso(son); document.documentElement.classList.remove("imprimiendo"); x.remove(); document.adoptedStyleSheets = [];
});

const deUrls = async (urls) => (await Promise.all(urls.map(async (url) => ({ url, archivo: (await traer(new URLSearchParams([["foto", url]])))[0] })))).filter((x) => x.archivo);
addEventListener("message", async (e) => { // el chat: «Sumar al documento»
  if (e.origin !== location.origin || e.source !== parent || !Array.isArray(e.data?.sumar)) return; Object.assign(sabe, e.data.que); agregar(await deUrls(e.data.sumar.filter((x) => typeof x === "string").slice(0, 12)));
});
if (campos.texto.value.trim()) { poner(campos.texto.value, BASICO, false); ojo(); }
const pedidas = trae.getAll("foto"), guardado = clave && JSON.parse(sessionStorage.getItem(clave) || "null");
if (guardado?.piezas?.some((x) => pedidas.includes(x.url))) { // sigue donde iba, y se suma lo que no estaba
  const vienen = await deUrls(guardado.piezas.map((x) => x.url)); for (const x of guardado.piezas) { const y = vienen.find((z) => z.url === x.url); if (y) piezas.push({ ...x, ...y }); }
  Object.assign(hechos, guardado.hechos); modo = guardado.modo; ancho = guardado.ancho; for (const u of guardado.fuera || []) fuera.add(u); for (const r of campos.modo) r.checked = r.value === modo; if (hechos[modo]?.texto) { poner(hechos[modo].texto, hechos[modo].como, false); ojo(); } else mostrar();
  await preparar(piezas.filter((x) => x.va !== "leer"), "Abriendo el documento…"); const faltan = pedidas.filter((u) => !fuera.has(u) && !piezas.some((x) => x.url === u)); if (faltan.length) await agregar(await deUrls(faltan));
} else {
  const llegan = [...await deUrls(pedidas), ...(trae.has("local") ? (await traer(new URLSearchParams([["local", trae.get("local")]]))).map((archivo) => ({ archivo })) : [])]; if (llegan.length) agregar(llegan);
}
