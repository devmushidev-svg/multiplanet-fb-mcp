// Rehace un topper a partir de la foto del cliente: figuras sueltas, el nombre y los años nuevos, cada pieza con su medida y acomodadas
// para gastar menos papel. La IA solo saca las figuras; las letras las escribe el panel, así nunca salen mal.
const CELDA = 0.25; // cm: el tamaño de los cuadritos con los que se acomodan las piezas

/** Gira una máscara { w, h, m: Uint8Array } un cuarto de vuelta. */
export const girar = ({ w, h, m }) => {
  const r = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) r[x * h + (h - 1 - y)] = m[y * w + x];
  return { w: h, h: w, m: r };
};

/** Acomoda por la forma, no por el rectángulo: una pieza puede entrar en el hueco de otra. `piezas` son máscaras; `W`×`H`, la hoja en cuadritos.
 *  Devuelve [{ i, hoja, x, y, vueltas }] o null si alguna no cabe ni sola. */
export function anidar(piezas, W, H) {
  const hojas = [], puestas = [], orden = piezas.map((p, i) => ({ i, area: p.m.reduce((a, b) => a + b, 0) })).sort((a, b) => b.area - a.area);
  for (const { i } of orden) {
    const formas = [piezas[i]];
    while (formas.length < 4) formas.push(girar(formas.at(-1)));
    const listas = formas.map((f) => { // la orilla basta para saber si dos piezas se tocan, y va primero porque es lo que choca
      const c = [];
      for (let y = 0; y < f.h; y++) for (let x = 0; x < f.w; x++) if (f.m[y * f.w + x]) {
        const borde = !x || !y || x === f.w - 1 || y === f.h - 1 || !f.m[y * f.w + x - 1] || !f.m[y * f.w + x + 1] || !f.m[(y - 1) * f.w + x] || !f.m[(y + 1) * f.w + x];
        if (borde || (x + y) % 3 === 0) c.push(y * W + x);
      }
      return c;
    });
    let mejor = null;
    for (let n = 0; n <= hojas.length && !mejor; n++) {
      const hoja = hojas[n] || new Uint8Array(W * H);
      formas.forEach((f, vueltas) => { // solo se gira si así gasta menos papel
        for (let y = 0; y + f.h <= H && !(mejor && y + f.h > mejor.fondo); y++) for (let x = 0; x + f.w <= W; x++) {
          const base = y * W + x;
          if (listas[vueltas].some((c) => hoja[base + c])) continue;
          if (!mejor || y + f.h < mejor.fondo) mejor = { i, hoja: n, x, y, vueltas, fondo: y + f.h };
          break;
        }
      });
      if (mejor && n === hojas.length) hojas.push(hoja);
    }
    if (!mejor) return null;
    const f = formas[mejor.vueltas], hoja = hojas[mejor.hoja];
    for (let y = 0; y < f.h; y++) for (let x = 0; x < f.w; x++) if (f.m[y * f.w + x]) hoja[(mejor.y + y) * W + mejor.x + x] = 1;
    puestas.push(mejor);
  }
  return puestas;
}

/** Quita el fondo blanco empezando por la orilla de la imagen, con su sombra y el borde blanco: se detiene donde empieza el dibujo. Cambia `d` (RGBA). */
export function quitarFondo(d, w, h, clara = false) {
  const visto = new Uint8Array(w * h), pila = [], minimo = clara ? 246 : 115, gris = clara ? 8 : 18;
  const fondo = (i) => { const r = d[i * 4], g = d[i * 4 + 1], b = d[i * 4 + 2]; return d[i * 4 + 3] < 20 || (Math.min(r, g, b) > minimo && Math.max(r, g, b) - Math.min(r, g, b) < gris); };
  const ver = (i) => { if (!visto[i] && fondo(i)) { visto[i] = 1; pila.push(i); } };
  for (let x = 0; x < w; x++) { ver(x); ver((h - 1) * w + x); }
  for (let y = 0; y < h; y++) { ver(y * w); ver(y * w + w - 1); }
  while (pila.length) { const i = pila.pop(), x = i % w; if (x) ver(i - 1); if (x < w - 1) ver(i + 1); if (i >= w) ver(i - w); if (i < w * (h - 1)) ver(i + w); }
  for (let i = 0; i < w * h; i++) if (visto[i]) d[i * 4 + 3] = 0;
}

/** Las piezas sueltas que hay en una máscara: [{ x, y, w, h, n }], de izquierda a derecha. `cual` queda con el número de pieza de cada punto. */
export function partes(m, w, h) {
  const cual = new Int32Array(w * h), r = [], pila = [];
  for (let s = 0; s < w * h; s++) if (m[s] && !cual[s]) {
    const n = r.length + 1; let x0 = w, x1 = 0, y0 = h, y1 = 0, cuantos = 0;
    cual[s] = n; pila.push(s);
    while (pila.length) {
      const i = pila.pop(), x = i % w, y = (i - x) / w; cuantos++;
      x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
      for (const j of [x && i - 1, x < w - 1 && i + 1, y && i - w, y < h - 1 && i + w]) if (j !== false && j >= 0 && m[j] && !cual[j]) { cual[j] = n; pila.push(j); }
    }
    r.push({ x: x0, y: y0, w: x1 - x0 + 1, h: y1 - y0 + 1, n, cuantos });
  }
  return { cual, piezas: r.filter((p) => p.cuantos > w * h * 0.0015).sort((a, b) => a.x + a.w / 2 - b.x - b.w / 2) };
}

/** Cuánto mide cada figura según el ancho que va a tener el topper, con las proporciones de la foto. `cajas` en 0–1000; `forma`: ancho/alto de la foto. */
export function medidas(lee, forma, ancho, cuantas) {
  const t = lee?.caja_topper, lados = (c) => c && t && { w: (c[3] - c[1]) / (t[3] - t[1]) * ancho, h: (c[2] - c[0]) / (t[3] - t[1]) / forma * ancho };
  const largo = (l, si) => +Math.min(ancho, Math.max(1.5, l ? Math.max(l.w, l.h) : si)).toFixed(1);
  const f = (lee?.figuras || []).filter((x) => x.caja && t).sort((a, b) => a.caja[1] + a.caja[3] - b.caja[1] - b.caja[3]);
  const juntas = f.length > 0 && [0, 1, 2, 3].map((k) => (k < 2 ? Math.min : Math.max)(...f.map((x) => x.caja[k])));
  const figuras = Array.from({ length: cuantas }, (_, i) => largo(f.length === cuantas ? lados(f[i].caja) : cuantas === 1 && juntas ? lados(juntas) : null, ancho * (cuantas === 1 ? 0.8 : 0.45)));
  return { figuras, altoNombre: +Math.max(1.2, lados(lee?.caja_nombre)?.h || ancho * 0.2).toFixed(1), altoEdad: +Math.max(1.5, lados(lee?.caja_numero)?.h || ancho * 0.28).toFixed(1) };
}

const formulario = globalThis.document?.getElementById("topper");
if (formulario) {
  const $ = (id) => document.getElementById(id), crear = (e, mas = {}) => Object.assign(document.createElement(e), mas), campos = formulario.elements;
  const { PAPEL, bajar, boton, imprimir, ocupar, pedazo: cortada, puntos, traer } = await import(formulario.dataset.hoja);
  const nombres = { pacifico: "Pacifico", lobster: "Lobster", "luckiest-guy": "Luckiest Guy", "great-vibes": "Great Vibes", fredoka: "Fredoka", chewy: "Chewy" };
  await Promise.all(formulario.dataset.letras.split(" ").map((u) => { const f = new FontFace(nombres[u.match(/([\w-]+)\.woff2/)[1]], `url(${u})`); document.fonts.add(f); return f.load(); })).catch(() => {});

  let foto = null, lee = null, piezas = [], plan = null, turno = 0; // piezas: { que: "figura"|"nombre"|"edad", dibujo: canvas, cm: lado más largo, mano: si la persona lo cambió }
  const num = (n, si) => { const v = parseFloat(String(campos[n].value).replace(",", ".")); return Number.isFinite(v) ? v : si; }, decir = (t) => { $("problema").textContent = t || ""; };
  const lienzo = (w, h) => { const c = crear("canvas", { width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(h)) }), x = c.getContext("2d", { willReadFrequently: true }); x.imageSmoothingQuality = "high"; return [c, x]; };

  /** El dibujo a su tamaño, con la orilla pareja alrededor de la forma y una línea gris para recortar. */
  const conOrilla = (dibujo, cm, orilla, dpi) => {
    const k = dpi / 2.54, e = cm * k / Math.max(dibujo.width, dibujo.height), w = dibujo.width * e, h = dibujo.height * e, r = orilla * k, linea = Math.max(1, .025 * k), m = Math.ceil(r + linea) + 1;
    const [sombra, s] = lienzo(w + 2 * m, h + 2 * m), [c, x] = lienzo(w + 2 * m, h + 2 * m);
    const vuelta = (radio, color) => { // la silueta corrida en círculo hace la orilla
      s.globalCompositeOperation = "source-over"; s.clearRect(0, 0, c.width, c.height); s.drawImage(dibujo, m, m, w, h); s.globalCompositeOperation = "source-in"; s.fillStyle = color; s.fillRect(0, 0, c.width, c.height);
      const pasos = Math.max(16, Math.ceil(radio * 2)); for (const q of [radio, radio * .5]) for (let i = 0; i < pasos; i++) x.drawImage(sombra, Math.cos(i / pasos * 6.2832) * q, Math.sin(i / pasos * 6.2832) * q);
    };
    vuelta(r + linea, "#8a8a8a"); if (r > 0) vuelta(r, "#fff"); x.drawImage(dibujo, m, m, w, h);
    return c;
  };
  const texto = (t, letra, color) => {
    const [, p] = lienzo(1, 1), f = `400 400px "${letra}"`; p.font = f; const a = p.measureText(t), i = Math.ceil(a.actualBoundingBoxLeft) + 4, s = Math.ceil(a.actualBoundingBoxAscent) + 4;
    const [c, x] = lienzo(i + a.actualBoundingBoxRight + 4, s + a.actualBoundingBoxDescent + 4); x.font = f; x.fillStyle = color; x.fillText(t, i, s); return c;
  };

  const separar = (img) => { // de una imagen con fondo blanco a figuras sueltas
    const e = Math.min(1, 1024 / Math.max(img.width, img.height)), [c, x] = lienzo(img.width * e, img.height * e), w = c.width, h = c.height;
    x.drawImage(img, 0, 0, w, h); const d = x.getImageData(0, 0, w, h); quitarFondo(d.data, w, h, campos.clara.checked); x.putImageData(d, 0, 0);
    const r = Math.round(Math.max(w, h) * .008), [g, y] = lienzo(w, h); for (let i = 0; i < 16; i++) y.drawImage(c, Math.cos(i / 16 * 6.2832) * r, Math.sin(i / 16 * 6.2832) * r); // lo que casi se toca es una sola pieza
    const m = Uint8Array.from({ length: w * h }, ((a) => (_, i) => +(a[i * 4 + 3] > 60))(y.getImageData(0, 0, w, h).data)), { cual, piezas: p } = partes(m, w, h);
    return p.map((q) => { const [n, z] = lienzo(q.w, q.h), s = x.getImageData(q.x, q.y, q.w, q.h); for (let i = 0; i < q.w * q.h; i++) if (cual[(q.y + (i / q.w | 0)) * w + q.x + i % q.w] !== q.n) s.data[i * 4 + 3] = 0; z.putImageData(s, 0, 0); return n; });
  };

  const letras = () => {
    piezas = piezas.filter((p) => p.que === "figura" || p.mano); const m = medidas(lee, foto ? foto.width / foto.height : 1, num("ancho", 14), 1), letra = nombres[campos.letra.value];
    for (const [que, alto, color] of [["nombre", m.altoNombre, "color_nombre"], ["edad", m.altoEdad, "color_edad"]]) {
      const t = campos[que].value.trim(), antes = piezas.find((p) => p.que === que); piezas = piezas.filter((p) => p.que !== que); if (!t) continue;
      const dibujo = texto(t, letra, campos[color].value), cm = Math.min(num("ancho", 14), Math.max(1.5, alto * Math.max(1, dibujo.width / dibujo.height)));
      piezas.push({ que, dibujo, cm: antes?.mano ? antes.cm : +cm.toFixed(1), mano: antes?.mano });
    }
  };
  /** `sumar` deja las figuras que ya estaban, cuando mandaron varias fotos. `parte` es cuánto mide respecto al topper, para cambiarle el ancho a todo junto. */
  const figuras = (nuevas, sumar) => {
    const a = num("ancho", 14), m = medidas(lee, foto ? foto.width / foto.height : 1, a, nuevas.length), si = (q) => piezas.filter((p) => (p.que === "figura") === q);
    piezas = [...(sumar ? si(true) : []), ...nuevas.map((dibujo, i) => ({ que: "figura", dibujo, cm: m.figuras[i], parte: m.figuras[i] / a })), ...si(false)];
  };

  const acomodar = () => {
    const mio = ++turno, lista = $("hojas"), copias = Math.min(50, Math.max(1, Math.round(num("copias", 1)))), orilla = Math.min(1, Math.max(0, num("orilla", .25))), [pw, ph] = PAPEL[campos.papel.value], margen = .5;
    plan = null; lista.replaceChildren(); $("bajar").disabled = true; boton($("imprimir"), 0); formulario.classList.toggle("vacia", !piezas.some((x) => x.que === "figura"));
    if (!piezas.length) { $("resumen").textContent = ""; return; }
    const dpi = 2.54 / CELDA * 4, W = Math.floor((pw - 2 * margen) / CELDA), H = Math.floor((ph - 2 * margen) / CELDA), todas = Array(copias).fill(piezas).flat();
    const mascaras = new Map(piezas.map((p) => { // cada cuadrito que toca la pieza, y uno más alrededor para que quepa la tijera
      const c = conOrilla(p.dibujo, p.cm, orilla, dpi), a = c.getContext("2d").getImageData(0, 0, c.width, c.height).data, w = Math.ceil(c.width / 4) + 1, h = Math.ceil(c.height / 4) + 1, m = new Uint8Array(w * h);
      for (let y = 0; y < c.height; y++) for (let x = 0; x < c.width; x++) if (a[(y * c.width + x) * 4 + 3] > 40) { const i = (y >> 2) * w + (x >> 2); m[i] = m[i + 1] = m[i + w] = m[i + w + 1] = 1; }
      return [p, { w, h, m }];
    }));
    const puestas = anidar(todas.map((p) => mascaras.get(p)), W, H);
    if (!puestas) { $("resumen").textContent = "Revisá lo que está en rojo."; decir("Una pieza no cabe en esa hoja. Bajale el tamaño o elegí un papel más grande."); return; }
    const cuantas = Math.max(...puestas.map((p) => p.hoja)) + 1; plan = { cm: [pw, ph], margen, orilla, cuantas, puestas: puestas.map((q) => ({ ...q, p: todas[q.i], m: mascaras.get(todas[q.i]) })) };
    $("resumen").textContent = `${todas.length} ${todas.length === 1 ? "pieza" : "piezas"} en ${cuantas} ${cuantas === 1 ? "hoja" : "hojas"} ${formulario.querySelector("[name=papel]:checked + span").textContent.toLowerCase()}`;
    $("bajar").disabled = false; boton($("imprimir"), cuantas);
    for (let n = 0; n < cuantas; n++) { const l = crear("canvas"); l.setAttribute("role", "img"); l.setAttribute("aria-label", "Vista previa de la hoja"); lista.append(l); requestAnimationFrame(() => mio === turno && pintar(l, n, cuantas > 4 ? 50 : 100)); }
  };
  const pintar = (l, n, dpi) => {
    const k = dpi / 2.54, x = l.getContext("2d"); l.width = Math.round(plan.cm[0] * k); l.height = Math.round(plan.cm[1] * k); x.fillStyle = "#fff"; x.fillRect(0, 0, l.width, l.height); const hechas = new Map();
    for (const q of plan.puestas) if (q.hoja === n) {
      if (!hechas.has(q.p)) hechas.set(q.p, conOrilla(q.p.dibujo, q.p.cm, plan.orilla, dpi));
      const c = hechas.get(q.p), giro = q.vueltas * Math.PI / 2, w = q.m.w * CELDA * k, h = q.m.h * CELDA * k, [aw, ah] = q.vueltas % 2 ? [h, w] : [w, h];
      x.save(); x.translate((plan.margen + q.x * CELDA) * k + aw / 2, (plan.margen + q.y * CELDA) * k + ah / 2); x.rotate(giro); x.drawImage(c, -w / 2, -h / 2); x.restore();
    }
  };

  const listar = () => {
    $("piezas").replaceChildren(...piezas.map((p, i) => {
      const li = crear("li", { className: "con-medida" }), l = crear("canvas", { width: 112, height: 112 }), x = l.getContext("2d"), e = 108 / Math.max(p.dibujo.width, p.dibujo.height), et = crear("label", { title: "Cuánto mide el lado más largo" });
      const n = crear("input", { type: "number", min: 1, max: 40, step: "0.1", value: p.cm, inputMode: "decimal" }), q = crear("button", { type: "button", textContent: "✕", className: "fuera", title: "Quitar" }); n.setAttribute("aria-label", "Centímetros"); q.setAttribute("aria-label", "Quitar esta pieza");
      x.imageSmoothingQuality = "high"; x.drawImage(p.dibujo, 56 - p.dibujo.width * e / 2, 56 - p.dibujo.height * e / 2, p.dibujo.width * e, p.dibujo.height * e);
      n.addEventListener("input", (ev) => { ev.stopPropagation(); const v = parseFloat(n.value); if (v >= 1 && v <= 40) { p.cm = v; p.mano = true; decir(); acomodar(); } });
      q.addEventListener("click", () => { piezas.splice(i, 1); if (campos[p.que]) campos[p.que].value = ""; listar(); }); et.append(n, "cm"); li.append(l, q, et); return li;
    })); acomodar();
  };

  const pedir = async (que, mas = {}) => {
    const f = new FormData(); f.set("csrf", campos.csrf.value); f.set("que", que); for (const [k, v] of Object.entries(mas)) f.set(k, v);
    const r = await fetch("/panel/ia/hacer", { method: "POST", body: f }), d = await r.json().catch(() => ({ error: "No se pudo. Actualizá la página." })); if (!r.ok) throw new Error(d.error);
    if ("quedan" in d && $("quedan")) $("quedan").textContent = `Quedan ${d.quedan} imágenes gratis hoy.`;
    return d;
  };
  const jpeg = () => { const e = Math.min(1, 1024 / Math.max(foto.width, foto.height)), [c, x] = lienzo(foto.width * e, foto.height * e); x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.drawImage(foto, 0, 0, c.width, c.height); return new Promise((ok) => c.toBlob(ok, "image/jpeg", .88)); };
  const abrir = async (b64) => createImageBitmap(new Blob([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], { type: "image/jpeg" }));
  const con = (b, hacer) => async () => { if (b.disabled) return; const antes = [...b.childNodes]; b.disabled = true; b.textContent = "Un momento…"; decir(); try { await hacer(); } catch (e) { decir(e.message || "No se pudo. Probá otra vez."); } ocupar(); $("hojas").hidden = false; b.replaceChildren(...antes); b.disabled = false; if (b.id === "imprimir" || b.id === "bajar") b.disabled = !plan; };
  const usar = (img, sumar) => { formulario.classList.remove("buscando"); const p = separar(img); if (!p.length) throw new Error("No encontré ninguna figura en esa imagen."); figuras(p, sumar); letras(); listar(); };

  /** Solo un pedazo de la foto, en un cuadro blanco: así la IA copia esa figura en vez de inventarla cuando están encimadas. */
  const pedazo = ([y0, x0, y1, x1]) => {
    const m = 30, a = Math.max(0, x0 - m) / 1000 * foto.width, b = Math.max(0, y0 - m) / 1000 * foto.height, w = Math.min(1000, x1 + m) / 1000 * foto.width - a, h = Math.min(1000, y1 + m) / 1000 * foto.height - b, e = 768 / Math.max(w, h), [c, x] = lienzo(768, 768);
    x.fillStyle = "#fff"; x.fillRect(0, 0, 768, 768); x.drawImage(foto, a, b, w, h, (768 - w * e) / 2, (768 - h * e) / 2, w * e, h * e); return new Promise((ok) => c.toBlob(ok, "image/jpeg", .9));
  };
  const juntas = async (sumar) => usar(await abrir((await pedir("separar", { foto: await jpeg() })).imagen), sumar);
  const leida = () => {
    if (lee.color_letras) campos.color_nombre.value = lee.color_letras; if (lee.color_numero) campos.color_edad.value = lee.color_numero;
    const l = { cursiva: "pacifico", gruesa: "luckiest-guy", redonda: "fredoka", recta: "chewy" }[lee.letra]; if (l) [...campos.letra].find((x) => x.value === l).checked = true;
    if (lee.personajes[0] && !$("personaje").value) { $("personaje").value = lee.personajes[0]; apuntar(); }
    for (const [k, v] of [["nombre", lee.nombre], ["edad", lee.numero]]) if (!campos[k].value && v) campos[k].placeholder = `En la foto dice ${v}`;
  };
  const sacar = async (sumar) => {
    try { lee = (await pedir("leer", { foto: await jpeg() })).lee; leida(); } catch { lee = null; } // si no la pudo leer, igual saca las figuras
    const t = lee?.caja_topper, grande = (c) => !t || Math.max((c[3] - c[1]) / (t[3] - t[1]), (c[2] - c[0]) / (t[3] - t[1])) > .14; // los adornitos no se sacan: gastan una imagen cada uno
    const cuales = (lee?.figuras || []).filter((f) => f.caja && grande(f.caja)).slice(0, 6); if (!cuales.length) return juntas(sumar);
    const r = await Promise.allSettled(cuales.map(async (x) => ({ x, p: separar(await abrir((await pedir("separar", { foto: await pedazo(x.caja), cual: x.que })).imagen)) })));
    const bien = r.filter((q) => q.status === "fulfilled" && q.value.p.length).map((q) => ({ x: q.value.x, dibujo: q.value.p.reduce((a, b) => (a.width * a.height >= b.width * b.height ? a : b)) }));
    if (!bien.length) throw r.find((q) => q.reason)?.reason || new Error("No encontré ninguna figura. Probá con otra foto.");
    bien.sort((a, b) => a.x.caja[1] + a.x.caja[3] - b.x.caja[1] - b.x.caja[3]); lee = { ...lee, figuras: bien.map((q) => q.x) }; figuras(bien.map((q) => q.dibujo), sumar); letras(); listar();
    if (bien.length < cuales.length) decir("Una figura no salió. Si la ocupás, en «Más» tocá «Sacar las figuras otra vez».");
  };
  let todas = []; // las fotos que llegaron juntas
  const sacarTodas = con($("sacar"), async () => { $("resumen").textContent = ""; $("hojas").hidden = true; ocupar([0, "Viendo qué figuras trae la foto…", "Tarda unos 20 segundos"], [5, "Sacando las figuras, una por una…", "Tarda unos 20 segundos"], [22, "Terminando…", "Trae varias figuras"]); if (todas.length < 2) return sacar(); for (const [i, f] of todas.entries()) { await poner(f, i > 0); await sacar(i > 0); } });
  $("sacar").addEventListener("click", sacarTodas); $("empezar").addEventListener("click", () => { $("empezar").hidden = true; recibir(todas); });
  $("foto-topper").addEventListener("click", () => { // los puntos salen sobre la foto; al tocar afuera se saca de nuevo con lo que quedó
    const de = foto, r = $("hojas").getBoundingClientRect(), e = Math.min(1, 420 / Math.max(de.width, de.height)), w = de.width * e, h = de.height * e; let c = null;
    const x = puntos(de, [0, 0, 1, 1], { x: r.left + (r.width - w) / 2, y: Math.max(20, r.top + 20), w, h }, { x: 14, y: 14, w: innerWidth - 28, h: innerHeight - 28 }, (n) => { c = n; });
    const fin = async (ev) => { if (ev.type === "keydown" ? !/^(Escape|Enter)$/.test(ev.key) : x.caja.contains(ev.target)) return; removeEventListener("pointerdown", fin, true); removeEventListener("keydown", fin, true); x.quitar(); if (c && ev.key !== "Escape") recibir([await cortada(de, c)]); };
    addEventListener("pointerdown", fin, true); addEventListener("keydown", fin, true);
  });
  $("juntas")?.addEventListener("click", con($("juntas"), () => juntas()));
  $("blanca").addEventListener("click", con($("blanca"), async () => usar(foto)));
  const apuntar = () => { const n = $("personaje").value.trim(); $("google").href = `https://www.google.com/search?udm=2${n ? `&q=${encodeURIComponent(`${n} png`)}` : ""}`; };
  // Google Lens necesita que la foto tenga dirección: se le da una que dura 15 minutos
  $("lens").addEventListener("click", async () => {
    const v = open("about:blank", "google"); decir();
    try { const { url } = await pedir("enlace", { foto: await jpeg() }), a = `https://lens.google.com/uploadbyurl?url=${encodeURIComponent(url)}&hl=es`; if (v) { v.opener = null; v.location = a; } else location.href = a; } catch (e) { v?.close(); decir(e.message); }
  });
  $("otra-imagen").addEventListener("click", () => { formulario.classList.toggle("buscando"); formulario.querySelector(".mas-cosas").open = false; });
  $("personaje").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); $("google").click(); } });
  $("personaje").addEventListener("input", (e) => { e.stopPropagation(); apuntar(); });
  $("parecidas")?.addEventListener("click", con($("parecidas"), async () => {
    if (!foto) throw new Error("Primero poné la foto."); const d = await pedir("parecidas", { foto: await jpeg() });
    if (d.dice && !$("personaje").value) { $("personaje").value = d.dice; apuntar(); }
    $("halladas").replaceChildren(...d.imagenes.map((u) => { const a = crear("a", { href: u, target: "_blank", rel: "noopener noreferrer" }), i = crear("img", { src: u, alt: "Imagen parecida", loading: "lazy", referrerPolicy: "no-referrer" }); i.addEventListener("error", () => a.remove()); a.append(i); return a; }));
    if (!d.imagenes.length) throw new Error("Google no encontró imágenes parecidas.");
  }));
  $("dibujar")?.addEventListener("click", con($("dibujar"), async () => { const d = await pedir("crear", { texto: campos.crear.value }); lee = null; usar(await abrir(d.imagen)); }));

  const fabricar = async () => { const l = crear("canvas"), r = []; for (let n = 0; n < plan.cuantas; n++) { pintar(l, n, 300); r.push({ cm: plan.cm, px: [l.width, l.height], blob: await new Promise((ok) => l.toBlob(ok, "image/jpeg", .95)) }); } return r; };
  $("bajar").addEventListener("click", con($("bajar"), async () => bajar(await fabricar(), `topper-${(campos.nombre.value.trim() || "figuras").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-")}.pdf`)));
  $("imprimir").addEventListener("click", con($("imprimir"), async () => imprimir(await fabricar())));

  /** Si las cuatro orillas son blancas, ya es un dibujo suelto: no hace falta gastar una imagen de la IA. */
  const blanca = (img) => { const [c, x] = lienzo(60, 60); x.fillStyle = "#fff"; x.fillRect(0, 0, 60, 60); x.drawImage(img, 0, 0, 60, 60); const d = x.getImageData(0, 0, 60, 60).data; let n = 0; for (let i = 0; i < 60; i++) for (const j of [i, 59 * 60 + i, i * 60, i * 60 + 59]) n += Math.min(d[j * 4], d[j * 4 + 1], d[j * 4 + 2]) > 244; return n > 225; };
  const poner = async (archivo, sumar) => {
    if (!archivo) return; decir();
    try { foto = await createImageBitmap(archivo); } catch { return decir("Esa imagen no se pudo abrir. Guardala como JPG o PNG."); }
    lee = null; if (!sumar) piezas = piezas.filter((p) => p.que !== "figura"); const c = $("original"), e = Math.min(1, 480 / Math.max(foto.width, foto.height)); c.width = foto.width * e; c.height = foto.height * e; c.getContext("2d").drawImage(foto, 0, 0, c.width, c.height);
    $("lens").disabled = false; $("foto-topper").hidden = false; listar();
  };
  const recibir = async (f, espera) => { todas = f.slice(0, 4); await poner(todas[0]); $("empezar").hidden = !espera; if (espera) return; if (foto && formulario.hasAttribute("data-ia")) return blanca(foto) ? usar(foto) : sacarTodas(); };
  $("archivos").addEventListener("change", (e) => { recibir([...e.target.files]); e.target.value = ""; });
  document.addEventListener("paste", (e) => { const f = [...(e.clipboardData?.files || [])]; if (f.length) { e.preventDefault(); recibir(f); } });
  const soltar = formulario.querySelector(".soltar");
  addEventListener("dragover", (e) => { e.preventDefault(); soltar.classList.add("encima"); }); addEventListener("dragleave", () => soltar.classList.remove("encima"));
  addEventListener("drop", (e) => { e.preventDefault(); soltar.classList.remove("encima"); const f = [...(e.dataTransfer?.files || [])]; if (f.length) recibir(f); });
  formulario.addEventListener("submit", (e) => e.preventDefault());
  let espera; formulario.addEventListener("input", (e) => {
    if (!e.target.name || e.target.name === "crear") return; decir(); clearTimeout(espera);
    espera = setTimeout(() => { if (e.target.name === "ancho") { const a = num("ancho", 14); for (const p of piezas) { p.mano = false; if (p.parte) p.cm = +Math.max(1, p.parte * a).toFixed(1); } } letras(); listar(); }, 180);
  });
  const trae = new URLSearchParams(location.hash.slice(1)); for (const k of ["nombre", "edad"]) if (trae.get(k)) campos[k].value = trae.get(k);
  letras(); listar();
  const llegaron = await traer(trae); if (llegaron.length) recibir(llegaron, trae.get("espera") && formulario.hasAttribute("data-ia"));
}
