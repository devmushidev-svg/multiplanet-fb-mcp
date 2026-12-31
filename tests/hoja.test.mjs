// Las cuentas de la hoja para imprimir y lo que entiende del mensaje. Se corre con: node --test tests/hoja.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const codigo = readFileSync(new URL("../panel/estaticos/hoja.js", import.meta.url));
const { PAPEL, acomodar, cobrar, corteGirado, dinero, entender, leerMedidas, pdf } = await import("data:text/javascript;base64," + codigo.toString("base64"));
const base = { papel: "carta", orilla: 0.5, espacio: 0.3, por: 4, medidas: [], cols: 2, filas: 2, llenar: false };

// nada se sale de la hoja ni se encima
const revisar = (p) => p.hojas.forEach((h) => h.forEach((a, i) => {
  assert.ok(a.x >= -1e-6 && a.y >= -1e-6 && a.x + a.w <= p.w + 0.01 && a.y + a.h <= p.h + 0.01, JSON.stringify(a));
  for (const b of h.slice(i + 1)) assert.ok(a.x + a.w <= b.x + 0.01 || b.x + b.w <= a.x + 0.01 || a.y + a.h <= b.y + 0.01 || b.y + b.h <= a.y + 0.01);
}));

test("varias por página", () => {
  for (const por of [1, 2, 3, 4, 6, 8, 9, 10, 12, 25, 100]) for (const r of [0.5, 0.75, 1, 1.75, 3]) for (const papel of Object.keys(PAPEL)) {
    const p = acomodar([{ r, copias: por * 2 + 1 }], { ...base, modo: "varias", por, papel });
    assert.equal(p.hojas.length, 3);
    assert.equal(p.hojas[0].length, por);
    revisar(p);
    for (const a of p.hojas[0]) assert.ok(Math.abs((a.giro ? a.h / a.w : a.w / a.h) - r) < 0.01); // nunca se estira
  }
});

test("medidas exactas", () => {
  const p = acomodar([{ r: 0.8, copias: 1 }], { ...base, modo: "medida", medidas: leerMedidas("16 14 12 10 8") });
  revisar(p);
  assert.deepEqual(p.hojas.flat().map((a) => Math.max(a.w, a.h)).sort((a, b) => b - a), [16, 14, 12, 10, 8]);
  const q = acomodar([{ r: 1, copias: 9 }], { ...base, modo: "medida", medidas: leerMedidas("10x15cm") });
  revisar(q);
  assert.equal(q.hojas.flat().length, 9);
  assert.ok(q.hojas.flat().every((a) => a.w === 10 && a.h === 10)); // una cuadrada en 10 × 15 no se corta ni se estira
  for (const [dice, r, w, h] of [["9 alto", 0.5, 4.5, 9], ["9 cm de alto", 0.5, 4.5, 9], ["5 ancho", 0.5, 5, 10], ["10x15", 1.5, 15, 10], ["10x15", 0.5, 7.5, 15]]) {
    const [a] = acomodar([{ r, copias: 1 }], { ...base, modo: "medida", medidas: leerMedidas(dice) }).hojas[0], [x, y] = [a.w, a.h].sort((m, n) => m - n), [i, j] = [w, h].sort((m, n) => m - n);
    assert.ok(Math.abs(x - i) < 1e-9 && Math.abs(y - j) < 1e-9, dice);
  }
  const [chica, grande] = acomodar([{ r: 1, copias: 1 }, { r: 0.5, copias: 1, medida: { alto: 12 } }], { ...base, modo: "medida", medidas: leerMedidas("5 alto") }).hojas[0].sort((m, n) => m.w * m.h - n.w * n.h); // todas a 5, esta a 12
  assert.deepEqual([[chica.w, chica.h], [grande.w, grande.h].sort((m, n) => m - n)], [[5, 5], [6, 12]]);
  const lleno = acomodar([{ r: 1, copias: 1 }], { ...base, modo: "medida", llenar: true, medidas: leerMedidas("10x15") }).hojas[0][0]; // solo si la persona lo pide
  assert.deepEqual([lleno.w, lleno.h].sort((a, b) => a - b), [10, 15]);
  assert.throws(() => acomodar([{ r: 1, copias: 1 }], { ...base, modo: "medida", medidas: leerMedidas("23") }), /23 cm no cabe/);
  assert.throws(() => acomodar([{ r: 1, copias: 1 }], { ...base, modo: "medida" }), /alto o el ancho/);
});

test("póster: cada hoja sigue donde quedó la otra", () => {
  const p = acomodar([{ r: 1.4, copias: 1 }], { ...base, modo: "poster", cols: 3, filas: 2 });
  assert.equal(p.hojas.length, 6);
  const [[a], [b]] = p.hojas;
  assert.ok(Math.abs(a.x - b.x - (p.w - 1 - 1)) < 1e-6); // el ancho útil (menos las dos orillas) menos 1 cm para pegar
  assert.ok(Math.abs(p.final[0] / p.final[1] - 1.4) < 0.001);
});

test("entiende los mensajes como los escriben", () => {
  const casos = {
    "Necesito que coloque 10 tarjetitas en cada página. Son 40 por todas, en cartoncillo. Paso a las 2": { por: 10, total: 40, material: "cartoncillo", hora: "14:00", cuando: "hoy" },
    "Que queden 4 en una hoja": { por: 4 },
    "1 en cada hoja": { por: 1 },
    "Quisiera saber cuánto me saldría 5 imágenes por pagina": { por: 5 },
    "Porfa imprima esas dos imágenes en una sola hoja porfa": { por: 2 },
    "16 14 12 10 8": { medidas: "16 14 12 10 8" },
    "14 12 10 8 cm": { medidas: "14 12 10 8" },
    "14 CM el tamaño porfa": { medidas: "14" },
    "la quiero de 9 cm de alto": { medidas: "9 alto" },
    "9 de alto por 5 de ancho": { medidas: "5x9" },
    "tamaño 50 cm x 25 cm": { medidas: "50x25" },
    "Es 6X8 en pulgadas": { medidas: "15.2x20.3" },
    "me las imprime de 9 cm de alto, 4 de cada una": { medidas: "9 alto", copias: 4 },
    "Dos copias a color tamaño carta": { copias: 2, color: "Color", papel: "carta" },
    "Favor imprimir en blanco y Negro y anillar": { color: "Blanco y negro", acabado: "Encuadernado" },
    "un póster de 9 páginas por favor": { poster: [3, 3] },
    "Lo necesito de 6 hojas de alto × 5 de ancho": { poster: [5, 6] },
    "para mañana en la mañana a las 9": { cuando: "manana", hora: "09:00" },
    "paso en la mañana": {},
    "Buenas, ¿tienen toppers?": {},
    "mi número es 9999-0000": {},
    "": {},
  };
  for (const [dice, saca] of Object.entries(casos)) assert.deepEqual(entender(dice), saca, dice);
});

test("el PDF sale bien formado", async () => {
  const pagina = { cm: [21.59, 27.94], px: [2, 2], jpeg: new Uint8Array([255, 216, 255, 217]) };
  const t = Buffer.from(await pdf([pagina, pagina]).arrayBuffer()).toString("latin1"), xref = +t.match(/startxref\n(\d+)/)[1];
  assert.ok(t.startsWith("%PDF-1.4") && t.slice(xref, xref + 4) === "xref" && t.includes("/Count 2") && t.includes("[0 0 612.00 792.00]"));
  t.slice(xref).match(/\d{10} 00000 n/g).forEach((x, i) => assert.ok(t.slice(+x.slice(0, 10)).startsWith(`${i + 1} 0 obj`)));
});

test("al girar la foto el recorte sigue en el mismo pedazo", () => {
  const cerca = (a, b) => a.forEach((n, i) => assert.ok(Math.abs(n - b[i]) < 1e-9, `${a} ≠ ${b}`));
  cerca(corteGirado([0, 0, .5, .25], 90, 100, 200, 200, 100), [.75, 0, .25, .5]); // la esquina de arriba a la izquierda pasa a la derecha
  let c = [.1, .2, .3, .4]; for (const [w, h] of [[100, 200], [200, 100], [100, 200], [200, 100]]) c = corteGirado(c, 90, w, h, h, w); cerca(c, [.1, .2, .3, .4]); // cuatro vueltas la dejan igual
  assert.deepEqual(corteGirado([0, 0, 1, 1], 7, 100, 200, 124, 211), [0, 0, 1, 1]);
  for (const g of [-30, 5, 44, 100]) { const [x, y, w, h] = corteGirado([0, 0, .9, .9], g, 100, 200, 180, 220); assert.ok(x >= 0 && y >= 0 && x + w <= 1.000001 && y + h <= 1.000001); }
  for (const modo of ["varias", "medida"]) assert.ok(acomodar([{ r: 1.4, copias: 4, fijo: true }], { ...base, modo, medidas: leerMedidas("12 ancho") }).hojas.flat().every((p) => !p.giro), modo); // la que giró la persona no se vuelve a voltear
});

test("cobra solo si hay una tarifa clara para ese papel y esa tinta", () => {
  const t = [["Carta a color", 1, 1000], ["Carta, blanco y negro", 1, 200], ["Carta, blanco y negro", 50, 150], ["Oficio color", 1, 1500], ["Foto a color", 1, 2500]];
  assert.equal(cobrar(t, "carta", false, 6), 6000); assert.equal(dinero(6000), "L 60"); assert.equal(dinero(999), "L 9.99");
  assert.equal(cobrar(t, "carta", true, 49), 9800); assert.equal(cobrar(t, "carta", true, 50), 7500);
  assert.equal(cobrar(t, "oficio", false, 2), 3000); assert.equal(cobrar(t, "oficio", true, 2), null); assert.equal(cobrar(t, "carta", false, 2, true), 5000);
  assert.equal(cobrar([...t, ["Carta color doble cara", 1, 1800]], "carta", false, 1), null); assert.equal(cobrar([["Impresión", 1, 500]], "carta", false, 1), null); assert.equal(dinero(null), "");
});
