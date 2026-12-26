// Vuelve a dibujar las imágenes fijas del panel (íconos, retratos, fotos de ejemplo y la oficina sin 3D).
// Hace falta Chromium por Playwright, que no es dependencia del proyecto: npx playwright install chromium
import { createRequire } from "node:module";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { build } from "esbuild";

const { chromium } = createRequire(import.meta.url)("playwright");
const aqui = new URL("./", import.meta.url), salida = new URL("../panel/estaticos/dibujos/", import.meta.url), ejemplos = new URL("../panel/ejemplos/", import.meta.url);
for (const d of [salida, ejemplos]) mkdirSync(d, { recursive: true });
const junta = async (f) => (await build({ entryPoints: [new URL(`src/${f}.js`, aqui).pathname], bundle: true, format: "iife", write: false, logLevel: "error" })).outputFiles[0].text;
const guarda = (carpeta, nombre, datos) => { const b = Buffer.from(datos.split(",")[1], "base64"); writeFileSync(new URL(nombre, carpeta), b); console.log(nombre, `${Math.round(b.length / 1024)} KB`); };

const nav = await chromium.launch({ args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const p = await nav.newPage();
p.on("pageerror", (e) => { throw e; });
await p.setContent("<!doctype html><title>x</title>");
await p.addScriptTag({ content: await junta("estudio") });
const cuales = process.argv.slice(2), toca = (g) => !cuales.length || cuales.includes(g);
if (toca("cosas")) for (const n of ["impresion", "documento", "topper", "papeleria", "detalle", "globos", "flores", "otro", "calcular", "calendario", "resultados", "productos", "actividad", "publicaciones", "buscar", "bien", "ajustes", "regla", "chats"]) guarda(salida, `${n}.webp`, await p.evaluate((x) => cosa(x), n));
if (toca("gente")) for (const n of ["investigador", "redactor", "imagenes", "critico", "video", "analista", "atencion"]) guarda(salida, `${n}.webp`, await p.evaluate((x) => retrato(x), n));
if (toca("ejemplos")) for (const n of ["flores", "globos", "regalo"]) guarda(ejemplos, `${n}.jpg`, await p.evaluate((x) => ejemplo(x), n));
if (toca("oficina")) {
  const fuente = readFileSync(new URL("../panel/estaticos/fuentes/gabarito.woff2", import.meta.url)).toString("base64"), js = await junta("oficina");
  const duerme = Object.fromEntries(["investigador", "redactor", "imagenes", "critico", "video", "analista", "atencion"].map((r) => [r, { estado: "libre", dice: "" }]));
  for (const hora of ["dia", "noche"]) {
    const q = await nav.newPage({ viewport: { width: 1000, height: 800 } });
    await q.setContent(`<!doctype html><style>@font-face{font-family:Gabarito;src:url(data:font/woff2;base64,${fuente});font-weight:400 900}body{margin:0;background:transparent}.oficina-escena{width:1000px;height:800px}canvas{width:100%;height:100%;display:block}</style><div class=oficina data-foto data-estado='${JSON.stringify({ hora, bandeja: 2, pedidos: 4, foto: null, agentes: duerme })}'><div class=oficina-escena></div></div>`);
    await q.addScriptTag({ content: js });
    await q.waitForFunction(() => window.oficina?.cuadro > 3);
    guarda(salida, `oficina-${hora}.webp`, await q.evaluate(() => { const o = window.oficina; o.dibujar(.016); const l = document.createElement("canvas"); l.width = 1000; l.height = 800; l.getContext("2d").drawImage(o.lienzo, 0, 0, 1000, 800); return l.toDataURL("image/webp", .86); }));
  }
}
await nav.close();
