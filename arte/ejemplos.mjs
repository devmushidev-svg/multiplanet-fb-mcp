// Las tres imágenes de los ejemplos del modo de prueba: afiches sencillos, sin foto de nadie. Uso: node ejemplos.mjs
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";

const { chromium } = createRequire(import.meta.url)("playwright");
const lugar = (r) => new URL(r, import.meta.url), letra = readFileSync(lugar("../panel/estaticos/fuentes/geist.woff2")).toString("base64");
const nav = await chromium.launch(), p = await nav.newPage({ viewport: { width: 1080, height: 1080 } });
const petalo = Array.from({ length: 8 }, (_, i) => `<ellipse cx="0" cy="-150" rx="78" ry="150" transform="rotate(${i * 45})"/>`).join("");
const cosas = {
  flores: ["#c4256a", "Ramos por<br>encargo", `<g transform="translate(760 760)"><g fill="#fff" opacity=".92">${petalo}</g><circle r="86" fill="#ffab1f"/></g>`],
  globos: ["#0d0c78", "Globos para<br>tu evento", `<g fill="#ff4b12"><ellipse cx="560" cy="800" rx="150" ry="184"/></g><ellipse cx="800" cy="690" rx="180" ry="220" fill="#ffab1f"/><ellipse cx="960" cy="900" rx="130" ry="160" fill="#fff"/>`],
  regalo: ["#d93600", "Regalos<br>empacados", `<path d="M470 640h560v440H470z" fill="#fff"/><path d="M430 560h640v110H430z" fill="#ffe3d8"/><path d="M700 560h100v520H700z" fill="#0d0c78"/><path d="M750 560c-190-10-220-190-110-190 80 0 110 110 110 190zm0 0c190-10 220-190 110-190-80 0-110 110-110 190z" fill="none" stroke="#0d0c78" stroke-width="44"/>`],
};
for (const [n, [fondo, dice, dibujo]] of Object.entries(cosas)) {
  await p.setContent(`<!doctype html><style>@font-face{font-family:Geist;src:url(data:font/woff2;base64,${letra});font-weight:100 900}body{margin:0;background:${fondo}}h1{position:absolute;left:76px;top:70px;margin:0;color:#fff;font:650 128px/1.02 Geist;letter-spacing:-.04em}</style><svg width="1080" height="1080">${dibujo}</svg><h1>${dice}</h1>`);
  await p.evaluate(() => document.fonts.ready);
  await p.screenshot({ path: lugar(`../panel/ejemplos/${n}.jpg`).pathname, type: "jpeg", quality: 82 });
}
await nav.close();
