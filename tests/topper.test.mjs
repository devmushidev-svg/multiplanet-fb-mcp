// Las piezas del topper. Se corre con: node --test tests/topper.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const { anidar, girar, medidas, partes, quitarFondo } = await import("data:text/javascript;base64," + readFileSync(new URL("../panel/estaticos/topper.js", import.meta.url)).toString("base64"));
const forma = (...f) => ({ w: f[0].length, h: f.length, m: Uint8Array.from(f.join("").split("").map(Number)) });
const lleno = (w, h) => ({ w, h, m: new Uint8Array(w * h).fill(1) });

const revisar = (piezas, puestas, W, H) => { // ninguna se encima ni se sale
  const hojas = {};
  for (const p of puestas) {
    let f = piezas[p.i]; for (let v = 0; v < p.vueltas; v++) f = girar(f);
    const h = (hojas[p.hoja] ||= new Uint8Array(W * H));
    for (let y = 0; y < f.h; y++) for (let x = 0; x < f.w; x++) if (f.m[y * f.w + x]) {
      assert.ok(p.x + x < W && p.y + y < H); const i = (p.y + y) * W + p.x + x; assert.equal(h[i], 0, "se encimó"); h[i] = 1;
    }
  }
  assert.equal(puestas.length, piezas.length);
};

test("dos piezas en L entran una en el hueco de la otra", () => {
  const ele = forma("1000", "1000", "1000", "1111"), p = [ele, ele], r = anidar(p, 5, 5);
  revisar(p, r, 5, 5); assert.ok(r.every((x) => x.hoja === 0)); // con rectángulos harían falta dos hojas
});
test("muchas piezas distintas no se enciman y pasan a otra hoja cuando no caben", () => {
  const p = Array.from({ length: 24 }, (_, i) => { const w = 4 + i * 7 % 11, h = 3 + i * 5 % 13; const f = lleno(w, h); for (let k = 0; k < w * h; k++) if ((k * 13 + i) % 7 === 0 && k % w < w / 2) f.m[k] = 0; return f; }), r = anidar(p, 40, 52);
  revisar(p, r, 40, 52); assert.ok(Math.max(...r.map((x) => x.hoja)) < 2);
  assert.equal(anidar([lleno(41, 60)], 40, 52), null); assert.ok(anidar([lleno(50, 20)], 40, 52)); // girada sí cabe
});
test("40 copias se acomodan rápido", () => { const t = Date.now(), p = Array(40).fill(lleno(28, 24)); revisar(p, anidar(p, 82, 107), 82, 107); assert.ok(Date.now() - t < 4000); });

const imagen = (w, h, pinta) => { const d = new Uint8ClampedArray(w * h * 4).fill(255); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const c = pinta(x, y); if (c) d.set(c, (y * w + x) * 4); } return d; };
test("quita el fondo, la sombra y el borde blanco, pero no lo blanco de adentro", () => {
  const w = 40, h = 20, d = imagen(w, h, (x, y) => (y > 3 && y < 15 && ((x > 3 && x < 14) || (x > 24 && x < 36)) ? (x > 6 && x < 10 && y > 6 && y < 11 ? [255, 255, 255] : [20, 90, 200]) : y >= 15 && y < 17 ? [205, 205, 208] : null));
  quitarFondo(d, w, h); const a = (x, y) => d[(y * w + x) * 4 + 3]; assert.equal(a(0, 0), 0); assert.equal(a(8, 16), 0); assert.equal(a(5, 5), 255); assert.equal(a(8, 8), 255);
  const r = partes(Uint8Array.from({ length: w * h }, (_, i) => +(d[i * 4 + 3] > 0)), w, h); assert.deepEqual(r.piezas.map((p) => [p.x, p.w]), [[4, 10], [25, 11]]);
});
test("las medidas salen de las proporciones de la foto", () => {
  const lee = { caja_topper: [200, 100, 800, 900], figuras: [{ que: "b", caja: [200, 600, 600, 900] }, { que: "a", caja: [200, 100, 700, 500] }], caja_nombre: [400, 300, 500, 700], caja_numero: [600, 400, 800, 500] };
  assert.deepEqual(medidas(lee, 1, 16, 2), { figuras: [10, 8], altoNombre: 2, altoEdad: 4 }); assert.deepEqual(medidas(null, 1, 10, 1).figuras, [8]);
  assert.ok(medidas({ ...lee, figuras: [{ que: "x", caja: null }] }, 1, 16, 3).figuras.every((n) => n > 1));
});
