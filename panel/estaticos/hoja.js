// Arma hojas para imprimir en el navegador: varias por página, con medida exacta en centímetros o un póster en varias hojas.
// Las fotos no salen de esta compu. Todas las cuentas van en centímetros.
export const PAPEL = { carta: [21.59, 27.94], oficio: [21.59, 33.02], legal: [21.59, 35.56], a4: [21, 29.7], tabloide: [27.94, 43.18] };
const PEGA = 1; // lo que cada hoja del póster repite de la de al lado

/** Lee «16 14 12» o «10x15». Un número solo es el lado más largo. */
export const leerMedidas = (texto) => {
  const t = texto.toLowerCase().replace(/,(?=\d)/g, "."), uno = [...t.matchAll(/(\d+(?:\.\d+)?)\s*(?:cm\s*)?(?:de\s+)?(alto|ancho)/g)].map(([, n, cual]) => ({ [cual]: +n }));
  const r = uno.length ? uno : [...t.matchAll(/(\d+(?:\.\d+)?)\s*(?:cm)?\s*(?:[x×*]\s*(\d+(?:\.\d+)?))?/g)].map(([, a, b]) => (b ? { w: +a, h: +b } : { lado: +a }));
  return r.filter((m) => Math.min(...Object.values(m)) >= 0.5);
};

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
    const lado = [...t.matchAll(/(\d{1,2}(?:[.,]\d)?) ?(?:cm|centimetros)? ?(?:de )?(alto|ancho)\b/g)].map((x) => `${x[1].replace(",", ".")} ${x[2]}`);
    if (lado.length === 1) r.medidas = lado[0]; else if (lado.length === 2) r.medidas = ["ancho", "alto"].map((k) => parseFloat(lado.find((x) => x.endsWith(k)))).join("x");
    else if (cm.length) r.medidas = cm.map((p) => p.join("x")).join(" ");
    else if (pulgadas.length) r.medidas = pulgadas.map((p) => p.map((n) => +(n * 2.54).toFixed(1)).join("x")).join(" ");
    else if (serie && serie[1].match(/\d+/g).every((n) => +n >= 2 && +n <= 60)) r.medidas = serie[1].match(/\d+/g).join(" ");
    else if (sola) r.medidas = sola[1];
    if ((m = busca(`(?:son|serian|ocupo|necesito|quiero|voy a ocupar) (?:como |unas? |unos )?${N} (?:por todas|en total|tarjet|foto|sticker|imagen|calcoman|etiqueta)`)) || (m = busca(`${N} (?:por todas|en total)`))) r.total = num(m[1]);
    if (r.total === r.por) delete r.total;
  }
  if ((m = busca(`${N} (?:copias? |fotos? |impresiones )?(?:de|por) cada (?:una?|foto|imagen)`))) r.copias = num(m[1]); else if ((m = busca(`${N} (?:copias?|juegos?|ejemplares|impresiones)`))) r.copias = num(m[1]);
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
export function acomodar(fotos, o) { // `fijo`: la persona ya la giró a su gusto, así que no se acuesta para ahorrar papel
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
      const area = Math.max(...(fotos[0].fijo ? [r] : [r, 1 / r]).map((x) => { const [a, b] = cabe(x, cw, ch); return a * b; }));
      if (!mejor || area > mejor.area + 0.01) mejor = { w, h, c, cw, ch, area };
    }
    if (!mejor) throw new Error("No caben tantas en esa hoja.");
    const { w, h, c, cw, ch } = mejor, hojas = [];
    lista.forEach((f, i) => {
      if (i % n === 0) hojas.push([]);
      const k = i % n, q = fotos[f].r, a = cabe(q, cw, ch), b = cabe(1 / q, cw, ch), giro = !fotos[f].fijo && b[0] * b[1] > a[0] * a[1] + 0.01, [iw, ih] = o.llenar ? [cw, ch] : giro ? b : a;
      hojas.at(-1).push({ f, x: m + (k % c) * (cw + g) + (cw - iw) / 2, y: m + Math.floor(k / c) * (ch + g) + (ch - ih) / 2, w: iw, h: ih, giro });
    });
    return { w, h, hojas };
  }
  // el tamaño nunca deforma ni corta la foto: con una medida se calcula la otra, y con dos sale lo más grande que quepa ahí
  const tamano = (d, r) => {
    if (d.alto) return [d.alto * r, d.alto]; if (d.ancho) return [d.ancho, d.ancho / r]; if (d.lado) return r >= 1 ? [d.lado, d.lado / r] : [d.lado * r, d.lado]; if (o.llenar) return [d.w, d.h];
    const a = cabe(r, d.w, d.h), b = cabe(r, d.h, d.w); return b[0] * b[1] > a[0] * a[1] + 0.01 ? b : a;
  };
  const piezas = fotos.flatMap((f, i) => (f.medida ? [f.medida] : o.medidas).flatMap((d) => { const [w, h] = tamano(d, f.r); return Array(f.copias).fill({ f: i, w, h }); }));
  if (!piezas.length) throw new Error("Poné el alto o el ancho en centímetros.");
  let mejor;
  for (const [w, h] of lados) for (const acostar of [false, true]) {
    const uw = w - 2 * m, uh = h - 2 * m, e = 0.005;
    const ps = piezas.map((p) => { const giro = acostar && !fotos[p.f].fijo ? p.h > p.w : false, d = giro ? { w: p.h, h: p.w } : p; return d.w > uw + e || d.h > uh + e ? { f: p.f, w: d.h, h: d.w, giro: !giro } : { f: p.f, w: d.w, h: d.h, giro }; });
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

let pasos = [];
/** El aviso grande de que se está trabajando. `dice`: los mensajes que van saliendo, [segundos, texto]. Sin nada, se quita. */
export function ocupar(...dice) {
  const c = document.getElementById("ocupado"); for (const p of pasos) clearTimeout(p); pasos = []; if (!c) return; c.hidden = !dice.length;
  pasos = dice.map(([s, t, mas = ""]) => setTimeout(() => { c.querySelector("b").textContent = t; c.querySelector("small").textContent = mas; }, s * 1000)); if (dice.length) { [, c.querySelector("b").textContent, c.querySelector("small").textContent = ""] = dice[0]; c.scrollIntoView?.({ block: "nearest" }); }
}

/** Le avisa al chat de a la par que ya se mandó a imprimir: cuántas hojas y cuánto es. */
export const impreso = (hojas = 0, precio = "") => { if (parent !== self) parent.postMessage({ impreso: true, hojas, precio }, location.origin); };

/** Cuánto es según las tarifas del dueño ([nombre, desde, centavos]). Solo si hay una sola que calce con ese papel y esa tinta; si no, null: mejor callar que cobrar mal. */
export function cobrar(tarifas, papel, gris, n, foto = false) {
  const plano = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const calza = ([nombre]) => {
    const t = plano(nombre), p = t.match(/carta|oficio|legal|a4|tabloide/)?.[0] || "carta", negro = /negr|\bb\/?n\b/.test(t), color = /color/.test(t);
    return /foto|imagen/.test(t) === foto && p === papel && negro !== color && negro === gris;
  };
  const van = (tarifas || []).filter(calza), sirve = van.filter(([, desde]) => desde <= n).sort((a, b) => a[1] - b[1]);
  return n > 0 && sirve.length && new Set(van.map(([x]) => plano(x))).size === 1 ? sirve.at(-1)[2] * n : null;
}
export const dinero = (c) => (c === null ? "" : `L ${(c / 100).toLocaleString("en-US", { minimumFractionDigits: c % 100 ? 2 : 0 })}`);
/** El botón dice lo que va a pasar: «Imprimir 6 hojas». */
export const boton = (b, n, precio = "") => { const [dice, l] = b.querySelectorAll(":scope > span"); b.disabled = !n; dice.textContent = n ? `Imprimir ${n} ${n === 1 ? "hoja" : "hojas"}` : "Imprimir"; l.textContent = precio; l.hidden = !n || !precio; };
export const veces = (f) => Math.min(99, Math.max(1, parseInt(f.elements.juegos?.value, 10) || 1));
/** Las hojas salen hacia abajo, como de la impresora, y vuelven cuando se cierra el cuadro de imprimir. */
export async function salen(hojas) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return () => {};
  const a = [...hojas].slice(0, 4).map((x, i) => x.animate([{ transform: "none" }, { transform: `translateY(${innerHeight}px)` }], { duration: 420, delay: i * 70, easing: "cubic-bezier(.32, .72, 0, 1)", fill: "forwards" }));
  await Promise.all(a.map((x) => x.finished)).catch(() => {}); return () => a.forEach((x) => x.cancel());
}

/** Lleva fotos de esta compu de una pantalla a otra sin subirlas: quedan en el navegador hasta que la otra las toma. */
export const dejar = async (fotos) => { const c = await caches.open("trabajo"); await Promise.all(fotos.map((f, i) => c.put(`/panel/trabajo/${i}`, new Response(f)))); return fotos.length; };
/** Las fotos que trae la dirección después del «#»: de un chat, de un pedido o de esta compu. */
export async function traer(trae) {
  const de = trae.getAll("foto").filter((r) => /^\/panel\/(chats|pedidos)\/foto\/[0-9a-f]{64}$/.test(r)).slice(0, 12), n = Math.min(+trae.get("local") || 0, 12);
  const r = await Promise.all(de.map((u) => fetch(u).then((x) => (x.ok ? x.blob() : null)).catch(() => null)));
  if (n && globalThis.caches) { const c = await caches.open("trabajo"); for (let i = 0; i < n; i++) r.push(await c.match(`/panel/trabajo/${i}`).then((x) => x?.blob())); await caches.delete("trabajo"); }
  return r.filter(Boolean);
}

/** El pedazo de la foto que queda. `c`: [x, y, ancho, alto], de 0 a 1. */
export const pedazo = (foto, [x, y, w, h]) => (x < .003 && y < .003 && w > .994 && h > .994 ? foto : createImageBitmap(foto, Math.round(x * foto.width), Math.round(y * foto.height), Math.max(1, Math.round(w * foto.width)), Math.max(1, Math.round(h * foto.height))));

/** La foto girada esos grados, entera: si queda de lado, las esquinas salen blancas. */
export function girada(foto, grados) {
  if (!grados) return foto; const a = grados * Math.PI / 180, s = Math.abs(Math.sin(a)), k = Math.abs(Math.cos(a)), l = Object.assign(document.createElement("canvas"), { width: Math.round(foto.width * k + foto.height * s), height: Math.round(foto.width * s + foto.height * k) }), x = l.getContext("2d");
  x.fillStyle = "#fff"; x.fillRect(0, 0, l.width, l.height); x.imageSmoothingQuality = "high"; x.translate(l.width / 2, l.height / 2); x.rotate(a); x.drawImage(foto, -foto.width / 2, -foto.height / 2); return createImageBitmap(l);
}
/** A dónde va a dar el recorte `c` cuando una foto de `ow` × `oh` se gira `d` grados y queda de `nw` × `nh`. */
export function corteGirado([x, y, w, h], d, ow, oh, nw, nh) {
  if (w > .994 && h > .994) return [0, 0, 1, 1]; const a = d * Math.PI / 180, vx = (x + w / 2 - .5) * ow, vy = (y + h / 2 - .5) * oh, deLado = Math.round(d / 90) % 2 !== 0;
  const p = Math.min(1, (deLado ? h * oh : w * ow) / nw), q = Math.min(1, (deLado ? w * ow : h * oh) / nh), en = (v, m) => Math.max(0, Math.min(1 - m, v));
  return [en(.5 + (vx * Math.cos(a) - vy * Math.sin(a)) / nw - p / 2, p), en(.5 + (vx * Math.sin(a) + vy * Math.cos(a)) / nh - q / 2, q), p, q];
}

/** Pone puntos en las orillas de la foto, ahí mismo donde está, para recortarla arrastrando. `sitio`: dónde se ve ahora ({ x, y, w, h } en pantalla);
 *  si es muy chiquita se agranda. `libre`: el espacio que se puede usar. Avisa con `alSoltar(c)` cada vez que se suelta un punto, y con `alGirar(grados)` si se
 *  usa el de girar: un toque son 90; arrastrándolo, lo que haga falta para enderezarla. */
export function puntos(foto, corte, sitio, libre, alSoltar, alGirar) {
  const nuevo = (clase, ...h) => { const x = Object.assign(document.createElement("div"), { className: clase }); x.append(...h); return x; };
  const l = Object.assign(document.createElement("canvas"), { width: foto.width, height: foto.height }), marco = nuevo("marco"), foco = nuevo("foco"), caja = nuevo("puntos", nuevo("toda", l, foco), marco); let c = [...corte], toma = null;
  l.getContext("2d").drawImage(foto, 0, 0);
  const ow = foto.width, oh = foto.height, e0 = sitio.w / (c[2] * ow), e = Math.min(e0 * Math.max(1, 260 / Math.max(sitio.w, sitio.h)), libre.w / ow, libre.h / oh), W = ow * e, H = oh * e, en = (v, a, b) => Math.max(a, Math.min(b, v));
  const x0 = en(sitio.x + sitio.w / 2 - (c[0] + c[2] / 2) * W, libre.x, libre.x + libre.w - W), y0 = en(sitio.y + sitio.h / 2 - (c[1] + c[3] / 2) * H, libre.y, libre.y + libre.h - H);
  Object.assign(caja.style, { left: `${x0}px`, top: `${y0}px`, width: `${W}px`, height: `${H}px` });
  const ver = () => { for (const x of [marco, foco]) Object.assign(x.style, { left: `${c[0] * 100}%`, top: `${c[1] * 100}%`, width: `${c[2] * 100}%`, height: `${c[3] * 100}%` }); };
  for (const [x, y] of [[-1, -1], [0, -1], [1, -1], [1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0]]) { const q = nuevo("punto"); q.dataset.x = x; q.dataset.y = y; Object.assign(q.style, { left: `${(x + 1) * 50}%`, top: `${(y + 1) * 50}%`, cursor: x && y ? (x === y ? "nwse-resize" : "nesw-resize") : x ? "ew-resize" : "ns-resize" }); marco.append(q); }
  if (alGirar) {
    const g = nuevo("girar"), centro = () => { const r = marco.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }, dice = nuevo("grados"); let de = null, d = 0; g.title = "Girar"; g.setAttribute("role", "button"); g.setAttribute("aria-label", "Girar la foto"); marco.append(g);
    g.addEventListener("pointerdown", (ev) => { ev.preventDefault(); ev.stopPropagation(); g.setPointerCapture(ev.pointerId); const [a, b] = centro(); de = { a, b, t: Math.atan2(ev.clientY - b, ev.clientX - a), x: ev.clientX, y: ev.clientY, mueve: false }; d = 0; });
    g.addEventListener("pointermove", (ev) => {
      ev.stopPropagation(); if (!de) return; if (!de.mueve && Math.hypot(ev.clientX - de.x, ev.clientY - de.y) < 5) return; de.mueve = true;
      d = ((Math.atan2(ev.clientY - de.b, ev.clientX - de.a) - de.t) * 180 / Math.PI + 540) % 360 - 180; const r = Math.round(d / 90) * 90; d = Math.abs(d - r) < 2 ? r : Math.round(d * 2) / 2;
      caja.classList.add("girando"); l.style.transformOrigin = `${(c[0] + c[2] / 2) * 100}% ${(c[1] + c[3] / 2) * 100}%`; l.style.transform = `rotate(${d}deg)`; dice.textContent = `${d}°`; if (!dice.isConnected) marco.append(dice);
    });
    g.addEventListener("pointerup", (ev) => { ev.stopPropagation(); if (!de) return; const n = de.mueve ? d : 90; de = null; if (n) alGirar(n); }); g.addEventListener("pointercancel", () => { de = null; });
  }
  marco.addEventListener("pointerdown", (ev) => { ev.preventDefault(); marco.setPointerCapture(ev.pointerId); toma = { x: ev.clientX, y: ev.clientY, c: [...c], a: +(ev.target.dataset.x || 0), b: +(ev.target.dataset.y || 0), punto: ev.target !== marco }; });
  marco.addEventListener("pointermove", (ev) => {
    if (!toma) return; const dx = (ev.clientX - toma.x) / W, dy = (ev.clientY - toma.y) / H, mx = Math.min(.9, 16 / W), my = Math.min(.9, 16 / H); let [x, y, w, h] = toma.c, f = x + w, g = y + h;
    if (!toma.punto) { x = en(x + dx, 0, 1 - w); y = en(y + dy, 0, 1 - h); c = [x, y, w, h]; return ver(); } // de en medio se mueve el recorte entero
    if (toma.a < 0) x = en(x + dx, 0, f - mx); if (toma.a > 0) f = en(f + dx, x + mx, 1); if (toma.b < 0) y = en(y + dy, 0, g - my); if (toma.b > 0) g = en(g + dy, y + my, 1); c = [x, y, f - x, g - y]; ver();
  });
  for (const t of ["pointerup", "pointercancel"]) marco.addEventListener(t, () => { if (toma && String(toma.c) !== String(c)) alSoltar(c); toma = null; });
  ver(); document.body.append(caja); return { caja, x: x0, y: y0, w: W, h: H, quitar: () => caja.remove(), poner: (n) => { c = [...n]; ver(); } };
}

/** `hojas`: [{ cm: [ancho, alto], px: [ancho, alto], blob }] con cada página en JPEG. */
export async function bajar(hojas, nombre) {
  for (const h of hojas) h.jpeg = new Uint8Array(await h.blob.arrayBuffer());
  const u = URL.createObjectURL(pdf(hojas));
  Object.assign(document.createElement("a"), { href: u, download: nombre }).click();
  setTimeout(() => URL.revokeObjectURL(u), 60000);
}
export async function imprimir(hojas, copias = 1, precio = "") {
  const [w, h] = hojas[0].cm, caja = document.createElement("div"), regla = new CSSStyleSheet(), raiz = document.documentElement;
  caja.className = "para-imprimir"; document.adoptedStyleSheets = [regla];
  regla.replaceSync(`@page { size: ${w}cm ${h}cm; margin: 0 } @media print { .para-imprimir img { width: ${w}cm; height: ${h - .02}cm } }`);
  await Promise.all(hojas.map((x) => { const i = Object.assign(document.createElement("img"), { alt: "", src: URL.createObjectURL(x.blob) }); caja.append(i); return i.decode(); }));
  const juego = [...caja.children]; for (let i = 1; i < copias; i++) caja.append(...juego.map((x) => x.cloneNode()));
  const vuelven = await salen(document.querySelectorAll("#hojas canvas, #documentos .pagina.va canvas"));
  document.body.append(caja); raiz.classList.add("imprimiendo"); print();
  raiz.classList.remove("imprimiendo"); vuelven(); for (const i of juego) URL.revokeObjectURL(i.src); caja.remove(); document.adoptedStyleSheets = []; impreso(hojas.length * copias, precio);
}


const formulario = globalThis.document?.getElementById("armar");
if (formulario) {
  const $ = (id) => document.getElementById(id), crear = (e, mas = {}) => Object.assign(document.createElement(e), mas), campos = formulario.elements, fotos = []; // { base, giro, original (ya girada), corte, img (lo que se imprime), copias, medida }: `medida` solo si esa foto lleva un tamaño distinto
  const tarifas = JSON.parse(formulario.dataset.tarifas || "[]"); let plan = null, turno = 0, manda = "", precio = ""; // `manda`: qué medida escribió la persona, para no pisarla al calcular la otra
  const num = (n, a, b, si) => { const v = parseFloat(String(campos[n].value).replace(",", ".")); return Number.isFinite(v) ? Math.min(b, Math.max(a, v)) : si; };
  const poner = (n, v) => { const x = [...campos[n]].find((y) => y.value === String(v)); if (x) x.checked = true; return !!x; };
  const cuantas = () => { const v = parseInt(campos.cuantas.value, 10); return v > 0 ? Math.min(v, 500) : null; };
  const opciones = () => {
    const modo = campos.modo.value, total = fotos.reduce((n, f) => n + (f.copias ?? cuantas() ?? 1), 0), alto = num("alto", .5, 200, 0), ancho = num("ancho", .5, 200, 0);
    return { modo, papel: campos.papel.value, por: Math.round(num("por", 1, 100, fotos.length > 1 || cuantas() ? Math.min(total, 100) : 1)), cols: Math.round(num("cols", 1, 8, 2)), filas: Math.round(num("filas", 1, 8, 2)),
      medidas: leerMedidas(campos.medidas.value || (manda === "ancho" && ancho ? `${ancho} ancho` : alto ? `${alto} alto` : ancho ? `${ancho} ancho` : "")),
      llenar: campos.llenar.checked, guias: campos.guias.checked, gris: campos.tinta.value === "negro", orilla: num("orilla", 0, 3, .5), espacio: num("espacio", 0, 3, .3) };
  };

  let tocada = null; // la foto que se está cambiando
  const pintar = (lienzo, hoja, o, dpi, enPantalla) => {
    const k = dpi / 2.54, x = lienzo.getContext("2d");
    lienzo.width = Math.round(plan.w * k); lienzo.height = Math.round(plan.h * k);
    x.fillStyle = "#fff"; x.fillRect(0, 0, lienzo.width, lienzo.height); x.imageSmoothingQuality = "high";
    for (const p of hoja) {
      const img = fotos[p.f].img, v = p.ventana || [p.x, p.y, p.w, p.h];
      x.save(); x.beginPath(); x.rect(...v.map((n) => n * k)); x.clip(); x.filter = o.gris ? "grayscale(1)" : "none";
      x.translate((p.x + p.w / 2) * k, (p.y + p.h / 2) * k); if (p.giro) x.rotate(Math.PI / 2);
      const w = (p.giro ? p.h : p.w) * k, h = (p.giro ? p.w : p.h) * k, e = Math.max(w / img.width, h / img.height);
      x.beginPath(); x.rect(-w / 2, -h / 2, w, h); x.clip();
      x.drawImage(img, -img.width * e / 2, -img.height * e / 2, img.width * e, img.height * e); x.restore();
      if (o.guias && o.modo !== "poster") { x.strokeStyle = "#9a9a9a"; x.lineWidth = Math.max(1, .02 * k); x.strokeRect(p.x * k, p.y * k, p.w * k, p.h * k); }
      if (enPantalla && fotos[p.f] === tocada) { x.strokeStyle = "#d93600"; x.lineWidth = Math.max(3, .1 * k); x.strokeRect(...v.map((n) => n * k)); }
    }
  };

  const total = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`, cm = (n) => +n.toFixed(1);
  /** [ancho, alto] en cm de una foto, como está quedando en la hoja. */
  const mide = (f) => { const p = plan?.hojas.flat().find((q) => fotos[q.f] === f); return p && (p.giro ? [p.h, p.w] : [p.w, p.h]); };
  const mostrar = (pasa) => {
    const o = opciones(), mio = ++turno, hay = fotos.length > 0, lista = $("hojas"), papel = formulario.querySelector("[name=papel]:checked + span").textContent.toLowerCase();
    formulario.dataset.modo = o.modo; plan = null; $("problema").textContent = ""; campos.por.placeholder = o.por; lista.replaceChildren();
    if (hay) try { plan = acomodar(fotos.map((f) => ({ r: f.img.width / f.img.height, medida: o.modo === "medida" ? f.medida : null, fijo: f.giro !== 0, copias: f.copias ?? cuantas() ?? (o.modo === "varias" && fotos.length === 1 ? o.por : 1) })), o); } catch (e) { $("problema").textContent = e.message; }
    $("bajar").disabled = !plan; precio = plan ? dinero(cobrar(tarifas, o.papel, o.gris, plan.hojas.length * veces(formulario), true)) : ""; boton($("imprimir"), plan ? plan.hojas.length * veces(formulario) : 0, precio);
    for (const b of formulario.querySelectorAll("[data-por]")) { const si = o.modo === "varias" && +b.dataset.por === o.por; b.classList.toggle("si", si); b.setAttribute("aria-pressed", si); } lista.classList.toggle("varias", veces(formulario) > 1);
    $("resumen").textContent = !plan ? "" : o.modo === "poster" ? `Póster de ${cm(plan.final[0])} × ${cm(plan.final[1])} cm, ${total(plan.hojas.length, "hoja", "hojas")} ${papel}`
      : `${total(plan.hojas.reduce((n, q) => n + q.length, 0), "foto", "fotos")} en ${total(plan.hojas.length, "hoja", "hojas")} ${papel}`;
    if (!plan) return;
    const iguales = fotos.every((f) => !f.medida && Math.abs(f.img.width / f.img.height / (fotos[0].img.width / fotos[0].img.height) - 1) < .02), real = mide(fotos[0]);
    // la otra medida sale sola; si las fotos no son de la misma forma, cada una lleva la suya
    if (o.modo === "medida" && o.medidas.length === 1 && real) for (const [n, v] of [["ancho", real[0]], ["alto", real[1]]]) if (n !== (manda || "alto")) { campos[n].value = iguales ? cm(v) : ""; campos[n].placeholder = iguales ? "" : "Según la foto"; }
    if (plan.hojas.flat().some((p) => { const i = fotos[p.f].img, w = p.giro ? p.h : p.w, h = p.giro ? p.w : p.h; return Math.min(i.width / w, i.height / h) * 2.54 < 90; })) $("problema").textContent = "Ojo: la foto es chica para ese tamaño y puede salir borrosa.";
    lista.classList.toggle("en-poster", o.modo === "poster"); lista.style.setProperty("--cols", o.cols);
    plan.hojas.slice(0, 64).forEach((h) => { const l = crear("canvas"); l.setAttribute("role", "img"); l.setAttribute("aria-label", "Vista previa de la hoja"); lista.append(l); if (pasa === true) l.animate([{ opacity: .35, transform: "scale(.985)" }, { opacity: 1, transform: "none" }], { duration: 180, easing: "cubic-bezier(.23, 1, .32, 1)" }); requestAnimationFrame(() => mio === turno && pintar(l, h, o, plan.hojas.length > 6 ? 40 : 75, true));
      l.addEventListener("click", (e) => { // qué foto tocó
        const r = l.getBoundingClientRect(), x = (e.clientX - r.left) / r.width * plan.w, y = (e.clientY - r.top) / r.height * plan.h, q = h.find((p) => { const [a, b, w, z] = p.ventana || [p.x, p.y, p.w, p.h]; return x >= a && x <= a + w && y >= b && y <= b + z; });
        e.stopPropagation(); if (!q) return cerrarMenu();
        const k = r.width / plan.w, v = o.modo === "poster" ? [0, 0, plan.w, plan.h] : [q.x, q.y, q.w, q.h], s = { x: r.left + v[0] * k, y: r.top + v[1] * k, w: v[2] * k, h: v[3] * k }, f = fotos[q.f];
        if (q.giro || o.modo === "poster" || o.llenar) { const p = f.img.width / f.img.height, [a, b] = cabe(p, s.w, s.h); Object.assign(s, { x: s.x + (s.w - a) / 2, y: s.y + (s.h - b) / 2, w: a, h: b }); }
        corta?.quitar(); abrirMenu(f, s);
      }); });
  };

  // -- lo que se le puede hacer a una foto: sale al tocarla, en la hoja o en la lista --
  const menu = $("menu-foto"), suyos = Object.fromEntries(["alto", "ancho", "copias"].map((n) => [n, $(`f-${n}`)]));
  const llenarMenu = (menos) => { const m = mide(tocada); if (m) for (const [n, v] of [["ancho", m[0]], ["alto", m[1]]]) if (n !== menos) suyos[n].value = cm(v); if (menos !== "copias") suyos.copias.value = tocada.copias ?? cuantas() ?? ""; };
  let corta = null; // los puntos para recortar, mientras hay una foto tocada
  const cerrarMenu = () => { if (menu.hidden) return; menu.hidden = true; corta?.quitar(); corta = null; tocada = null; mostrar(); };
  const ponerPuntos = (sitio) => {
    const f = tocada, celular = innerWidth < 640, aparte = celular ? 0 : menu.offsetWidth + 28; corta?.quitar();
    corta = puntos(f.original, f.corte, sitio, celular ? { x: 14, y: 56, w: innerWidth - 28, h: innerHeight - menu.offsetHeight - 86 } : { x: 14, y: 56, w: innerWidth - 28 - aparte, h: innerHeight - 70 },
      async (c) => { f.corte = c; f.img = await pedazo(f.original, c); listar(); llenarMenu(); $("f-entera").hidden = false; }, girar);
    if (celular) return menu.removeAttribute("style"); // en el celular el menú va fijo abajo
    const cabeDer = corta.x + corta.w + 14 + menu.offsetWidth < innerWidth - 8, x = cabeDer ? corta.x + corta.w + 14 : corta.x - menu.offsetWidth - 14;
    menu.style.left = `${Math.max(8, x)}px`; menu.style.top = `${Math.max(8, Math.min(corta.y, innerHeight - menu.offsetHeight - 8))}px`;
  };
  /** `sitio`: dónde está en pantalla la foto que se tocó. */
  const abrirMenu = (f, sitio) => {
    tocada = f; mostrar(); menu.hidden = false; menu.classList.toggle("en-poster", campos.modo.value === "poster"); $("f-todas").hidden = fotos.length < 2; $("f-entera").hidden = f.img === f.original; llenarMenu(); ponerPuntos(sitio);
  };
  /** Pasa a trabajar en centímetros sin que las demás cambien de tamaño. */
  const enCm = () => { if (campos.modo.value === "medida") return; const m = mide(fotos.find((f) => f !== tocada) || tocada); poner("modo", "medida"); campos.medidas.value = ""; manda = "alto"; campos.alto.value = m ? cm(m[1]) : 10; };
  for (const n of ["alto", "ancho"]) suyos[n].addEventListener("input", (e) => {
    e.stopPropagation(); const v = parseFloat(suyos[n].value.replace(",", ".")); if (!tocada || !(v >= .5)) return; enCm(); tocada.medida = { [n]: Math.min(v, 200) }; mostrar(); llenarMenu(n);
  });
  suyos.copias.addEventListener("input", (e) => { e.stopPropagation(); if (!tocada) return; const v = parseInt(suyos.copias.value, 10); tocada.copias = v > 0 ? Math.min(v, 500) : null; listar(); });
  const sitioDe = () => ({ x: corta.x + tocada.corte[0] * corta.w, y: corta.y + tocada.corte[1] * corta.h, w: tocada.corte[2] * corta.w, h: tocada.corte[3] * corta.h });
  $("f-entera").addEventListener("click", () => { const f = tocada, antes = sitioDe(); Object.assign(f, { corte: [0, 0, 1, 1], giro: 0, original: f.base, img: f.base }); $("f-entera").hidden = true; listar(); llenarMenu(); ponerPuntos(antes); });
  const girar = async (d) => {
    const f = tocada, antes = sitioDe(), k = corta.w / f.original.width, { width: ow, height: oh } = f.original; f.giro = (f.giro + d + 360) % 360; f.original = await girada(f.base, f.giro);
    f.corte = corteGirado(f.corte, d, ow, oh, f.original.width, f.original.height); f.img = await pedazo(f.original, f.corte); if (Math.round(d / 90) % 2 && f.medida) f.medida = f.medida.alto ? { ancho: f.medida.alto } : { alto: f.medida.ancho };
    const w = f.corte[2] * f.original.width * k, h = f.corte[3] * f.original.height * k; $("f-entera").hidden = false; listar(); llenarMenu(); ponerPuntos({ x: antes.x + (antes.w - w) / 2, y: antes.y + (antes.h - h) / 2, w, h });
  };
  $("f-girar").addEventListener("click", () => girar(90));
  $("f-todas").addEventListener("click", () => { // todas a la medida de esta
    const m = mide(tocada), d = tocada.medida || (m && { alto: cm(m[1]) }); if (!d) return; poner("modo", "medida"); campos.medidas.value = ""; for (const f of fotos) f.medida = null; [manda] = Object.keys(d); campos.alto.value = campos.ancho.value = ""; campos[manda].value = d[manda]; cerrarMenu();
  });
  $("f-quitar").addEventListener("click", () => { fotos.splice(fotos.indexOf(tocada), 1); cerrarMenu(); listar(); });
  $("f-listo").addEventListener("click", cerrarMenu);
  document.addEventListener("pointerdown", (e) => { if (!menu.hidden && !menu.contains(e.target) && !e.target.closest("#hojas canvas, .mini, .puntos")) cerrarMenu(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" || (e.key === "Enter" && menu.contains(e.target) && e.target.matches("input"))) { if (!menu.hidden) e.preventDefault(); cerrarMenu(); } });

  const listar = () => {
    $("fotos").replaceChildren(...fotos.map((f) => {
      const b = crear("button", { type: "button", className: "mini" }), l = crear("canvas", { width: 144, height: 144 }), x = l.getContext("2d"), e = Math.min(144 / f.img.width, 144 / f.img.height);
      x.imageSmoothingQuality = "high"; x.drawImage(f.img, (144 - f.img.width * e) / 2, (144 - f.img.height * e) / 2, f.img.width * e, f.img.height * e); b.setAttribute("aria-label", "Recortar esta foto o cambiarle el tamaño"); b.append(l); if (f.copias) b.append(crear("b", { textContent: `×${f.copias}` }));
      b.addEventListener("click", () => { const l = $("hojas").getBoundingClientRect(), p = f.img.width / f.img.height, [w, h] = cabe(p, Math.min(l.width, 340), 340); corta?.quitar(); abrirMenu(f, { x: l.left + (l.width - w) / 2, y: Math.max(20, l.top) + 20, w, h }); }); return b;
    })); $("tocar").hidden = !fotos.length; mostrar();
  };
  const agregar = async (archivos) => {
    const pdfs = archivos.filter((a) => a.type === "application/pdf"); if (pdfs.length) { location.href = `/panel/documento${location.search}#local=${await dejar(pdfs)}`; return; } // los PDF tienen su propia pantalla
    let malo = "";
    for (const a of archivos) {
      if (fotos.length >= 30) { malo = "Son 30 fotos como máximo."; break; }
      try { const img = await createImageBitmap(a); fotos.push({ img, base: img, giro: 0, original: img, corte: [0, 0, 1, 1], copias: null }); } catch { malo = /pdf|word|officedocument/.test(a.type) ? "Aquí van fotos y PDF. El Word abrilo y guardalo como PDF." : "Esa imagen no se pudo abrir. Guardala como JPG o PNG."; }
    }
    listar(); if (malo) $("problema").textContent = malo;
  };

  // las hojas de verdad, a 300 puntos por pulgada, de una en una para no llenar la memoria
  const fabricar = async () => {
    const o = opciones(), l = crear("canvas"), r = [];
    for (const h of plan.hojas) { pintar(l, h, o, 300); r.push({ cm: [plan.w, plan.h], px: [l.width, l.height], blob: await new Promise((ok) => l.toBlob(ok, "image/jpeg", .93)) }); }
    return r;
  };
  const ocupado = (b, hacer) => async () => { if (!plan || b.disabled) return; const antes = [...b.childNodes]; b.disabled = true; b.textContent = "Un momento…"; try { await hacer(); } catch { $("problema").textContent = "No se pudo. Probá con menos hojas."; } b.replaceChildren(...antes); mostrar(); };
  $("bajar").addEventListener("click", ocupado($("bajar"), async () => bajar(await fabricar(), "hoja-para-imprimir.pdf")));
  $("imprimir").addEventListener("click", ocupado($("imprimir"), async () => imprimir(await fabricar(), veces(formulario), precio)));

  $("archivos").addEventListener("change", (e) => { agregar([...e.target.files]); e.target.value = ""; });
  document.addEventListener("paste", (e) => { const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); agregar(f); } });
  const soltar = formulario.querySelector(".soltar");
  addEventListener("dragover", (e) => { e.preventDefault(); soltar.classList.add("encima"); }); addEventListener("dragleave", () => soltar.classList.remove("encima"));
  addEventListener("drop", (e) => { e.preventDefault(); soltar.classList.remove("encima"); agregar([...(e.dataTransfer?.files || [])]); });
  formulario.addEventListener("submit", (e) => e.preventDefault());
  formulario.querySelector(".tira-por").addEventListener("click", (e) => { const b = e.target.closest("[data-por]"); if (!b) return; poner("modo", "varias"); campos.por.value = b.dataset.por; mostrar(true); });
  formulario.addEventListener("input", (e) => {
    const n = e.target.name; if (!n) return;
    if (n === "alto" || n === "ancho") { manda = n; campos.medidas.value = ""; for (const f of fotos) f.medida = null; if (!campos[n].value) manda = campos.alto.value = campos.ancho.value = ""; }
    if (n === "medidas") manda = campos.alto.value = campos.ancho.value = "";
    mostrar();
  });

  // lo que pidió el cliente ya llega puesto; la persona solo revisa
  const trae = new URLSearchParams(location.hash.slice(1)), r = entender(trae.get("dicho") || "");
  if (r.poster) { poner("modo", "poster"); [campos.cols.value, campos.filas.value] = r.poster; } else if (r.medidas) { poner("modo", "medida"); campos.medidas.value = r.medidas; } else if (r.por) campos.por.value = r.por;
  const n = +trae.get("cada") || (r.total ?? (r.por || r.medidas ? r.copias : null)); if (n) campos.cuantas.value = n;
  if (r.papel) poner("papel", r.papel); if (r.color === "Blanco y negro") poner("tinta", "negro");
  if (campos.medidas.value && leerMedidas(campos.medidas.value).length === 1) { const [m] = leerMedidas(campos.medidas.value); if (m.alto || m.ancho) { manda = m.alto ? "alto" : "ancho"; campos[manda].value = m.alto || m.ancho; campos.medidas.value = ""; } }
  mostrar(); traer(trae).then((b) => b.length && agregar(b));
}
