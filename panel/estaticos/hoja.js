// Arma hojas para imprimir en el navegador: varias por página, con medida exacta en centímetros o un póster en varias hojas.
// Las fotos no salen de esta compu. Todas las cuentas van en centímetros.
export const PAPEL = { carta: [21.59, 27.94], oficio: [21.59, 33.02], legal: [21.59, 35.56], a4: [21, 29.7], tabloide: [27.94, 43.18] };
const PEGA = 1; // lo que cada hoja del póster repite de la de al lado

/** Lee «16 14 12» o «10x15». Un número solo es el lado más largo. */
export const leerMedidas = (texto) => [...texto.replace(/,(?=\d)/g, ".").matchAll(/(\d+(?:\.\d+)?)\s*(?:cm)?\s*(?:[x×*]\s*(\d+(?:\.\d+)?))?/gi)]
  .map(([, a, b]) => (b ? { w: +a, h: +b } : { lado: +a })).filter((m) => (m.lado ?? Math.min(m.w, m.h)) >= 0.5);

const NUMEROS = { un: 1, una: 1, uno: 1, dos: 2, tres: 3, cuatro: 4, cinco: 5, seis: 6, siete: 7, ocho: 8, nueve: 9, diez: 10, doce: 12, quince: 15, veinte: 20 };
const N = `\\b(\\d{1,3}|${Object.keys(NUMEROS).join("|")})`, num = (x) => NUMEROS[x] ?? +x;

/** Saca de lo que escribió el cliente lo que hace falta para armar la hoja y el pedido. Son reglas, no IA: lo que no entiende queda en blanco. */
export function entender(texto) {
  const t = ` ${texto.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, " ")} `, r = {}, busca = (e) => t.match(new RegExp(e));
  let m;
  if ((m = busca(`poster (?:de |en )?${N} (?:paginas?|hojas?)`))) {
    const n = num(m[1]), lado = Math.max(1, Math.round(Math.sqrt(n)));
    r.poster = { 2: [1, 2], 6: [2, 3], 12: [3, 4], 30: [5, 6] }[n] || [lado, Math.ceil(n / lado)];
  } else if ((m = busca(`${N} hojas? de alto (?:x|×|por|y)? ?${N} (?:hojas? )?de ancho`))) r.poster = [num(m[2]), num(m[1])];
  else if ((m = busca(`${N} hojas? de ancho (?:x|×|por|y)? ?${N} (?:hojas? )?de alto`))) r.poster = [num(m[1]), num(m[2])];
  else {
    if ((m = busca(`${N} (?:[a-z]+ ){0,3}?(?:por|en) (?:una |cada |la )?(?:sola |misma )?(?:pagina|hoja)`))) r.por = num(m[1]);
    const cifra = "(\\d+(?:[.,]\\d+)?)", pares = (unidad) => [...t.matchAll(new RegExp(`${cifra} ?(?:${unidad})? ?(?:x|×|por) ?${cifra} ?(?:en )?(?:${unidad})`, "g"))].map((x) => [x[1], x[2]].map((n) => parseFloat(n.replace(",", "."))));
    const cm = pares("cm|centimetros"), pulgadas = pares("pulgadas?|pulg"), serie = t.match(/ (\d{1,2}(?:(?: ?, ?| y | )\d{1,2})+)(?: ?cm| centimetros| )/), sola = t.match(/ (\d{1,2}(?:[.,]\d)?) ?(?:cm|centimetros)/);
    if (cm.length) r.medidas = cm.map((p) => p.join("x")).join(" ");
    else if (pulgadas.length) r.medidas = pulgadas.map((p) => p.map((n) => +(n * 2.54).toFixed(1)).join("x")).join(" ");
    else if (serie && serie[1].match(/\d+/g).every((n) => +n >= 2 && +n <= 60)) r.medidas = serie[1].match(/\d+/g).join(" ");
    else if (sola) r.medidas = sola[1];
    if ((m = busca(`(?:son|serian|ocupo|necesito|quiero|voy a ocupar) (?:como |unas? |unos )?${N} (?:por todas|en total|tarjet|foto|sticker|imagen|calcoman|etiqueta)`)) || (m = busca(`${N} (?:por todas|en total)`))) r.total = num(m[1]);
    if (r.total === r.por) delete r.total;
  }
  if ((m = busca(`${N} (?:copias?|juegos?|ejemplares|impresiones)`))) r.copias = num(m[1]);
  if (/blanco y negro|b\/n|\bbn\b|en negro/.test(t)) r.color = "Blanco y negro"; else if (/a color/.test(t)) r.color = "Color";
  if ((m = t.match(/\b(carta|oficio|legal|a4|tabloide)\b/))) r.papel = m[1];
  if ((m = t.match(/papel foto|fotografico|cartoncillo|sticker|adhesivo|opalina|papel bond/))) r.material = m[0] === "fotografico" ? "papel foto" : m[0] === "adhesivo" ? "sticker" : m[0];
  if (/anill|encuadern|empast|espiral/.test(t)) r.acabado = "Encuadernado"; else if (/engrap/.test(t)) r.acabado = "Engrapado"; else if (/lamin|plastific/.test(t)) r.acabado = "Laminado";
  if ((m = t.match(/(?:a las|a la|tipo) (\d{1,2})(?::(\d\d))? ?(a\.? ?m|p\.? ?m|de la tarde|de la manana)?/)) && +m[1] >= 1 && +m[1] <= 12) {
    let h = +m[1] % 12; const s = m[3] || "";
    if (/^p|tarde/.test(s) || (!s && h < 7)) h += 12; // sin decir más, de 12 a 6 es de la tarde
    r.hora = `${String(h).padStart(2, "0")}:${m[2] || "00"}`;
  }
  if (/\bmanana\b/.test(t.replace(/(?:de|en|por) la manana/g, ""))) r.cuando = "manana"; else if (/\bhoy\b|ahorita|para ya/.test(t) || r.hora) r.cuando = "hoy";
  return r;
}

const cabe = (r, w, h) => (w / h > r ? [h * r, h] : [w, w / r]); // el tamaño más grande que entra sin recortar

/** `fotos`: [{ r: ancho/alto, copias }]. Devuelve { w, h, hojas: [[{ f, x, y, w, h, giro }]], final? } o lanza un Error que se le muestra a la persona. */
export function acomodar(fotos, o) {
  const [pw, ph] = PAPEL[o.papel], m = o.orilla, g = o.espacio, lados = [[pw, ph], [ph, pw]];
  if (o.modo === "poster") {
    const r = fotos[0].r; let mejor;
    for (const [w, h] of lados) {
      const uw = w - 2 * m, uh = h - 2 * m, tw = o.cols * uw - (o.cols - 1) * PEGA, th = o.filas * uh - (o.filas - 1) * PEGA, t = o.llenar ? [tw, th] : cabe(r, tw, th), area = Math.min(...cabe(r, tw, th));
      if (!mejor || area > mejor.area) mejor = { w, h, uw, uh, tw, th, t, area };
    }
    const { w, h, uw, uh, tw, th, t } = mejor, hojas = [];
    for (let y = 0; y < o.filas; y++) for (let x = 0; x < o.cols; x++) {
      hojas.push([{ f: 0, x: m + (tw - t[0]) / 2 - x * (uw - PEGA), y: m + (th - t[1]) / 2 - y * (uh - PEGA), w: t[0], h: t[1], giro: false, ventana: [m, m, uw, uh] }]);
    }
    return { w, h, hojas, final: t };
  }
  if (o.modo === "varias") {
    const n = o.por, lista = fotos.flatMap((f, i) => Array(f.copias).fill(i)), r = fotos[0].r; let mejor;
    for (const [w, h] of lados) for (let c = 1; c <= n; c++) {
      const filas = Math.ceil(n / c), cw = (w - 2 * m - (c - 1) * g) / c, ch = (h - 2 * m - (filas - 1) * g) / filas;
      if (cw < 0.5 || ch < 0.5) continue;
      const area = Math.max(...[r, 1 / r].map((x) => { const [a, b] = cabe(x, cw, ch); return a * b; }));
      if (!mejor || area > mejor.area + 0.01) mejor = { w, h, c, cw, ch, area };
    }
    if (!mejor) throw new Error("No caben tantas en esa hoja.");
    const { w, h, c, cw, ch } = mejor, hojas = [];
    lista.forEach((f, i) => {
      if (i % n === 0) hojas.push([]);
      const k = i % n, q = fotos[f].r, a = cabe(q, cw, ch), b = cabe(1 / q, cw, ch), giro = b[0] * b[1] > a[0] * a[1] + 0.01, [iw, ih] = o.llenar ? [cw, ch] : giro ? b : a;
      hojas.at(-1).push({ f, x: m + (k % c) * (cw + g) + (cw - iw) / 2, y: m + Math.floor(k / c) * (ch + g) + (ch - ih) / 2, w: iw, h: ih, giro });
    });
    return { w, h, hojas };
  }
  const piezas = fotos.flatMap((f, i) => o.medidas.flatMap((d) => Array(f.copias).fill(d.lado ? { f: i, w: f.r >= 1 ? d.lado : d.lado * f.r, h: f.r >= 1 ? d.lado / f.r : d.lado } : { f: i, w: d.w, h: d.h })));
  if (!piezas.length) throw new Error("Escribí las medidas en centímetros. Por ejemplo: 10x15");
  let mejor;
  for (const [w, h] of lados) for (const acostar of [false, true]) {
    const uw = w - 2 * m, uh = h - 2 * m, e = 0.005;
    const ps = piezas.map((p) => { const giro = acostar ? p.h > p.w : false, d = giro ? { w: p.h, h: p.w } : p; return d.w > uw + e || d.h > uh + e ? { f: p.f, w: d.h, h: d.w, giro: !giro } : { f: p.f, w: d.w, h: d.h, giro }; });
    if (ps.some((p) => p.w > uw + e || p.h > uh + e)) continue;
    ps.sort((a, b) => b.h - a.h || b.w - a.w);
    const hojas = [], filas = []; // cada pieza va en la primera fila donde quepa
    for (const p of ps) {
      let fila = filas.find((q) => p.h <= q.alto + e && q.x + p.w <= uw + e);
      if (!fila) {
        let i = hojas.findIndex((q) => q.y + p.h <= uh + e);
        if (i < 0) { hojas.push({ y: 0, piezas: [] }); i = hojas.length - 1; }
        fila = { hoja: i, x: 0, y: hojas[i].y, alto: p.h }; filas.push(fila); hojas[i].y += p.h + g;
      }
      hojas[fila.hoja].piezas.push({ ...p, x: m + fila.x, y: m + fila.y }); fila.x += p.w + g;
    }
    if (!mejor || hojas.length < mejor.hojas.length) mejor = { w, h, hojas: hojas.map((q) => q.piezas) };
  }
  if (!mejor) {
    const largo = Math.max(...piezas.map((p) => Math.max(p.w, p.h)));
    throw new Error(`Una de ${+largo.toFixed(1)} cm no cabe en esa hoja. Probá un papel más grande o «Póster en hojas».`);
  }
  return mejor;
}

/** Un PDF con una imagen JPEG por página, a tamaño real. */
export function pdf(paginas) {
  const partes = [], lugar = [], letra = new TextEncoder(); let largo = 0;
  const pon = (x) => { const b = typeof x === "string" ? letra.encode(x) : x; partes.push(b); largo += b.length; };
  const objeto = (n, x) => { lugar[n] = largo; pon(`${n} 0 obj\n`); x(); pon("\nendobj\n"); };
  pon("%PDF-1.4\n");
  objeto(1, () => pon("<</Type/Catalog/Pages 2 0 R/ViewerPreferences<</PrintScaling/None>>>>"));
  objeto(2, () => pon(`<</Type/Pages/Count ${paginas.length}/Kids[${paginas.map((_, i) => `${3 + i * 3} 0 R`).join(" ")}]>>`));
  paginas.forEach((p, i) => {
    const n = 3 + i * 3, w = (p.cm[0] / 2.54 * 72).toFixed(2), h = (p.cm[1] / 2.54 * 72).toFixed(2), que = `q ${w} 0 0 ${h} 0 0 cm /F Do Q`;
    objeto(n, () => pon(`<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${w} ${h}]/Resources<</XObject<</F ${n + 1} 0 R>>>>/Contents ${n + 2} 0 R>>`));
    objeto(n + 1, () => { pon(`<</Type/XObject/Subtype/Image/Width ${p.px[0]}/Height ${p.px[1]}/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode/Length ${p.jpeg.length}>>stream\n`); pon(p.jpeg); pon("\nendstream"); });
    objeto(n + 2, () => pon(`<</Length ${que.length}>>stream\n${que}\nendstream`));
  });
  const xref = largo;
  pon(`xref\n0 ${lugar.length}\n0000000000 65535 f \n${lugar.slice(1).map((x) => `${String(x).padStart(10, "0")} 00000 n \n`).join("")}trailer<</Size ${lugar.length}/Root 1 0 R>>\nstartxref\n${xref}\n%%EOF`);
  return new Blob(partes, { type: "application/pdf" });
}

/** `hojas`: [{ cm: [ancho, alto], px: [ancho, alto], blob }] con cada página en JPEG. */
export async function bajar(hojas, nombre) {
  for (const h of hojas) h.jpeg = new Uint8Array(await h.blob.arrayBuffer());
  const u = URL.createObjectURL(pdf(hojas));
  Object.assign(document.createElement("a"), { href: u, download: nombre }).click();
  setTimeout(() => URL.revokeObjectURL(u), 60000);
}
export async function imprimir(hojas) {
  const [w, h] = hojas[0].cm, caja = document.createElement("div"), regla = new CSSStyleSheet(), raiz = document.documentElement;
  caja.className = "para-imprimir"; document.adoptedStyleSheets = [regla];
  regla.replaceSync(`@page { size: ${w}cm ${h}cm; margin: 0 } @media print { .para-imprimir img { width: ${w}cm; height: ${h - .02}cm } }`);
  await Promise.all(hojas.map((x) => { const i = Object.assign(document.createElement("img"), { alt: "", src: URL.createObjectURL(x.blob) }); caja.append(i); return i.decode(); }));
  document.body.append(caja); raiz.classList.add("imprimiendo"); print();
  raiz.classList.remove("imprimiendo"); for (const i of caja.children) URL.revokeObjectURL(i.src); caja.remove(); document.adoptedStyleSheets = [];
}

const formulario = globalThis.document?.getElementById("armar");
if (formulario) {
  const $ = (id) => document.getElementById(id), crear = (e, mas = {}) => Object.assign(document.createElement(e), mas), fotos = []; let plan = null, turno = 0, porFoto = null, pedido = new URLSearchParams({ tipo: "impresion" });
  const valor = (n) => formulario.elements[n].value, marcado = (n) => formulario.elements[n].checked;
  const entre = (n, a, b, si) => { const v = parseFloat(String(valor(n)).replace(",", ".")); return Number.isFinite(v) ? Math.min(b, Math.max(a, v)) : si; };
  const opciones = () => {
    const [c, f] = valor("hojas").split("x").map(Number);
    return { modo: valor("modo"), papel: valor("papel"), por: Math.round(entre("otra", 1, 100, +valor("por"))), medidas: leerMedidas(valor("medidas")), cols: Math.round(entre("ancho", 1, 8, c)),
      filas: Math.round(entre("alto", 1, 8, f)), llenar: marcado("llenar"), guias: marcado("guias"), gris: marcado("gris"), orilla: entre("orilla", 0, 3, .5), espacio: entre("espacio", 0, 3, .3) };
  };

  const pintar = (lienzo, hoja, o, dpi) => {
    const k = dpi / 2.54, x = lienzo.getContext("2d");
    lienzo.width = Math.round(plan.w * k); lienzo.height = Math.round(plan.h * k);
    x.fillStyle = "#fff"; x.fillRect(0, 0, lienzo.width, lienzo.height); x.imageSmoothingQuality = "high";
    for (const p of hoja) {
      const img = fotos[p.f].img, v = p.ventana || [p.x, p.y, p.w, p.h];
      x.save(); x.beginPath(); x.rect(...v.map((n) => n * k)); x.clip(); x.filter = o.gris ? "grayscale(1)" : "none";
      x.translate((p.x + p.w / 2) * k, (p.y + p.h / 2) * k); if (p.giro) x.rotate(Math.PI / 2);
      const w = (p.giro ? p.h : p.w) * k, h = (p.giro ? p.w : p.h) * k, e = Math.max(w / img.width, h / img.height);
      x.beginPath(); x.rect(-w / 2, -h / 2, w, h); x.clip(); // si la medida no es de la misma forma, se recorta la orilla: nunca se estira
      x.drawImage(img, -img.width * e / 2, -img.height * e / 2, img.width * e, img.height * e); x.restore();
      if (o.guias && o.modo !== "poster") { x.strokeStyle = "#9a9a9a"; x.lineWidth = Math.max(1, .02 * k); x.strokeRect(p.x * k, p.y * k, p.w * k, p.h * k); }
    }
  };

  const total = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;
  const mostrar = () => {
    const o = opciones(), mio = ++turno, hay = fotos.length > 0;
    formulario.dataset.modo = o.modo; plan = null; $("problema").textContent = "";
    if (hay) try { plan = acomodar(fotos.map((f) => ({ r: f.img.width / f.img.height, copias: f.copias ?? (o.modo === "varias" && fotos.length === 1 ? o.por : 1) })), o); } catch (e) { $("problema").textContent = e.message; }
    for (const id of ["imprimir", "bajar"]) $(id).disabled = !plan;
    $("precio").href = "/panel/calcular" + (plan ? `?paginas=${plan.hojas.length}` : "");
    const lista = $("hojas"); lista.replaceChildren();
    if (!plan) { $("resumen").textContent = hay ? "Revisá lo que está en rojo." : "Aquí vas a ver la hoja."; return; }
    const papel = formulario.querySelector("[name=papel]:checked + span").textContent.toLowerCase(), cuantas = plan.hojas.reduce((n, q) => n + q.length, 0);
    const cm = (n) => +n.toFixed(1), una = plan.hojas[0][0];
    $("resumen").textContent = o.modo === "poster" ? `Póster de ${cm(plan.final[0])} × ${cm(plan.final[1])} cm en ${total(plan.hojas.length, "hoja", "hojas")} ${papel}`
      : `${total(cuantas, "foto", "fotos")} en ${total(plan.hojas.length, "hoja", "hojas")} ${papel}` + (o.modo === "varias" ? `, de ${cm(una.w)} × ${cm(una.h)} cm` : "");
    const floja = plan.hojas.flat().some((p) => { const i = fotos[p.f].img, w = p.giro ? p.h : p.w, h = p.giro ? p.w : p.h; return Math.min(i.width / w, i.height / h) * 2.54 < 90; });
    if (floja) $("problema").textContent = "Ojo: la foto es chica para ese tamaño y puede salir borrosa.";
    lista.classList.toggle("en-poster", o.modo === "poster"); lista.style.setProperty("--cols", o.cols);
    plan.hojas.slice(0, 64).forEach((h) => { const l = crear("canvas"); l.setAttribute("role", "img"); l.setAttribute("aria-label", "Vista previa de la hoja"); lista.append(l); requestAnimationFrame(() => mio === turno && pintar(l, h, o, plan.hojas.length > 6 ? 40 : 75)); });
  };

  const listar = () => {
    $("fotos").replaceChildren(...fotos.map((f) => {
      const li = crear("li"), l = crear("canvas", { width: 88, height: 88 }), x = l.getContext("2d"), e = Math.max(88 / f.img.width, 88 / f.img.height), et = crear("label", { textContent: "Copias" }),
        n = crear("input", { type: "number", min: 1, max: 500, inputMode: "numeric", value: f.copias ?? "", placeholder: "Las que caben" }), q = crear("button", { type: "button", textContent: "Quitar", className: "enlace" });
      x.drawImage(f.img, (88 - f.img.width * e) / 2, (88 - f.img.height * e) / 2, f.img.width * e, f.img.height * e);
      if (fotos.length > 1) n.placeholder = "1";
      n.addEventListener("input", () => { const v = parseInt(n.value, 10); f.copias = v > 0 ? Math.min(v, 500) : null; mostrar(); });
      q.addEventListener("click", () => { fotos.splice(fotos.indexOf(f), 1); listar(); });
      et.append(n); li.append(l, et, q); return li;
    })); mostrar();
  };
  const agregar = async (archivos) => {
    let malo = "";
    for (const a of archivos) {
      if (fotos.length >= 30) { malo = "Son 30 fotos como máximo."; break; }
      try { fotos.push({ img: await createImageBitmap(a), copias: porFoto }); } catch { malo = /pdf|word|officedocument/.test(a.type) ? "Aquí van fotos e imágenes. Los PDF y Word se imprimen desde su programa." : "Esa imagen no se pudo abrir. Guardala como JPG o PNG."; }
    }
    listar(); if (malo) $("problema").textContent = malo;
  };

  // las hojas de verdad, a 300 puntos por pulgada, de una en una para no llenar la memoria
  const fabricar = async () => {
    const o = opciones(), l = crear("canvas"), r = [];
    for (const h of plan.hojas) { pintar(l, h, o, 300); r.push({ cm: [plan.w, plan.h], px: [l.width, l.height], blob: await new Promise((ok) => l.toBlob(ok, "image/jpeg", .93)) }); }
    return r;
  };
  const ocupado = (b, hacer) => async () => { if (!plan || b.disabled) return; const antes = [...b.childNodes]; b.disabled = true; b.textContent = "Un momento…"; try { await hacer(); } catch { $("problema").textContent = "No se pudo. Probá con menos hojas."; } b.replaceChildren(...antes); b.disabled = !plan; };
  $("bajar").addEventListener("click", ocupado($("bajar"), async () => bajar(await fabricar(), "hoja-para-imprimir.pdf")));
  $("imprimir").addEventListener("click", ocupado($("imprimir"), async () => imprimir(await fabricar())));

  // lo que escribió el cliente llena los controles; la persona lo revisa y cambia lo que quiera
  const campos = formulario.elements, poner = (n, v) => { const x = [...campos[n]].find((y) => y.value === String(v)); if (x) x.checked = true; return !!x; };
  const usar = () => {
    const dicho = campos.dicho.value.trim(), r = entender(dicho), dice = [];
    if (r.poster) { poner("modo", "poster"); [campos.ancho.value, campos.alto.value] = r.poster; dice.push(`póster de ${r.poster[0]} × ${r.poster[1]} hojas`); }
    else if (r.medidas) { poner("modo", "medida"); campos.medidas.value = r.medidas; dice.push(`${r.medidas.replaceAll("x", " × ")} cm`); }
    else if (r.por) { poner("modo", "varias"); campos.otra.value = poner("por", r.por) ? "" : r.por; dice.push(`${r.por} por página`); }
    porFoto = Math.min(500, r.total ?? (r.por || r.medidas ? r.copias : 0) ?? 0) || null;
    for (const f of fotos) f.copias = porFoto;
    if (porFoto) dice.push(`${porFoto} en total`); else if (r.copias) dice.push(total(r.copias, "copia", "copias"));
    if (r.papel) { poner("papel", r.papel); dice.push(`papel ${r.papel}`); }
    if (r.color) { campos.gris.checked = r.color !== "Color"; dice.push(r.color.toLowerCase()); }
    if (r.material) dice.push(r.material); if (r.acabado) dice.push(r.acabado.toLowerCase());
    if (r.hora) dice.push(`para las ${(+r.hora.slice(0, 2) + 11) % 12 + 1}${r.hora.slice(2)}`);
    $("entendi").textContent = !dicho ? "" : dice.length ? `Entendí: ${dice.join(", ")}. Revisalo.` : "No encontré medidas ni cantidades. Elegilas abajo.";
    const q = { tipo: "impresion", detalle: dicho.slice(0, 1500), d_impresion_copias: r.copias ?? (r.poster || r.por || r.medidas ? 1 : ""), d_impresion_color: r.color, d_impresion_acabado: r.acabado,
      d_impresion_tamano: r.papel && ({ carta: "Carta", oficio: "Oficio" }[r.papel] || "Otro"), cuando: r.cuando, hora: r.hora, entrega: "retira" };
    pedido = new URLSearchParams(Object.entries(q).filter(([, v]) => v)); listar();
  };
  campos.dicho.addEventListener("input", (e) => { e.stopPropagation(); usar(); });
  $("anotar").addEventListener("click", () => { if (plan) pedido.set("d_impresion_paginas", plan.hojas.length); $("anotar").href = `/panel/pedidos/nuevo?${pedido}`; });

  $("archivos").addEventListener("change", (e) => { agregar([...e.target.files]); e.target.value = ""; });
  document.addEventListener("paste", (e) => { const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); agregar(f); } });
  const soltar = formulario.querySelector(".soltar");
  addEventListener("dragover", (e) => { e.preventDefault(); soltar.classList.add("encima"); }); addEventListener("dragleave", () => soltar.classList.remove("encima"));
  addEventListener("drop", (e) => { e.preventDefault(); soltar.classList.remove("encima"); agregar([...(e.dataTransfer?.files || [])]); });
  formulario.addEventListener("submit", (e) => e.preventDefault());
  formulario.addEventListener("input", (e) => {
    if (e.target.name === "por") formulario.elements.otra.value = ""; if (e.target.name === "hojas") formulario.elements.ancho.value = formulario.elements.alto.value = "";
    if (e.target.name) mostrar();
  });
  for (const b of formulario.querySelectorAll("[data-medida]")) b.addEventListener("click", () => { formulario.elements.medidas.value = b.dataset.medida; mostrar(); });
  // desde un chat o un pedido: /panel/hoja#foto=…&dicho=… Va después del «#» para que lo que escribió el cliente no quede en los registros del servidor.
  const trae = new URLSearchParams(location.hash.slice(1));
  if (trae.get("dicho")) { campos.dicho.value = trae.get("dicho").slice(0, 1500); usar(); }
  Promise.all(trae.getAll("foto").filter((r) => /^\/panel\/(chats|pedidos)\/foto\/[0-9a-f]{64}$/.test(r)).slice(0, 12).map(async (r) => { const x = await fetch(r); return x.ok ? x.blob() : null; }))
    .then((b) => b.some(Boolean) && agregar(b.filter(Boolean))).catch(() => {});
  mostrar();
}
