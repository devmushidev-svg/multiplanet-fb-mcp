// Lo que lleva un documento además del texto: la cédula, el título, otras hojas y la foto de la persona. Aquí se decide cómo va cada una.
export const VA = { leer: "Leer texto", cedula: "Cédula", hoja: "Hoja aparte", entera: "Sin recortar", retrato: "Foto carnet" };
export const CEDULA = { real: 8.56, grande: 13 };

/** Cómo va cada foto según lo que se ve en ella. `escrito`: el documento ya tiene texto. */
export const comoVa = (ques, dicho = "", escrito = false) => {
  const cv = ques.includes("curriculum"), carta = !cv && ques.includes("borrador") && !/copia|c[eé]dula|adjunt|anex/i.test(dicho);
  const r = ques.map((q) => ({ curriculum: "leer", borrador: "leer", documento: cv || escrito ? "hoja" : "leer", identidad: carta ? "leer" : "cedula", titulo: "hoja", retrato: "retrato" }[q] || "entera"));
  if (ques.length === 1 && ques[0] !== "?" && r[0] === "entera" && !escrito) return ["leer"]; // la mandaron a «Documento»: algo ha de decir
  return r.map((v, i) => (v === "retrato" && !cv && !escrito ? "entera" : v)); // la foto de la persona va con un currículum
};

/** Las hojas que se suman, en orden: las cédulas seguidas van de dos en dos, lo demás en su propia hoja. */
export const hojasDe = (piezas) => {
  const r = [];
  for (const p of piezas) {
    if (p.va === "cedula") { const u = r.at(-1); if (u?.cedula && u.piezas.length < 2) u.piezas.push(p); else r.push({ cedula: true, piezas: [p] }); }
    else if (p.va === "hoja" || p.va === "entera") r.push({ cedula: false, piezas: [p] });
  }
  return r;
};

const lienzo = (w, h) => Object.assign(document.createElement("canvas"), { width: Math.round(w), height: Math.round(h) }), aJpeg = (c) => new Promise((ok) => c.toBlob(ok, "image/jpeg", .88));
/** La foto en JPEG, girada los cuartos de vuelta que diga y sin pasar de `lado` puntos. Con `retrato`, el pedazo de 3 × 4 de una foto de carnet. */
export async function jpeg(archivo, lado, vueltas = 0, retrato = false) {
  const i = await createImageBitmap(archivo); let [sx, sy, sw, sh] = [0, 0, i.width, i.height];
  if (retrato) { sw = Math.min(i.width, i.height * .75); sh = sw / .75; sx = (i.width - sw) / 2; sy = (i.height - sh) * .3; }
  const e = Math.min(1, lado / Math.max(sw, sh)), w = sw * e, h = sh * e, de = vueltas % 2, c = lienzo(de ? h : w, de ? w : h), x = c.getContext("2d");
  x.fillStyle = "#fff"; x.fillRect(0, 0, c.width, c.height); x.imageSmoothingQuality = "high"; x.translate(c.width / 2, c.height / 2); x.rotate(vueltas * Math.PI / 2); x.drawImage(i, sx, sy, sw, sh, -w / 2, -h / 2, w, h); i.close();
  return aJpeg(c);
}
